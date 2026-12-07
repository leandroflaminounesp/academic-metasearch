"""Contrato comum dos conectores (connectors/base.py): vale para todas as fontes do catálogo (offline)."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from metasearch.config import Settings
from metasearch.connectors import CONECTORES_DISPONIVEIS
from metasearch.connectors.base import (
    ConsultaFonte,
    FonteRest,
    RegistroBruto,
    consultar_fonte_rest,
    executar_consulta,
)
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager

TERMOS = ["open science"]
CONECTORES = sorted(CONECTORES_DISPONIVEIS.items())


def _settings(tmp_path) -> Settings:
    s = Settings(output_dir=tmp_path / "out", max_workers=2)
    s.delays = {k: 0.0 for k in s.delays}
    return s


def _resposta(status=200, json_data=None, text="", ctype="application/json"):
    r = MagicMock(status_code=status, text=text, headers={"Content-Type": ctype})
    r.json.return_value = json_data if json_data is not None else {}
    return r


@pytest.mark.parametrize(("nome", "consultar"), CONECTORES)
def test_circuit_breaker_aberto_impede_qualquer_requisicao(nome, consultar, tmp_path):
    rm = ResilienceManager()
    rm.deve_executar_api = lambda api: False
    with patch("metasearch.resilience.requests.get") as mock_get:
        assert consultar("open science", _settings(tmp_path), rm, DomainProfile(), TERMOS) == []
    mock_get.assert_not_called()
    assert rm.contagem_ok_por_api == {}


@pytest.mark.parametrize(("nome", "consultar"), CONECTORES)
def test_rate_limit_antes_da_requisicao_e_user_agent_em_todas(nome, consultar, tmp_path):
    eventos = []
    rm = ResilienceManager()
    rm.respeitar_rate_limit = lambda api, delay: eventos.append(("rate_limit", api, delay))
    settings = _settings(tmp_path)
    settings.delays[nome] = 0.0123

    def get_falso(url, **kwargs):
        eventos.append(("get", kwargs["headers"]["User-Agent"], kwargs["resilience"]))
        return _resposta(status=503, text="indisponivel")

    with patch("metasearch.connectors.base.requisicao_resiliente", side_effect=get_falso):
        consultar("open science", settings, rm, DomainProfile(), TERMOS)

    assert eventos[0][0] == "rate_limit"
    assert eventos[0][2] == 0.0123  # usa o delay configurado para a fonte
    gets = [e for e in eventos if e[0] == "get"]
    assert gets, "o conector deve consultar a fonte"
    assert all(ua == settings.user_agent and res is rm for _, ua, res in gets)


@pytest.mark.parametrize(("nome", "consultar"), CONECTORES)
def test_excecao_na_fonte_e_isolada_e_registrada(nome, consultar, tmp_path):
    rm = ResilienceManager()
    with patch("metasearch.connectors.base.requisicao_resiliente", side_effect=requests.exceptions.ReadTimeout("lento")):
        assert consultar("open science", _settings(tmp_path), rm, DomainProfile(), TERMOS) == []
    erros = " ".join(" ".join(v) for v in rm.erros_por_api.values())
    assert "ReadTimeout" in erros


@pytest.mark.parametrize(("nome", "consultar"), CONECTORES)
def test_resposta_sem_o_formato_esperado_nao_derruba_o_motor(nome, consultar, tmp_path):
    rm = ResilienceManager()
    resp = _resposta(text="<html>portal fora do ar</html>", ctype="text/html")
    resp.json.side_effect = ValueError("Expecting value")
    with patch("metasearch.connectors.base.requisicao_resiliente", return_value=resp):
        assert consultar("open science", _settings(tmp_path), rm, DomainProfile(), TERMOS) == []


def test_conectores_de_busca_so_acessam_a_rede_pela_base():
    pasta = Path(__file__).resolve().parent.parent / "src" / "metasearch" / "connectors"
    # unpaywall é um resolvedor auxiliar de DOI (não é fonte de busca do catálogo)
    permitidos = {"base.py", "unpaywall.py", "__init__.py"}
    for arquivo in pasta.glob("*.py"):
        if arquivo.name not in permitidos:
            texto = arquivo.read_text(encoding="utf-8")
            assert "requisicao_resiliente" not in texto, arquivo.name
            assert "requests.get" not in texto, arquivo.name


# ---------------------------------------------------------------- base


def _fonte_exemplo(**extra) -> FonteRest:
    """Um conector completo em poucas linhas: o que muda de uma fonte para outra."""
    return FonteRest(
        nome_api="99.FONTE_EXEMPLO",
        url="https://api.exemplo.org/busca",
        delay_key="exemplo",
        delay_padrao=0.0,
        extrair_itens=lambda dados: dados.get("itens", []),
        mapear_item=lambda it: RegistroBruto(it["titulo"], "", it.get("autor", ""), "Exemplo", "2024", it["url"]),
        **extra,
    )


@patch("metasearch.resilience.requests.get")
def test_fonte_declarativa_ponta_a_ponta(mock_get, tmp_path):
    mock_get.return_value = _resposta(json_data={"itens": [
        {"titulo": "Open science in practice", "autor": "Silva, A.", "url": "https://ex.org/1"},
        {"titulo": "Unrelated", "url": "https://ex.org/2"},
    ]})
    rm = ResilienceManager()
    settings = _settings(tmp_path)
    settings.score_minimo = 0.1
    res = consultar_fonte_rest(_fonte_exemplo(), "open science", settings, rm, DomainProfile(), TERMOS, {"q": "x"})

    assert [r["Titulo"] for r in res] == ["Open science in practice"]
    assert res[0]["Fonte_API"] == "99.FONTE_EXEMPLO"
    assert mock_get.call_args.kwargs["params"] == {"q": "x"}
    assert mock_get.call_args.kwargs["timeout"] == settings.timeout_padrao
    assert rm.contagem_ok_por_api["99.FONTE_EXEMPLO"] == 1


@pytest.mark.parametrize("nivel", ["ERRO", "AVISO"])
def test_falha_http_registrada_no_nivel_declarado(nivel, tmp_path):
    rm = ResilienceManager()
    rm.registrar_log = MagicMock()
    with patch("metasearch.connectors.base.requisicao_resiliente", return_value=_resposta(status=500, text="x" * 300)):
        consultar_fonte_rest(_fonte_exemplo(nivel_falha_http=nivel), "q", _settings(tmp_path), rm, DomainProfile(), TERMOS)
    args = rm.registrar_log.call_args.args
    assert args[:6] == (nivel, "99.FONTE_EXEMPLO", "q", 500, 0, "x" * 100)


def test_exigir_json_trata_html_com_http_200_como_falha(tmp_path):
    rm = ResilienceManager()
    rm.registrar_log = MagicMock()
    html = _resposta(text="<html>desafio anti-bot</html>", ctype="text/html")
    with patch("metasearch.connectors.base.requisicao_resiliente", return_value=html):
        res = consultar_fonte_rest(_fonte_exemplo(exigir_json=True), "q", _settings(tmp_path), rm, DomainProfile(), TERMOS)
    assert res == []
    html.json.assert_not_called()
    assert rm.registrar_log.call_args.args[0] == "ERRO"


def test_falha_no_meio_devolve_o_que_ja_foi_aprovado_e_registra(tmp_path):
    rm = ResilienceManager()

    def corpo(consulta: ConsultaFonte) -> None:
        consulta.adicionar(RegistroBruto("Open science aprovado", "", "", "Ex", "2024", "https://ex.org/1"))
        raise KeyError("campo_inesperado")

    res = executar_consulta(
        "99.FONTE_EXEMPLO", "q", _settings(tmp_path), rm, DomainProfile(), TERMOS, corpo, delay_key="x", delay_padrao=0.0,
        query_log="q registrada",
    )
    assert len(res) == 1
    assert "KeyError" in " ".join(rm.erros_por_api["99.FONTE_EXEMPLO"])
