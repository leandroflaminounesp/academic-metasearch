from pathlib import Path
from unittest.mock import patch
import pandas as pd
import pytest

from metasearch.connectors import (
    filtrar_itens_por_entrada,
    resolver_selecao_combinada,
)
from metasearch.interactive import executar_modo_interativo, exibir_boas_vindas
from metasearch.query_builder import LARGURA_QUADRO, vis_len


def test_quadros_e_boas_vindas_tem_bordas_alinhadas(capsys):
    exibir_boas_vindas(True, "Conexão ativa")
    out = capsys.readouterr().out
    linhas_borda = [
        ln for ln in out.splitlines()
        if any(ch in ln for ch in ("╭", "├", "│", "╰"))
    ]
    assert len(linhas_borda) > 20
    largura_esperada = 2 + LARGURA_QUADRO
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
        "s",                      # Trava [Sim/Não]
        "6",                      # Etapa 1.1: seleciona 'todos' (18 fontes ativas)
        "s",                      # Confirma seleção -> Etapa 1.2
        "2",                      # Etapa 1.2: filtro numérico
        "1, 3, 15, 16",           # Filtra REST e OAI-PMH juntos de uma vez!
        "1",                      # Confirma fontes -> Etapa 2
        "DESCRITORES_MODELO",     # Etapa 2: bloqueado
        "pesquisa_01",            # Etapa 2: nome válido
        "s",                      # Etapa 2: confirma nome da pesquisa -> Etapa 3
        "pesquisador@unesp.br",   # Etapa 3: e-mail
        "s",                      # Etapa 3: confirma e-mail -> Etapa 4.1
        "2",                      # Etapa 4.1: Modo Avançado (.txt)
        "s",                      # Carrega pré-visualização (4.2)
        "1",                      # Aprova e roda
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
        "s",                                             # Iniciar nova pesquisa
        "oasisbr, bdtd",                                 # Seleciona 2 indexadores diretos
        "s",                                             # Confirma seleção
        "1",                                             # Confirma fontes
        "etec_pesquisa",                                 # Etapa 2: nome da pesquisa
        "s",                                             # Etapa 2: confirma nome
        "pesquisador@unesp.br",                          # Etapa 3: e-mail
        "s",                                             # Etapa 3: confirma e-mail
        "1",                                             # Etapa 4.1: Assistente Guiado
        "ETEC",                                          # Passo 1: nome do tema
        "encomenda tecnologica (ETEC); inovacao",        # Passo 2: termos positivos
        "1",                                             # Passo 3: ALTERNA aspas apenas no item 1
        "",                                              # Passo 3: Enter confirma aspas e avança
        "jogos",                                         # Passo 4: novo termo de ruído (exclusão NOT)
        "1",                                             # Passo 5: Construtor Livre
        "1",                                             # Linha 1: termo 1 sozinho
        "1, 2",                                          # Linha 2: 1 AND 2
        "",                                              # Conclui linhas livres (Enter)
        "4",                                             # Passo 6: opção 4 (editar manualmente)
        "encomenda tecnológica (ETEC)",                  # Novo texto manual para item 1
        "2",                                             # Passo 6: item 2 -> AMBAS ('inovação OR inovacao')
        "1",                                             # Resumo: seguir para pré-visualização
        "1",                                             # Pré-visualização: aprovar e iniciar
    ])

    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("metasearch.query_builder.verificar_ortografia_termos", return_value={0: "encomenda tecnológica (ETEC)", 1: "inovação"}),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
        patch("metasearch.interactive.abrir_pasta_saida"),
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])) as mock_pipe,
    ):
        rc = executar_modo_interativo()

    assert rc == 0
    assert mock_pipe.call_args.kwargs["apis_selecionadas"] == ["oasisbr", "bdtd"]
    queries_passadas = mock_pipe.call_args.kwargs["queries"]
    assert len(queries_passadas) == 2
    assert queries_passadas[0].query_canonica == '"encomenda tecnológica (ETEC)" NOT jogos'
    assert queries_passadas[1].query_canonica == '"encomenda tecnológica (ETEC)" AND (inovação OR inovacao) NOT jogos'


