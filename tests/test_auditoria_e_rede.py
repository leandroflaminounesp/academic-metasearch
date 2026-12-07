"""Log de auditoria, LGPD, fallback TLS, diagnósticos E01–E08 e política de rede (offline)."""

from json import JSONDecodeError
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import urlparse
import gc
import os
import subprocess
import sys
import warnings

import pytest
import requests
import urllib3
import urllib3.util.connection as urllib3_cn

from metasearch.config import USER_AGENT_PADRAO, Settings
from metasearch.connectors.openalex import consultar_openalex
from metasearch.connectors.pubmed import consultar_pubmed
from metasearch.connectors.scielo import consultar_scielo
from metasearch.loaders import DomainProfile, QueryItem
from metasearch.pipeline import executar_pipeline
from metasearch.resilience import (
    ResilienceManager,
    configurar_rede_padrao,
    descrever_excecao,
    requisicao_resiliente,
    sanitizar_detalhe,
)


def _settings(tmp_path) -> Settings:
    s = Settings(output_dir=tmp_path / "out", max_workers=2)
    s.delays = {k: 0.0 for k in s.delays}
    return s


def _diagnosticos(rm: ResilienceManager):
    return rm._gerar_diagnosticos_spec(cb_off=[], total_bruto=0, houve_execucao=False)


# ---------------------------------------------------------------- log de auditoria


def test_instancias_sucessivas_nao_escrevem_no_log_uma_da_outra(tmp_path):
    for i in range(30):
        rm = ResilienceManager(log_path=tmp_path / f"exec_{i}.log")
        assert len(rm.audit_logger.handlers) == 1
        rm.audit_logger.info(f"mensagem-da-execucao-{i}")
        rm.fechar()
        del rm
        gc.collect()

    for i in range(30):
        conteudo = (tmp_path / f"exec_{i}.log").read_text(encoding="utf-8")
        assert conteudo.count("mensagem-da-execucao-") == 1
        assert f"mensagem-da-execucao-{i}" in conteudo


def test_fechar_libera_o_arquivo_de_log(tmp_path):
    with ResilienceManager(log_path=tmp_path / "a.log") as rm:
        handler = rm.audit_logger.handlers[0]
    assert rm.audit_logger.handlers == []
    assert handler.stream is None


@patch("metasearch.resilience.requests.get")
def test_pipeline_fecha_o_log_de_auditoria_ao_terminar(mock_get, tmp_path):
    mock_get.return_value = MagicMock(status_code=200, json=lambda: {"results": []})
    criados = []
    classe_original = ResilienceManager

    def construir(*args, **kwargs):
        rm = classe_original(*args, **kwargs)
        criados.append(rm)
        return rm

    q = [QueryItem(eixo="E", query_canonica="open science", termos_chave=["open science"])]
    with patch("metasearch.pipeline.ResilienceManager", side_effect=construir):
        executar_pipeline(q, _settings(tmp_path), apis_selecionadas=["openalex"], limpar_antes=True)

    assert len(criados) == 1
    assert criados[0].audit_logger.handlers == []


# ---------------------------------------------------------------- LGPD


def test_sanitizar_mascara_email_em_parametros_e_texto_livre():
    erro = (
        "HTTPSConnectionPool(host='api.openalex.org'): Max retries exceeded with url: "
        "/works?search=ai&mailto=pesquisador%40universidade.br (contato: outra.pessoa@uni.edu.br)"
    )
    limpo = sanitizar_detalhe(erro)
    assert "pesquisador" not in limpo
    assert "outra.pessoa" not in limpo
    assert "mailto=***" in limpo
    assert "***@***" in limpo


@patch("metasearch.resilience.time.sleep")
@patch("metasearch.resilience.requests.get")
def test_email_do_settings_nao_vai_para_o_log_em_erro_de_rede(mock_get, _sleep, tmp_path):
    mock_get.side_effect = requests.exceptions.ConnectionError(
        "Max retries exceeded with url: /works?search=x&mailto=fulano%40unesp.br"
    )
    log = tmp_path / "audit.log"
    s = _settings(tmp_path)
    s.academic_email = "fulano@unesp.br"
    with ResilienceManager(log_path=log) as rm:
        consultar_openalex("x", s, rm, DomainProfile(), ["x"])
    conteudo = log.read_text(encoding="utf-8")
    assert "fulano" not in conteudo
    assert "ConnectionError" in conteudo  # tipo da exceção preservado para o diagnóstico


