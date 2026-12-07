"""Leitura segura de XML externo (defusedxml): ataques recusados, XML legítimo preservado (offline)."""

from pathlib import Path
from unittest.mock import MagicMock, patch
import re
import time

import pytest

from metasearch.config import Settings
from metasearch.connectors.arxiv import consultar_arxiv
from metasearch.connectors.base import ler_xml
from metasearch.connectors.oai_pmh import coletar_lote_oai_pmh_paralelo
from metasearch.connectors.pubmed import consultar_pubmed
from metasearch.loaders import DomainProfile, OaiEndpoint
from metasearch.resilience import ResilienceManager

BILLION_LAUGHS = (
    '<?xml version="1.0"?><!DOCTYPE lolz ['
    '<!ENTITY lol "lol">'
    + "".join(f'<!ENTITY lol{i} "{("&lol" + (str(i - 1) if i > 1 else "") + ";") * 10}">' for i in range(1, 10))
    + ']><OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><ListRecords><record>&lol9;</record></ListRecords></OAI-PMH>'
)
XXE_ATOM = (
    '<?xml version="1.0"?><!DOCTYPE feed [<!ENTITY segredo SYSTEM "file:///etc/passwd">]>'
    '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>&segredo;</title><id>http://arxiv.org/abs/1</id></entry></feed>'
)


def _settings(tmp_path) -> Settings:
    s = Settings(output_dir=tmp_path / "out", max_workers=2)
    s.delays = {k: 0.0 for k in s.delays}
    return s


def _diagnosticos(rm: ResilienceManager):
    return rm._gerar_diagnosticos_spec(cb_off=[], total_bruto=0, houve_execucao=False)


@pytest.mark.parametrize("payload", [BILLION_LAUGHS, XXE_ATOM])
def test_ler_xml_recusa_entidades(payload):
    with pytest.raises(Exception) as info:
        ler_xml(payload)
    assert "Forbidden" in type(info.value).__name__


@patch("metasearch.connectors.oai_pmh.time.sleep")
@patch("metasearch.resilience.requests.get")
def test_oai_pmh_recusa_billion_laughs_sem_travar(mock_get, _sleep, tmp_path):
    identify = MagicMock(status_code=200, text="<OAI-PMH><Identify/></OAI-PMH>")
    bomba = MagicMock(status_code=200, text=BILLION_LAUGHS)
    mock_get.side_effect = [identify, bomba]
    rm = ResilienceManager()

    t0 = time.perf_counter()
    res = coletar_lote_oai_pmh_paralelo(
        [OaiEndpoint(codigo="REPO_TESTE", url="https://repo.exemplo.br/oai")], _settings(tmp_path), rm, DomainProfile(), ["x"]
    )
    assert res == []
    assert time.perf_counter() - t0 < 5
    assert "EntitiesForbidden" in " ".join(rm.erros_por_api["REPO_TESTE"])
    assert any(d.startswith("[E07") for d in _diagnosticos(rm))


@patch("metasearch.resilience.requests.get")
def test_arxiv_nao_le_arquivo_local_via_xxe(mock_get, tmp_path):
    mock_get.return_value = MagicMock(status_code=200, text=XXE_ATOM)
    rm = ResilienceManager()
    assert consultar_arxiv("x", _settings(tmp_path), rm, DomainProfile(), []) == []
    assert "EntitiesForbidden" in " ".join(rm.erros_por_api["09.ARXIV"])


@patch("metasearch.resilience.requests.get")
def test_pubmed_com_doctype_legitimo_continua_funcionando(mock_get, tmp_path):
    efetch = (
        '<?xml version="1.0" ?>\n'
        '<!DOCTYPE PubmedArticleSet PUBLIC "-//NLM//DTD PubMedArticle, 1st January 2025//EN" '
        '"https://dtd.nlm.nih.gov/ncbi/pubmed/out/pubmed_250101.dtd">\n'
        "<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID><Article>"
        "<ArticleTitle>Open data in public health</ArticleTitle>"
        "<Journal><Title>Revista Sintetica</Title><JournalIssue><PubDate><Year>2024</Year></PubDate></JournalIssue></Journal>"
        "</Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"
    )
    mock_get.side_effect = [
        MagicMock(status_code=200, json=lambda: {"esearchresult": {"idlist": ["123"]}}),
        MagicMock(status_code=200, text=efetch),
    ]
    rm = ResilienceManager()
    res = consultar_pubmed("health", _settings(tmp_path), rm, DomainProfile(), [])
    assert [r["Titulo"] for r in res] == ["Open data in public health"]
    assert res[0]["URL"] == "https://pubmed.ncbi.nlm.nih.gov/123/"


def test_nenhum_modulo_usa_parser_xml_inseguro():
    raiz = Path(__file__).resolve().parent.parent / "src" / "metasearch"
    inseguro = re.compile(r"\bET\.(fromstring|parse|XML|iterparse)\(|\bminidom\b|\bsax\.parse")
    for arquivo in raiz.rglob("*.py"):
        assert not inseguro.search(arquivo.read_text(encoding="utf-8")), arquivo.name
