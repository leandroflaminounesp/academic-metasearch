from pathlib import Path
from unittest.mock import patch
import pandas as pd
import pytest

from metasearch.connectors import (
    filtrar_itens_por_entrada,
    resolver_selecao_combinada,
)
from metasearch.interactive import executar_modo_interativo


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


def test_modo_interativo_trava_sn_e_cancela(capsys):
    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("builtins.input", side_effect=["", "todos", "n"]),
    ):
        rc = executar_modo_interativo()
    out = capsys.readouterr().out
    assert rc == 0
    assert "Digite apenas 's' para sim ou 'n' para não" in out
    assert "Consulte diversas bases científicas gratuitas ao mesmo tempo e receba resultados organizados." in out
    assert "[ONLINE]" in out
    assert "(3 bases)" in out


def test_modo_interativo_aborta_quando_offline(capsys):
    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(False, "Sem internet")),
        patch("builtins.input", side_effect=["n"]),
    ):
        rc = executar_modo_interativo()
    out = capsys.readouterr().out
    assert rc == 0
    assert "[OFFLINE]" in out


def test_modo_interativo_todos_unificado_18_fontes_e_filtro_misto(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    modelo_raiz = tmp_path / "DESCRITORES_MODELO.txt"
    modelo_raiz.write_text("MODELO_ORIGINAL", encoding="utf-8")

    # 1..14 = REST (BASES_ATIVAS_PADRAO), 15..18 = OAI-PMH (15=REPOSITORIO_UNESP, 16=REPOSITORIO_IPEA)
    respostas = iter([
        "s",                      # Trava [s/n]
        "6",                      # Seleciona 'todos' (23 fontes unificadas)
        "s",                      # Confirma seleção
        "2",                      # Escolher pelos números na lista unificada 1..23
        "1, 3, 15, 16",           # Filtra REST e OAI-PMH juntos de uma vez!
        "1",                      # Confirma fontes e avança (etapa única!)
        "DESCRITORES_MODELO",     # Bloqueado
        "pesquisa_01",            # Nome da pesquisa
        "pesquisador@unesp.br",   # E-mail
        "s",                      # Confirma e-mail
        "2",                      # Modo Avançado (.txt)
        "s",                      # Carregar pré-visualização
        "1",                      # Aprovar e rodar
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
    assert "Fontes ativas (" in out and "bases diretas" in out and "repositórios OAI-PMH" in out
    assert modelo_raiz.read_text(encoding="utf-8") == "MODELO_ORIGINAL"
    mock_editor.assert_called_once()
    mock_abrir_pasta.assert_called_once()
    assert mock_pipe.call_args.kwargs["apis_selecionadas"] == ["openalex", "doaj"]
    oai_cods = [ep.codigo for ep in mock_pipe.call_args.kwargs["oai_endpoints"]]
    assert oai_cods == ["REPOSITORIO_UNESP", "REPOSITORIO_IPEA"]


def test_modo_interativo_construtor_livre_aspas_zeradas_e_edicao_manual_ortografia(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    respostas = iter([
        "s",                                             # Iniciar
        "oasisbr, bdtd",                                 # Seleciona 2 indexadores diretos
        "s",                                             # Confirma seleção
        "1",                                             # Confirma fontes
        "etec_pesquisa",                                 # Nome
        "pesquisador@unesp.br",                          # E-mail
        "s",                                             # Confirma e-mail
        "1",                                             # Modo [1] Assistente Guiado
        "ETEC",                                          # Etapa 1: nome
        "",                                              # Confirma Etapa 1
        "encomenda tecnologica (ETEC); inovacao; jogos", # Etapa 2: termos
        "",                                              # Confirma Etapa 2
        "1",                                             # Etapa 3: ADICIONA aspas apenas no item 1
        "",                                              # Confirma Etapa 3
        "3",                                             # Etapa 4: excluir 'jogos'
        "",                                              # Manter sem aspas na exclusão
        "",                                              # Confirma Etapa 4
        "1",                                             # Etapa 5: Construtor Livre
        "1",                                             # Linha 1: apenas o termo 1 sozinho
        "1, 2",                                          # Linha 2: 1 AND 2
        "",                                              # Enter conclui as linhas
        "",                                              # Confirma Etapa 5
        "4",                                             # Etapa 6: 4ª opção (editar manualmente)
        "encomenda tecnológica (ETEC)",                  # Novo texto manual
        "2",                                             # Etapa 6: item 2 -> AMBAS ('inovação OR inovacao')
        "",                                              # Sem ajustes manuais adicionais na lista PT
        "1",                                             # Etapa 7: tradução PT + EN
        "",                                              # Aprovar traduções
        "1",                                             # Etapa 8: seguir para pré-visualização
        "1",                                             # Aprovar pré-visualização e iniciar
    ])

    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("metasearch.query_builder.verificar_ortografia_termos", return_value={0: "encomenda tecnológica (ETEC)", 1: "inovação"}),
        patch("metasearch.query_builder.traduzir_lista_termos", return_value=[
            ("encomenda tecnológica (ETEC)", "technological order (ETEC)", "MyMemory"),
            ("inovação", "innovation", "MyMemory"),
            ("jogos", "games", "MyMemory"),
        ]),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
        patch("metasearch.interactive.abrir_pasta_saida"),
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])) as mock_pipe,
    ):
        rc = executar_modo_interativo()

    assert rc == 0
    assert mock_pipe.call_args.kwargs["apis_selecionadas"] == ["oasisbr", "bdtd"]
    queries_passadas = mock_pipe.call_args.kwargs["queries"]
    assert len(queries_passadas) == 4
    assert queries_passadas[0].query_canonica == '"encomenda tecnológica (ETEC)" NOT jogos'
    assert queries_passadas[1].query_canonica == '"encomenda tecnológica (ETEC)" AND (inovação OR inovacao) NOT jogos'
    assert queries_passadas[2].query_canonica == '"technological order (ETEC)" NOT games'
    assert queries_passadas[3].query_canonica == '"technological order (ETEC)" AND innovation NOT games'
