from unittest.mock import MagicMock, patch

from metasearch.config import Settings
from metasearch.connectors import BLOCOS_CONECTORES, resolver_conectores
from metasearch.connectors.brcris import consultar_brcris_ibict
from metasearch.connectors.core import consultar_core_api
from metasearch.connectors.dataverse import consultar_dataverse
from metasearch.connectors.pubmed import consultar_pubmed
from metasearch.connectors.unpaywall import resolver_acesso_aberto_unpaywall
from metasearch.connectors.zenodo import consultar_zenodo
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager


def _settings(tmp_path) -> Settings:
    s = Settings(output_dir=tmp_path / "out", max_workers=2)
    s.academic_email = "test@unesp.br"
    s.delays = {k: 0.0 for k in s.delays}
    return s


def test_taxonomia_completa_e_bloco_todos():
    assert "todos" in BLOCOS_CONECTORES
    assert "chaves" in BLOCOS_CONECTORES
    assert "brasil" in BLOCOS_CONECTORES
    assert "brcris" in BLOCOS_CONECTORES["brasil"]
    assert "pubmed" in BLOCOS_CONECTORES["saude"]
    assert "zenodo" in BLOCOS_CONECTORES["geral"]
    assert "dataverse" in BLOCOS_CONECTORES["geral"]

    todos = resolver_conectores(bloco="todos")
    assert len(todos) >= 18
    assert "pubmed" in todos
    assert "zenodo" in todos
    assert "core" in todos


@patch("metasearch.resilience.requests.get")
def test_pubmed_zenodo_dataverse_brcris_sinteticos(mock_get, tmp_path):
    s = _settings(tmp_path)
    rm = ResilienceManager()
    prof = DomainProfile()

    # PubMed (busca + resumo)
    resp_search = MagicMock(status_code=200, json=lambda: {"esearchresult": {"idlist": ["12345"]}})
    resp_sum = MagicMock(
        status_code=200,
        json=lambda: {"result": {"12345": {"title": "Synthetic PubMed Health Paper", "authors": [{"name": "Dr. Silva"}], "pubdate": "2024", "source": "Lancet"}}},
    )
    mock_get.side_effect = [resp_search, resp_sum]
    res_pm = consultar_pubmed("health", s, rm, prof, ["health"])
    assert len(res_pm) == 1
    assert "pubmed.ncbi.nlm.nih.gov" in res_pm[0]["URL"]

    # Zenodo
    mock_get.side_effect = None
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {"hits": {"hits": [{"metadata": {"title": "Zenodo Open Science", "creators": [{"name": "Alice"}], "publication_date": "2024"}, "links": {"html": "https://zenodo.org/record/1"}}]}},
    )
    assert len(consultar_zenodo("open science", s, rm, prof, ["open science"])) == 1

    # Dataverse
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {"data": {"items": [{"name": "Dataverse Dataset Paper", "authors": ["Bob"], "published_at": "2024", "url": "https://dataverse.harvard.edu/dataset/1"}]}},
    )
    assert len(consultar_dataverse("dataset", s, rm, prof, ["dataset"])) == 1

    # BrCris (IBICT)
    mock_get.return_value = MagicMock(
        status_code=200,
        headers={"Content-Type": "application/json"},
        json=lambda: {"records": [{"id": "br1", "title": "Estudo BrCris", "authors": {"primary": {"Carlos": {}}}, "publicationDates": ["2023"], "urls": []}]},
    )
    res_br = consultar_brcris_ibict("estudo", s, rm, prof, ["estudo"])
    assert len(res_br) == 1
    assert "brcris.ibict.br" in res_br[0]["URL"]


@patch("metasearch.resilience.requests.get")
def test_core_com_e_sem_chave(mock_get, tmp_path):
    s = _settings(tmp_path)
    rm = ResilienceManager()
    prof = DomainProfile()

    # Sem chave: gera aviso no log e retorna vazio limpo
    assert consultar_core_api("teste", s, rm, prof, ["teste"]) == []

    # Com chave
    s.core_api_key = "chave_fake_teste"
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {"results": [{"title": "CORE Article", "yearPublished": "2024", "doi": "10.1000/core"}]},
    )
    res_core = consultar_core_api("teste", s, rm, prof, ["teste"])
    assert len(res_core) == 1


@patch("metasearch.resilience.requests.get")
def test_unpaywall_resolver(mock_get, tmp_path):
    s = _settings(tmp_path)
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {"is_oa": True, "best_oa_location": {"url": "https://repo.unesp.br/artigo.pdf", "version": "publishedVersion"}},
    )
    oa = resolver_acesso_aberto_unpaywall("10.1000/teste", s)
    assert oa["is_oa"] is True
    assert "unesp.br" in oa["oa_url"]
