from unittest.mock import patch
import pandas as pd
import pytest

from metasearch.connectors import (
    filtrar_itens_por_entrada,
    resolver_selecao_combinada,
)
from metasearch.interactive import (
    _secao_navegacao_dupla,
    executar_modo_interativo,
    exibir_boas_vindas,
)
from metasearch.query_builder import (
    LARGURA_QUADRO,
    desenhar_nav_opcional,
    desenhar_quadro_multi,
    executar_construtor_guiado,
    vis_len,
)


def test_quadros_e_boas_vindas_tem_bordas_alinhadas(capsys):
    exibir_boas_vindas(True, "Conexão ativa")
    nav_42, _ = _secao_navegacao_dupla("4.2", passou_por_1_2b=True)
    nav_2, _ = _secao_navegacao_dupla("2", passou_por_1_2b=False)
    desenhar_quadro_multi([
        ["  Teste de linha longa indentada: " + ("abc " * 25)],
        ["\033[96m\033[1m44.\033[0m \033[93mTEMA_01_44      \033[0m | " + ("termo_longo " * 10)],
    ])
    desenhar_nav_opcional(nav_42)
    desenhar_nav_opcional(nav_2)
    out = capsys.readouterr().out
    linhas_borda = [ln for ln in out.splitlines() if any(ch in ln for ch in ("╭", "├", "│", "╰", "┌", "└"))]
    assert len(linhas_borda) > 25
    largura_esperada = 2 + LARGURA_QUADRO
    assert "\033[96m" in out and "44." in out
    for ln in linhas_borda:
        assert vis_len(ln) == largura_esperada, f"Linha desalinhada ({vis_len(ln)} != {largura_esperada}): {ln}"


def test_resolver_selecao_combinada_individual_e_todos():
    apis_comb, usar_oai, eti = resolver_selecao_combinada("1, 3")
    assert not usar_oai
    assert eti == ["geral", "saude"]
    assert "pubmed" in apis_comb

    apis_uni, oai_uni, _ = resolver_selecao_combinada("oasisbr, bdtd")
    assert not oai_uni
    assert apis_uni == ["oasisbr", "bdtd"]

    apis_todos, oai_todos, eti_todos = resolver_selecao_combinada("6")
    assert oai_todos is True
    assert len(apis_todos) == 14
    assert eti_todos == ["todos"]

    assert filtrar_itens_por_entrada(["openalex", "crossref", "doaj"], "1, 3") == ["openalex", "doaj"]

    with pytest.raises(ValueError):
        resolver_selecao_combinada("bloco_inexistente")


def test_secao_navegacao_dupla_ciente_de_1_2b_e_sem_numeros_confusos():
    linhas_com, mapa_com = _secao_navegacao_dupla("2", passou_por_1_2b=True)
    txt_com = "\n".join(linhas_com)
    assert mapa_com["v"] == "1.2b"
    assert "Etapa 1.2b" in txt_com
    assert "[v1a]" in txt_com
    assert "[v1]" in txt_com
    assert "1)" not in txt_com and "2)" not in txt_com

    linhas_sem, mapa_sem = _secao_navegacao_dupla("2", passou_por_1_2b=False)
    txt_sem = "\n".join(linhas_sem)
    assert mapa_sem["v"] == "1.2a"
    assert "1.2b" not in txt_sem
    assert "[v1]" in txt_sem
    assert "[v0]" in txt_sem


def test_modo_interativo_trava_sn_e_cancela(capsys):
    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("builtins.input", side_effect=["", "todos", "n"]),
    ):
        rc = executar_modo_interativo()
    out = capsys.readouterr().out
    assert rc == 0
    assert "Enter em branco não é permitido" in out
    assert "↳ [Não]" in out
    assert "[ONLINE]" in out


