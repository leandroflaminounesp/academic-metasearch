"""Etapas do assistente interativo e passos do Construtor Guiado testados um a um (offline).

Cada etapa é uma função que recebe o estado e devolve a próxima etapa; aqui ela é exercitada isoladamente,
com respostas sintéticas no lugar do teclado e sem abrir editor, pasta ou rede.
"""

from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from metasearch import interactive as it
from metasearch import query_builder as qb
from metasearch.connectors import resolver_selecao_combinada
from metasearch.loaders import OaiEndpoint, QueryItem


def _teclado(*respostas: str):
    """Simula o teclado; falha se a etapa pedir mais respostas do que o roteiro previu."""
    fila = iter(respostas)

    def _input(_prompt: str = "") -> str:
        try:
            return next(fila)
        except StopIteration:
            raise AssertionError("A etapa pediu mais respostas do que o roteiro previa.") from None

    return patch("builtins.input", side_effect=_input)


def _qi(eixo: str = "TEMA_01", expr: str = '"open science"') -> QueryItem:
    return QueryItem(eixo=eixo, query_canonica=expr, termos_chave=["open science"])


# ------------------------------------------------------------------ conexão


def test_conexao_online_segue_sem_perguntar():
    with _teclado():
        assert it._resolver_conexao(True, "Conexão ativa") is True


@pytest.mark.parametrize(
    ("respostas", "esperado"),
    [
        (("s", "s"), True),  # seguir offline, confirmado
        (("x", "n"), False),  # opção inválida, depois sair
        (("", "s", "n", "n"), False),  # Enter em branco, offline recusado, sair
    ],
)
def test_conexao_offline_pergunta_ate_decidir(respostas, esperado):
    with _teclado(*respostas):
        assert it._resolver_conexao(False, "Sem internet") is esperado


def test_conexao_offline_reconecta_com_r():
    with _teclado("r"), patch.object(it, "verificar_conexao_internet", return_value=(True, "ok")) as verif:
        assert it._resolver_conexao(False, "Sem internet") is True
    verif.assert_called_once()


# ------------------------------------------------------------------ etapas 0, 1.1, 1.2a, 1.2b


def test_etapa_0_sair_ou_iniciar():
    with _teclado("n"):
        assert it._etapa_0_inicio(it._EstadoAssistente()) == it._SAIR
    with _teclado("s"):
        assert it._etapa_0_inicio(it._EstadoAssistente()) == "1.1"


def test_etapa_1_1_confirma_selecao_e_preenche_estado():
    est = it._EstadoAssistente()
    oai = [OaiEndpoint(codigo="repo_teste", url="https://repo.exemplo.org/oai")]
    with _teclado("1a", "s"):
        assert it._etapa_1_1_selecao(est, oai) == "1.2a"
    apis, usar_oai, etiquetas = resolver_selecao_combinada("1a")
    assert est.apis_sel == apis and est.apis_base_grupo == apis
    assert est.oai_sel == (oai if usar_oai else [])
    assert est.etiquetas == etiquetas and est.bloco_label == "+".join(etiquetas)
    assert est.etapa1_1_confirmada and not est.passou_por_1_2b


@pytest.mark.parametrize("respostas", [("",), ("base_inexistente",), ("1a", "n")])
def test_etapa_1_1_repete_sem_alterar_estado(respostas):
    est = it._EstadoAssistente()
    with _teclado(*respostas):
        assert it._etapa_1_1_selecao(est, []) == "1.1"
    assert est == it._EstadoAssistente()


def _estado_com_fontes() -> it._EstadoAssistente:
    est = it._EstadoAssistente()
    with _teclado("1a", "s"):
        it._etapa_1_1_selecao(est, [])
    return est


def test_etapa_1_2a_aceita_filtra_ou_repete():
    est = _estado_com_fontes()
    with _teclado("2"):
        assert it._etapa_1_2a_fontes_ativas(est) == "1.2b"
    with _teclado("1", "n"):
        assert it._etapa_1_2a_fontes_ativas(est) == "1.2a"
    with _teclado("9"):
        assert it._etapa_1_2a_fontes_ativas(est) == "1.2a"
    with _teclado("1", "s"):
        assert it._etapa_1_2a_fontes_ativas(est) == "2"
    assert est.etapa1_final_confirmada


