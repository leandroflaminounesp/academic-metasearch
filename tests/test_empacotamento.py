"""Empacotamento, versão única, CLI instalável e guarda de rede da suíte (offline)."""

from pathlib import Path
import re
import socket
import tomllib

import pytest
import requests

import metasearch
from metasearch import cli

RAIZ = Path(__file__).resolve().parent.parent


def _pyproject() -> dict:
    return tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))


def _nome_pacote(requisito: str) -> str:
    return re.split(r"[<>=!~\[; ]", requisito, maxsplit=1)[0].strip().lower()


def test_versao_tem_fonte_unica_no_pacote():
    projeto = _pyproject()
    assert "version" in projeto["project"]["dynamic"]
    assert projeto["tool"]["setuptools"]["dynamic"]["version"]["attr"] == "metasearch.__version__"

    manifest = (RAIZ / "manifest.yaml").read_text(encoding="utf-8")
    versao_manifest = re.search(r'^\s*version:\s*"([^"]+)"', manifest, re.MULTILINE)
    assert versao_manifest is not None
    assert versao_manifest.group(1) == metasearch.__version__


def test_documentos_citam_a_contagem_de_testes_do_manifest():
    manifest = (RAIZ / "manifest.yaml").read_text(encoding="utf-8")
    contagem = re.search(r"^\s*test_count:\s*(\d+)", manifest, re.MULTILINE)
    assert contagem is not None
    n = contagem.group(1)
    roteiro = (RAIZ / "docs" / "ROTEIRO_PITCH.md").read_text(encoding="utf-8")
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    spec = (RAIZ / "docs" / "specs" / "project_spec.md").read_text(encoding="utf-8")
    assert f"{n} testes" in roteiro and f"{n} passed" in roteiro
    assert f"{n} passed" in readme and f"{n} testes" in readme
    assert f"`{n}` testes" in spec


def test_readme_e_agents_citam_todos_os_documentos_modulos_e_skills():
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    agents = (RAIZ / "AGENTS.md").read_text(encoding="utf-8")
    documentos = [p.name for p in (RAIZ / "docs").rglob("*.md")]
    modulos = [p.name for p in (RAIZ / "src" / "metasearch").glob("*.py") if p.name != "__init__.py"]
    assert [nome for nome in documentos + modulos if nome not in readme] == []
    skills = [p.parent.name for pasta in (".github/skills", ".agents/skills") for p in (RAIZ / pasta).glob("*/SKILL.md")]
    assert len(skills) == 7
    assert [nome for nome in skills if f"`{nome}`" not in agents] == []


def test_manifest_descreve_os_mesmos_conectores_repositorios_e_colunas_do_codigo(tmp_path):
    from metasearch.connectors import CONECTORES_DISPONIVEIS
    from metasearch.storage import carregar_dataframe_consolidado, inicializar_checkpoint_db

    manifest = (RAIZ / "manifest.yaml").read_text(encoding="utf-8")
    bloco = manifest.split("\nconnectors:", 1)[1].split("\nquality:", 1)[0]
    listas = {chave: re.findall(r'"([^"]+)"', itens) for chave, itens in re.findall(r"^\s*(\w+):\s*\[([^\]]*)\]", bloco, re.MULTILINE)}
    oai = listas.pop("university_oai_pmh")
    legados = listas.pop("legacy_cli_optional")
    rest = {nome for nomes in listas.values() for nome in nomes}
    assert (len(rest), len(oai), len(legados)) == (14, 4, 3)
    assert rest | set(legados) == set(CONECTORES_DISPONIVEIS)

    linhas_oai = (RAIZ / "data" / "oai_endpoints.example.txt").read_text(encoding="utf-8").splitlines()
    codigos = [linha.split("|")[0].strip().lower() for linha in linhas_oai if linha.strip() and not linha.lstrip().startswith("#")]
    assert len(codigos) == len(oai) and all(any(nome in codigo for codigo in codigos) for nome in oai)

    colunas_manifest = re.findall(r'^\s*- "([^"]+)"', manifest.split("columns:", 1)[1].split("\nconnectors:", 1)[0], re.MULTILINE)
    db = tmp_path / "checkpoint.db"
    inicializar_checkpoint_db(db)
    assert list(carregar_dataframe_consolidado(db).columns) == colunas_manifest


def test_dependencias_do_pyproject_e_requirements_estao_alinhadas():
    runtime = {_nome_pacote(d) for d in _pyproject()["project"]["dependencies"]}
    linhas = (RAIZ / "requirements.txt").read_text(encoding="utf-8").splitlines()
    requirements = {_nome_pacote(linha) for linha in linhas if linha.strip() and not linha.startswith("#")}
    assert runtime <= requirements
    assert requirements - runtime <= {"pytest"}  # requirements.txt também instala o executor de testes


def test_comando_instalavel_aponta_para_a_cli():
    assert _pyproject()["project"]["scripts"]["academic-metasearch"] == "metasearch.cli:main"
    assert callable(cli.main)


def test_cli_aceita_argumentos_explicitos(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "configurar_rede_padrao", lambda: None)
    destino = tmp_path / "estudo.txt"
    assert cli.main(["--gerar-txt", str(destino)]) == 0
    assert destino.exists()
    assert "Modelo gerado com sucesso" in capsys.readouterr().out


def test_cli_sem_argumentos_abre_o_modo_interativo(monkeypatch):
    monkeypatch.setattr(cli, "configurar_rede_padrao", lambda: None)
    monkeypatch.setattr(cli, "executar_modo_interativo", lambda: 7)
    assert cli.main([]) == 7


def test_guarda_da_suite_bloqueia_rede_real():
    with pytest.raises(RuntimeError, match="rede real"):
        socket.create_connection(("api.openalex.org", 443), timeout=1)
    with pytest.raises(RuntimeError, match="rede real"):
        requests.get("https://api.crossref.org/works", timeout=1)