def test_modo_interativo_retorno_preserva_estado_e_sn_colorido(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    respostas = iter([
        "s",                      # Iniciar
        "1",                      # Etapa 1.1: grupo geral (9 bases)
        "s",                      # Confirma geral -> Etapa 1.2
        "2",                      # Etapa 1.2: filtro numérico
        "1, 2",                   # Mantém só openalex, crossref -> volta para Etapa 1.2
        "1",                      # Confirma fontes -> Etapa 2
        "pesquisa_rev",           # Etapa 2: nome
        "s",                      # Etapa 2: confirma nome -> Etapa 3
        "v",                      # Etapa 3: volta para Etapa 2!
        "",                       # Etapa 2: Enter mantém 'pesquisa_rev' -> Etapa 3
        "v",                      # Etapa 3 -> Etapa 2
        "v",                      # Etapa 2 -> Etapa 1.2 (deve manter openalex, crossref!)
        "1",                      # Etapa 1.2: confirma fontes preservadas -> Etapa 2
        "",                       # Etapa 2: mantém 'pesquisa_rev' -> Etapa 3
        "pesquisador@unesp.br",   # Etapa 3: e-mail
        "s",                      # Confirma e-mail -> Etapa 4.1
        "2",                      # Modo Avançado (.txt)
        "s",                      # Carrega .txt -> Pré-Visualização (4.2)
        "1",                      # Aprova e roda
    ])
    prompts_vistos = []
    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("builtins.input", side_effect=lambda prompt="": (prompts_vistos.append(prompt), next(respostas))[1]),
        patch("metasearch.interactive.abrir_arquivo_editor", return_value=True),
        patch("metasearch.interactive.abrir_pasta_saida"),
        patch("metasearch.interactive.executar_pipeline", return_value=pd.DataFrame([{"Titulo": "OK"}])) as mock_pipe,
    ):
        rc = executar_modo_interativo()

    out = capsys.readouterr().out
    assert rc == 0
    assert any("Sim (s)" in pr and "Não (n)" in pr and "\033[92m" in pr and "\033[91m" in pr for pr in prompts_vistos)
    assert "[ETAPA 1.2a — FONTES ATIVAS E RESUMO]" in out
    assert mock_pipe.call_args.kwargs["apis_selecionadas"] == ["openalex", "crossref"]


def test_modo_interativo_erros_etapa1_1_e_1_2_exibem_quadro_vermelho(capsys):
    respostas = iter([
        "s",                 # Iniciar
        "codigo_invalido",   # Etapa 1.1 inválida -> deve mostrar quadro vermelho ETAPA 1.1
        "1",                 # Etapa 1.1 válida (geral)
        "s",                 # Confirma seleção -> Etapa 1.2
        "99",                # Etapa 1.2 opção inválida -> deve mostrar quadro vermelho ETAPA 1.2
        "4",                 # Opção 4 -> retorna ao início (Sim/Não) sem encerrar à força
        "n",                 # Agora o usuário escolhe sair na tela inicial
    ])
    with (
        patch("metasearch.interactive.verificar_conexao_internet", return_value=(True, "Conexão ativa")),
        patch("builtins.input", side_effect=lambda _: next(respostas)),
    ):
        rc = executar_modo_interativo()

    out = capsys.readouterr().out
    assert rc == 0
    assert "[ERRO DE VALIDAÇÃO — ETAPA 1.1 (SELEÇÃO DE FONTES)]" in out
    assert "[ERRO DE VALIDAÇÃO — ETAPA 1.2a (FONTES ATIVAS)]" in out
    assert "Digite apenas 1 (confirmar todas), 2 (Etapa 1.2b filtro numérico)" in out


def test_modo_interativo_etapa2_confirma_e_etapa3_valida_email_sem_arroba_e_em_branco(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ACADEMIC_EMAIL", raising=False)

    respostas = iter([
        "s",                 # Iniciar
        "oasisbr",           # Etapa 1.1: base única
        "s",                 # Confirma seleção
        "1",                 # Etapa 1.2: confirma fontes -> Etapa 2
        "nome_errado",       # Etapa 2: nome digitado
        "n",                 # Etapa 2: NÃO confirma! Quer trocar
        "pesquisa_certa",    # Etapa 2: novo nome
        "s",                 # Etapa 2: confirma -> Etapa 3
        "texto_sem_arroba",  # Etapa 3: texto sem '@' -> erro!
        "n",                 # Etapa 3: não forçar texto inválido
        "",                  # Etapa 3: deixa em branco (sem e-mail)
        "s",                 # Etapa 3: confirma prosseguir em branco -> Etapa 4.1
        "2",                 # Etapa 4.1: Modo Avançado (.txt)
        "s",                 # Pré-Visualização (4.2)
        "1",                 # Aprova e roda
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
    assert "NÃO é um endereço de e-mail válido" in out
    assert "Seguindo sem e-mail informado (em branco)" in out
    assert mock_pipe.call_args.kwargs["settings"].academic_email == ""