# ---------------------------------------------------------------- fallback TLS


@patch("metasearch.resilience.requests.get")
def test_fallback_tls_fica_registrado_no_log_e_no_resumo(mock_get, tmp_path):
    mock_get.side_effect = [requests.exceptions.SSLError("certificado invalido"), MagicMock(status_code=200)]
    log = tmp_path / "audit.log"
    with ResilienceManager(log_path=log) as rm:
        resp = requisicao_resiliente(
            "https://repositorio.exemplo.br/oai?verb=Identify&mailto=a%40b.br", resilience=rm
        )
        rm.registrar_resumo_final(total_unicos=0, elapsed_total=1.0)

    assert resp.status_code == 200
    assert mock_get.call_args_list[1].kwargs["verify"] is False
    assert rm.fallbacks_tls_por_host == {"repositorio.exemplo.br": 1}
    conteudo = log.read_text(encoding="utf-8")
    assert "TLS SEM VERIFICACAO" in conteudo
    assert "repositorio.exemplo.br" in conteudo
    assert "verb=Identify" not in conteudo  # registra só o host
    assert "[TLS SEM VERIFICACAO]" in conteudo


@patch("metasearch.resilience.time.sleep")
@patch("metasearch.resilience.requests.get")
def test_fallback_tls_desativado_propaga_erro_sem_retentar(mock_get, mock_sleep):
    mock_get.side_effect = requests.exceptions.SSLError("certificado invalido")
    rm = ResilienceManager(permitir_fallback_tls=False)
    with pytest.raises(requests.exceptions.SSLError):
        requisicao_resiliente("https://repositorio.exemplo.br/oai", resilience=rm)
    assert mock_get.call_count == 1
    assert mock_get.call_args.kwargs["verify"] is True
    mock_sleep.assert_not_called()


def test_settings_le_configuracoes_do_ambiente_com_seguranca(monkeypatch):
    monkeypatch.setenv("PERMITIR_FALLBACK_TLS", "0")
    monkeypatch.setenv("MAX_WORKERS_PARALELOS", "abc")
    s = Settings.from_env()
    assert s.permitir_fallback_tls is False
    assert s.max_workers == 8

    monkeypatch.setenv("PERMITIR_FALLBACK_TLS", "sim")
    monkeypatch.setenv("MAX_WORKERS_PARALELOS", "0")
    s = Settings.from_env()
    assert s.permitir_fallback_tls is True
    assert s.max_workers == 1


# ---------------------------------------------------------------- diagnósticos E01–E08


def test_rate_limit_429_nao_dispara_e03():
    rm = ResilienceManager()
    rm.registrar_log("ERRO", "02.CROSSREF", "q", 429, 0, "Too Many Requests")
    diags = _diagnosticos(rm)
    assert any(d.startswith("[E02") for d in diags)
    assert not any(d.startswith("[E03") for d in diags)


@pytest.mark.parametrize(
    ("http", "esperado", "proibido"),
    [
        ("4000", None, "[E04"),
        ("404", "[E05", "[E04"),
        ("503", "[E03", "[E05"),
        ("414", "[E04", "[E05"),
        ("403", "[E01", "[E03"),
    ],
)
def test_codigos_http_sao_comparados_por_igualdade(http, esperado, proibido):
    rm = ResilienceManager()
    rm.registrar_log("AVISO", "12.ZENODO", "q", http, 0, "resposta")
    diags = _diagnosticos(rm)
    if esperado:
        assert any(d.startswith(esperado) for d in diags)
    assert not any(d.startswith(proibido) for d in diags)


def test_e03_e_e07_sao_separados_pelo_tipo_da_excecao():
    rede = ResilienceManager()
    rede.registrar_log("ERRO", "01.OPENALEX", "q", "EXCECAO", 0, descrever_excecao(requests.exceptions.ReadTimeout("lento")))
    assert [d[:4] for d in _diagnosticos(rede)] == ["[E03"]

    parsing = ResilienceManager()
    parsing.registrar_log("ERRO", "01.OPENALEX", "q", "EXCECAO", 0, descrever_excecao(JSONDecodeError("Expecting value", "", 0)))
    assert [d[:4] for d in _diagnosticos(parsing)] == ["[E07"]


# ---------------------------------------------------------------- conectores