def test_modo_interativo_aborta_quando_offline(capsys):
    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(False, "Sem internet")),
        patch("builtins.input", side_effect=["", "n"]),
    ):
        rc = executar_modo_interativo()
    out = capsys.readouterr().out
    assert rc == 0
    assert "[OFFLINE]" in out
    assert "Enter em branco não é permitido" in out


def test_modo_interativo_todos_unificado_18_fontes_e_filtro_misto(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    modelo_raiz = tmp_path / "DESCRITORES_MODELO.txt"
    modelo_raiz.write_text("MODELO_ORIGINAL", encoding="utf-8")

    respostas = iter([
        "s",
        "6", "s",
        "2", "1, 3, 15, 16", "s",
        "1", "s",
        "DESCRITORES_MODELO", "pesquisa_01", "s",
        "pesquisador@unesp.br", "s",
        "2", "s",
        "1", "s",
    ])

    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
        patch("metasearch.interactive.abrir_arquivo_editor", return_value=True) as mock_editor,
        patch("metasearch.interactive.abrir_pasta_saida") as mock_abrir_pasta,
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])) as mock_pipe,
    ):
        rc = executar_modo_interativo()

    out = capsys.readouterr().out
    assert rc == 0
    assert "↳ [Sim]" in out
    assert "Navegação regressiva (opcional — caso queira voltar)" in out
    assert modelo_raiz.read_text(encoding="utf-8") == "MODELO_ORIGINAL"
    mock_editor.assert_called_once()
    mock_abrir_pasta.assert_called_once()
    assert mock_pipe.call_args.kwargs["apis_selecionadas"] == ["openalex", "doaj"]
    oai_cods = [ep.codigo for ep in mock_pipe.call_args.kwargs["oai_endpoints"]]
    assert oai_cods == ["REPOSITORIO_UNESP", "REPOSITORIO_IPEA"]


def test_modo_interativo_construtor_livre_aspas_zeradas_e_ortografia(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    respostas = iter([
        "s", "oasisbr, bdtd", "s", "1", "s",
        "etec_pesquisa", "s", "pesquisador@unesp.br", "s",
        "1",
        "ETEC", "s",
        "encomenda tecnologica (ETEC); inovacao", "s",
        "1", "ok", "s",
        "jogos", "s",
        "1", "1", "1, 2", "ok", "s",
        "4", "encomenda tecnológica (ETEC)", "2", "s",
        "1", "s",
        "1", "s",
    ])

    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("metasearch.query_builder.verificar_ortografia_termos", return_value={0: "encomenda tecnológica (ETEC)", 1: "inovação"}),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
        patch("metasearch.interactive.abrir_pasta_saida"),
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])) as mock_pipe,
    ):
        rc = executar_modo_interativo()

    out = capsys.readouterr().out
    assert rc == 0
    assert "NOVO MÓDULO: CONSTRUTOR BOOLEANO GUIADO" in out
    assert "Query_Origem" not in out
    assert mock_pipe.call_args.kwargs["apis_selecionadas"] == ["oasisbr", "bdtd"]
    queries_passadas = mock_pipe.call_args.kwargs["queries"]
    assert len(queries_passadas) == 2
    assert queries_passadas[0].query_canonica == '"encomenda tecnológica (ETEC)" NOT jogos'
    assert queries_passadas[1].query_canonica == '"encomenda tecnológica (ETEC)" AND (inovação OR inovacao) NOT jogos'


def test_navegacao_regressiva_1_2b_em_etapa2_e_salto_4_para_2_zera_etapa3(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    respostas = iter([
        "s", "1", "s", "2", "1, 2", "s", "1", "s",
        "v", "s",
        "1, 2", "s", "1", "s",
        "pesq_a", "s",
        "", "s",
        "v2", "s",
        "pesq_b", "s",
        "novo@unesp.br", "s",
        "2", "s", "1", "s",
    ])

    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
        patch("metasearch.interactive.abrir_arquivo_editor", return_value=True),
        patch("metasearch.interactive.abrir_pasta_saida"),
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])) as mock_pipe,
    ):
        rc = executar_modo_interativo()

    out = capsys.readouterr().out
    assert rc == 0
    assert "Voltar para Etapa 1.2b (Filtro Numérico usado antes)" in out
    assert "Nenhum e-mail foi registrado" in out
    assert "Retornando para Etapa 2 (Identificação da Pesquisa) (checkpoints limpos:" in out
    assert mock_pipe.call_args.kwargs["settings"].academic_email == "novo@unesp.br"
    assert mock_pipe.call_args.kwargs["settings"].output_dir.name == "pesq_b"


