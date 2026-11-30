from unittest.mock import MagicMock, patch
import requests

from metasearch.resilience import ResilienceManager, requisicao_resiliente, sanitizar_detalhe


def test_circuit_breaker_desativa_api_apos_falhas_fatais(tmp_path):
    rm = ResilienceManager(log_path=tmp_path / "audit.log")
    assert rm.deve_executar_api("01.OPENALEX") is True

    # 403 soma 2 pontos por falha; com limite 6, 3 falhas consecutivas desativam
    for _ in range(3):
        rm.registrar_resultado_api("01.OPENALEX", 403, "Forbidden")

    assert rm.deve_executar_api("01.OPENALEX") is False


def test_circuit_breaker_detecta_antibot_html_em_202():
    rm = ResilienceManager()
    for _ in range(3):
        rm.registrar_resultado_api("19.SCIELO", 202, "<!doctype html> not a bot anubis")
    assert rm.deve_executar_api("19.SCIELO") is False


def test_sanitizar_detalhe_oculta_chaves():
    limpo = sanitizar_detalhe("Erro em https://api.exemplo.org?api_key=SEGREDO123&q=teste")
    assert "SEGREDO123" not in limpo
    assert "api_key=***" in limpo


@patch("metasearch.resilience.requests.get")
def test_requisicao_resiliente_faz_fallback_ssl(mock_get):
    resposta_ok = MagicMock(status_code=200)
    mock_get.side_effect = [requests.exceptions.SSLError("Certificado inválido"), resposta_ok]

    resp = requisicao_resiliente("https://repositorio.exemplo.gov.br/oai")
    assert resp.status_code == 200
    assert mock_get.call_count == 2
    assert mock_get.call_args_list[0].kwargs["verify"] is True
    assert mock_get.call_args_list[1].kwargs["verify"] is False