@patch("metasearch.resilience.requests.get")
def test_pubmed_xml_sem_pubmedarticle_nao_vira_erro(mock_get, tmp_path):
    resp_search = MagicMock(status_code=200, json=lambda: {"esearchresult": {"idlist": ["1"]}})
    xml_livro = "<?xml version='1.0'?><PubmedArticleSet><PubmedBookArticle/></PubmedArticleSet>"
    resp_fetch = MagicMock(status_code=200, text=xml_livro)
    resp_fetch.json.side_effect = AssertionError("efetch XML não deve ser lido como JSON")
    mock_get.side_effect = [resp_search, resp_fetch]

    rm = ResilienceManager()
    assert consultar_pubmed("health", _settings(tmp_path), rm, DomainProfile(), ["health"]) == []
    assert dict(rm.erros_por_api) == {}
    assert rm.contagem_ok_por_api["32.PUBMED_NCBI"] == 0


@patch("metasearch.resilience.time.sleep")
@patch("metasearch.resilience.requests.get")
def test_falha_no_fallback_oai_do_scielo_e_registrada(mock_get, _sleep, tmp_path):
    html = MagicMock(status_code=200, headers={"Content-Type": "text/html"}, text="<html>portal</html>")
    falha = requests.exceptions.ConnectionError("queda")
    mock_get.side_effect = [html, falha, falha]

    rm = ResilienceManager()
    consultar_scielo("saude", _settings(tmp_path), rm, DomainProfile(), ["saude"])
    erros = " ".join(rm.erros_por_api["19.SCIELO"])
    assert "OAI_FALLBACK" in erros
    assert "ConnectionError" in erros


# ---------------------------------------------------------------- política de rede e User-Agent


def test_importar_resilience_nao_altera_a_rede_do_processo():
    codigo = (
        "import urllib3.util.connection as c; original = c.allowed_gai_family; "
        "import metasearch.resilience, metasearch.pipeline; "
        "print(c.allowed_gai_family is original)"
    )
    raiz_src = Path(__file__).resolve().parent.parent / "src"
    saida = subprocess.run(
        [sys.executable, "-c", codigo],
        env={**os.environ, "PYTHONPATH": str(raiz_src)},
        capture_output=True, text=True, check=True, timeout=60,
    )
    assert saida.stdout.strip() == "True"


def test_configurar_rede_padrao_forca_ipv4_explicitamente(monkeypatch):
    original = urllib3_cn.allowed_gai_family
    monkeypatch.setattr(urllib3_cn, "allowed_gai_family", original)  # restaurado ao fim do teste
    with warnings.catch_warnings():
        configurar_rede_padrao()
        assert urllib3_cn.allowed_gai_family().name == "AF_INET"
        assert any(f[2] is urllib3.exceptions.InsecureRequestWarning for f in warnings.filters)


@patch("metasearch.translator.requests.post")
@patch("metasearch.translator.requests.get")
def test_tradutor_e_corretor_se_identificam_com_user_agent(mock_get, mock_post):
    from metasearch.translator import sugerir_traducoes_cientificas, verificar_ortografia_termos

    mock_get.return_value = MagicMock(status_code=500)
    mock_post.return_value = MagicMock(status_code=500)
    sugerir_traducoes_cientificas("inovação")
    verificar_ortografia_termos(["inovacao"])

    chamadas = mock_get.call_args_list + mock_post.call_args_list
    assert len(chamadas) == 3  # Wikipédia, MyMemory e LanguageTool
    for chamada in chamadas:
        assert chamada.kwargs["headers"]["User-Agent"] == USER_AGENT_PADRAO


@patch("metasearch.translator.requests.post")
@patch("metasearch.translator.requests.get")
def test_tradutor_usa_somente_apis_publicas_documentadas(mock_get, mock_post):
    from metasearch.translator import sugerir_traducoes_cientificas, traduzir_pt_para_en, verificar_ortografia_termos

    mock_get.return_value = MagicMock(status_code=500)
    mock_post.return_value = MagicMock(status_code=500)
    sugerir_traducoes_cientificas("inovação")
    traduzir_pt_para_en("inovação")
    verificar_ortografia_termos(["inovacao"])

    hosts = {urlparse(c.args[0]).hostname for c in mock_get.call_args_list + mock_post.call_args_list}
    assert hosts == {"pt.wikipedia.org", "api.mymemory.translated.net", "api.languagetool.org"}