def test_etapa_1_2a_navegacao_volta_para_1_1_limpando_checkpoint():
    est = _estado_com_fontes()
    with _teclado("v", "s"):
        assert it._etapa_1_2a_fontes_ativas(est) == "1.1"
    assert not est.etapa1_1_confirmada


def test_etapa_1_2b_remove_fonte_pelo_numero():
    est = _estado_com_fontes()
    primeira, *demais = est.apis_sel
    with _teclado("-1", "s"):
        assert it._etapa_1_2b_filtro_numerico(est) == "1.2a"
    assert est.apis_sel == demais and primeira not in est.apis_sel
    assert est.passou_por_1_2b


def test_etapa_1_2b_filtro_invalido_ou_recusado_nao_altera():
    est = _estado_com_fontes()
    antes = list(est.apis_sel)
    with _teclado("999"):
        assert it._etapa_1_2b_filtro_numerico(est) == "1.2b"
    with _teclado("1", "n"):
        assert it._etapa_1_2b_filtro_numerico(est) == "1.2b"
    assert est.apis_sel == antes and not est.passou_por_1_2b


# ------------------------------------------------------------------ etapa 2


def test_etapa_2_cria_pasta_da_pesquisa(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    est = it._EstadoAssistente()
    with _teclado("estudo_sintetico", "s"):
        assert it._etapa_2_identificacao(est) == "3"
    assert est.nome_pesquisa == "estudo_sintetico" and est.etapa2_confirmada
    assert est.pasta_pesquisa == Path("pesquisas") / "estudo_sintetico"
    assert (tmp_path / "pesquisas" / "estudo_sintetico" / "estudo_sintetico.txt").is_file()


def test_etapa_2_pasta_existente_pede_outro_nome_ou_reaproveita(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pasta = tmp_path / "pesquisas" / "estudo_sintetico"
    pasta.mkdir(parents=True)
    txt = pasta / "estudo_sintetico.txt"
    txt.write_text("TEMA_01 | conteudo do pesquisador\n", encoding="utf-8")

    with _teclado("estudo_sintetico", "s", "2"):
        assert it._etapa_2_identificacao(it._EstadoAssistente()) == "2"

    est = it._EstadoAssistente()
    with _teclado("estudo_sintetico", "s", "1", "s"):  # reaproveita o .txt existente
        assert it._etapa_2_identificacao(est) == "3"
    assert "conteudo do pesquisador" in txt.read_text(encoding="utf-8")


def test_etapa_2_nome_em_branco_repete():
    with _teclado(""):
        assert it._etapa_2_identificacao(it._EstadoAssistente()) == "2"


# ------------------------------------------------------------------ etapa 3


def test_etapa_3_email_valido_registrado(monkeypatch):
    monkeypatch.delenv("ACADEMIC_EMAIL", raising=False)
    est = it._EstadoAssistente()
    with _teclado("pesquisador@exemplo.org", "s"):
        assert it._etapa_3_email(est) == "4.1"
    assert est.academic_email == "pesquisador@exemplo.org" and est.etapa3_confirmada
    assert it.os.environ["ACADEMIC_EMAIL"] == "pesquisador@exemplo.org"


def test_etapa_3_em_branco_exige_confirmacao_e_limpa_variavel(monkeypatch):
    monkeypatch.setenv("ACADEMIC_EMAIL", "anterior@exemplo.org")
    est = it._EstadoAssistente()
    with _teclado("", "n"):
        assert it._etapa_3_email(est) == "3"
    with _teclado("", "s"):
        assert it._etapa_3_email(est) == "4.1"
    assert est.academic_email == "" and "ACADEMIC_EMAIL" not in it.os.environ


def test_etapa_3_email_invalido_so_com_confirmacao(monkeypatch):
    monkeypatch.delenv("ACADEMIC_EMAIL", raising=False)
    with _teclado("sem-arroba", "n"):
        assert it._etapa_3_email(it._EstadoAssistente()) == "3"


# ------------------------------------------------------------------ etapas 4.1 e 4.2


def _estado_ate_etapa_4(tmp_path) -> it._EstadoAssistente:
    est = it._EstadoAssistente()
    est.apis_sel = ["openalex"]
    est.caminho_txt = tmp_path / "estudo.txt"
    est.caminho_txt.write_text("", encoding="utf-8")
    return est


def test_etapa_4_1_construtor_cancelado_volta_ao_menu(tmp_path):
    est = _estado_ate_etapa_4(tmp_path)
    with _teclado("1"), patch.object(it, "executar_construtor_guiado", return_value=[]):
        assert it._etapa_4_1_buscas(est) == "4.1"
    assert not est.etapa4_1_confirmada


def test_etapa_4_1_construtor_salva_buscas_no_txt(tmp_path):
    est = _estado_ate_etapa_4(tmp_path)
    geradas = [(_qi(), "en")]
    with _teclado("1"), patch.object(it, "executar_construtor_guiado", return_value=geradas) as construtor:
        assert it._etapa_4_1_buscas(est) == "4.2"
    construtor.assert_called_once_with(["openalex"])
    assert est.queries_com_idioma == geradas and est.etapa4_1_confirmada
    assert 'TEMA_01 | "open science"' in est.caminho_txt.read_text(encoding="utf-8")


def test_etapa_4_1_modo_txt_carrega_descritores_editados(tmp_path):
    est = _estado_ate_etapa_4(tmp_path)
    est.caminho_txt.write_text('EIXO_A | "ciência aberta" AND dados\n', encoding="utf-8")
    with _teclado("2", "s"), patch.object(it, "abrir_arquivo_editor", return_value=True) as editor:
        assert it._etapa_4_1_buscas(est) == "4.2"
    editor.assert_called_once_with(est.caminho_txt)
    assert est.queries_com_idioma is not None
    assert [(q.eixo, idioma) for q, idioma in est.queries_com_idioma] == [("EIXO_A", "multi")]


def test_etapa_4_1_modo_txt_vazio_e_erro_recuperavel(tmp_path):
    est = _estado_ate_etapa_4(tmp_path)
    with _teclado("2", "s"), patch.object(it, "abrir_arquivo_editor", return_value=False):
        assert it._etapa_4_1_buscas(est) == "4.1"
    assert not est.etapa4_1_confirmada


def test_etapa_4_2_navega_ou_libera_a_busca():
    est = it._EstadoAssistente()
    lista = [(_qi(), "en")]
    with patch.object(it, "_previsualizar_e_personalizar_por_indexer", return_value=("nav:3", [], lista)):
        assert it._etapa_4_2_previsualizacao(est) == "3"
    assert est.queries_finais == [] and est.queries_com_idioma == lista

    with patch.object(it, "_previsualizar_e_personalizar_por_indexer", return_value=("executar", [_qi()], lista)):
        assert it._etapa_4_2_previsualizacao(est) == it._EXECUTAR
    assert est.queries_finais == [_qi()]


# ------------------------------------------------------------------ busca final e despachante


def _estado_pronto(tmp_path) -> it._EstadoAssistente:
    est = it._EstadoAssistente(apis_sel=["openalex"], bloco_label="geral", pasta_pesquisa=tmp_path / "pesq")
    est.queries_finais = [_qi()]
    return est


def test_executar_busca_sem_resultados_da_dica_e_abre_pasta(tmp_path, capsys):
    est = _estado_pronto(tmp_path)
    with (
        patch.object(it, "executar_pipeline", return_value=pd.DataFrame()) as pipe,
        patch.object(it, "abrir_pasta_saida") as abrir,
    ):
        assert it._executar_busca(est) == 0
    assert pipe.call_args.kwargs["apis_selecionadas"] == ["openalex"]
    assert pipe.call_args.kwargs["queries"] == [_qi()]
    abrir.assert_called_once()
    assert "DICA INTELIGENTE" in capsys.readouterr().out


def test_executar_busca_interrompida_devolve_130(tmp_path):
    with (
        patch.object(it, "executar_pipeline", side_effect=KeyboardInterrupt),
        patch.object(it, "abrir_pasta_saida") as abrir,
    ):
        assert it._executar_busca(_estado_pronto(tmp_path)) == 130
    abrir.assert_not_called()


def test_despachante_segue_as_etapas_ate_executar():
    visitadas = []

    def etapa(proxima):
        def _f(est, *args):
            visitadas.append(proxima)
            return proxima
        return _f

    with (
        patch.object(it, "verificar_conexao_internet", return_value=(True, "ok")),
        patch.object(it, "exibir_boas_vindas"),
        patch.object(it, "_etapa_0_inicio", side_effect=etapa("1.1")),
        patch.object(it, "_etapa_1_1_selecao", side_effect=etapa("2")),
        patch.object(it, "_etapa_2_identificacao", side_effect=etapa("4.2")),
        patch.object(it, "_etapa_4_2_previsualizacao", side_effect=etapa(it._EXECUTAR)),
        patch.object(it, "_executar_busca", return_value=0) as busca,
    ):
        assert it.executar_modo_interativo() == 0
    assert visitadas == ["1.1", "2", "4.2", it._EXECUTAR]
    busca.assert_called_once()


def test_despachante_sai_sem_buscar():
    with (
        patch.object(it, "verificar_conexao_internet", return_value=(True, "ok")),
        patch.object(it, "exibir_boas_vindas"),
        patch.object(it, "_etapa_0_inicio", return_value=it._SAIR),
        patch.object(it, "_executar_busca") as busca,
    ):
        assert it.executar_modo_interativo() == 0
    busca.assert_not_called()


# ------------------------------------------------------------------ Construtor Guiado


def _ctx(tema_num: int = 1) -> qb._ContextoPasso:
    return qb._ContextoPasso(r=qb._TemaRascunho(nome_eixo=f"TEMA_{tema_num:02d}"), tema_num=tema_num, n_pos=0, queries_finais=[])


def test_passo_1_define_eixo_normalizado():
    ctx = _ctx()
    with _teclado("Defesa nacional", "s"):
        assert qb._passo_1_eixo(ctx) == 2
    assert ctx.r.nome_eixo == "Defesa_nacional" and ctx.r.nome_definido


@pytest.mark.parametrize("respostas", [("",), ("!!!",), ("Defesa", "n")])
def test_passo_1_repete_sem_nome_valido_ou_sem_confirmacao(respostas):
    ctx = _ctx()
    with _teclado(*respostas):
        assert qb._passo_1_eixo(ctx) == 1
    assert ctx.r.nome_eixo == "TEMA_01" and not ctx.r.nome_definido


def test_separar_descritores_remove_duplicados_e_detecta_aspas():
    termos, aspas = qb._separar_descritores('"open science"; ciência  aberta, Open Science;;')
    assert termos == ["open science", "ciência aberta"]
    assert aspas == {0: True, 1: False}


def test_interpretar_exclusoes_aceita_numero_e_texto():
    assert qb._interpretar_exclusoes('2, "revisão narrativa"; 9; editorial', ["inovação", "defesa"]) == [
        ("defesa", False),
        ("revisão narrativa", True),
        ("editorial", False),
    ]


def test_construtor_numera_temas_e_acumula_buscas():
    temas_vistos = []

    def passo_unico(ctx):
        temas_vistos.append((ctx.tema_num, ctx.r.nome_eixo))
        ctx.queries_finais.append((_qi(ctx.r.nome_eixo), "en"))
        return qb._NOVO_TEMA if ctx.tema_num < 3 else qb._CONCLUIR

    with patch.dict(qb._PASSOS_CONSTRUTOR, {1: passo_unico}), patch.object(qb, "_exibir_abertura_construtor"):
        resultado = qb.executar_construtor_guiado(["openalex"])
    assert temas_vistos == [(1, "TEMA_01"), (2, "TEMA_02"), (3, "TEMA_03")]
    assert [q.eixo for q, _ in resultado] == ["TEMA_01", "TEMA_02", "TEMA_03"]


def test_construtor_cancelado_descarta_tudo():
    def cancela_no_segundo_tema(ctx):
        ctx.queries_finais.append((_qi(), "en"))
        return qb._NOVO_TEMA if ctx.tema_num == 1 else qb._CANCELAR_TEMA

    with patch.dict(qb._PASSOS_CONSTRUTOR, {1: cancela_no_segundo_tema}), patch.object(qb, "_exibir_abertura_construtor"):
        assert qb.executar_construtor_guiado(["openalex"]) == []


def test_todos_os_passos_do_construtor_estao_registrados():
    assert sorted(qb._PASSOS_CONSTRUTOR) == list(range(1, qb._TOTAL_PASSOS + 2))