def test_erros_enter_em_branco_e_email_invalido(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    respostas = iter([
        "s",
        "", "oasisbr", "s",
        "", "1", "s",
        "", "pesq_err", "s",
        "texto_sem_arroba", "n",
        "", "", "s",
        "2", "s", "1", "s",
    ])

    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
        patch("metasearch.interactive.abrir_arquivo_editor", return_value=True),
        patch("metasearch.interactive.abrir_pasta_saida"),
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])),
    ):
        rc = executar_modo_interativo()

    out = capsys.readouterr().out
    assert rc == 0
    assert "NÃO é um endereço de e-mail válido" in out
    assert out.count("Enter em branco não é permitido") >= 4
    assert "↳ [Não]" in out and "↳ [Sim]" in out


def test_construtor_guiado_1_termo_volta_passo6_para_passo4():
    respostas = iter([
        "EIXO_1", "s", "ciencia aberta", "s", "ok", "s",
        "jogos", "s", "s",
        "v",
        "nenhum", "s", "s", "s", "1", "s",
    ])
    with (
        patch("metasearch.query_builder.verificar_ortografia_termos", return_value={}),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
    ):
        qs = executar_construtor_guiado(["openalex"])
    assert len(qs) == 1
    assert qs[0][0].query_canonica == "ciencia aberta"


def test_passos_3_4_5_automatico_e_etapa4_2_aceitam_enter_com_confirmacao(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    respostas = iter([
        "s", "oasisbr", "s", "1", "s",
        "pesq_fluida", "s", "", "s",
        "1",                       # Etapa 4.1 -> Construtor Guiado
        "EIXO_FLU", "s",           # Passo 1
        "inteligencia; defesa", "s",  # Passo 2
        "", "n",                   # Passo 3: Enter -> 'n' volta ao Passo 3 sem apagar!
        "1", "", "s",              # Passo 3: coloca aspas no 1 -> Enter -> 's' confirma!
        "", "s",                   # Passo 4: Enter vazio (sem exclusões NOT) -> 's' confirma!
        "2",                       # Passo 5: Combinações Automáticas
        "", "s",                   # Tema central: Enter vazio = nenhum -> 's' confirma!
        "1", "s",                  # Alcance: Duplas -> 's' confirma
        "1", "s",                  # Operador: AND -> 's' confirma
        "1", "s",                  # Aspas: Manter Passo 3 -> 's' confirma
        "s",                       # Passo 5 resumo final -> 's'
        "s",                       # Passo 6 sem sugestões -> 's'
        "1", "s",                  # Passo 7 -> Etapa 4.2
        "", "s",                   # Etapa 4.2: Enter vazio equivale a '1' -> confirmação final 's'!
    ])
    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("metasearch.query_builder.verificar_ortografia_termos", return_value={}),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
        patch("metasearch.interactive.abrir_pasta_saida"),
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])) as mock_pipe,
    ):
        rc = executar_modo_interativo()

    out = capsys.readouterr().out
    assert rc == 0
    assert "AÇÕES PRINCIPAIS — PRÉ-VISUALIZAÇÃO" in out
    assert out.index("Quadro") if False else out.index("Navegação regressiva (opcional") < out.index("▶▶ Sua escolha na Pré-Visualização")
    qs = mock_pipe.call_args.kwargs["queries"]
    assert len(qs) == 1
    assert qs[0].query_canonica == '"inteligencia" AND defesa'
