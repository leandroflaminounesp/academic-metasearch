import json
from pathlib import Path
import subprocess
import sys
import pytest

from metasearch.loaders import (
    DomainProfile,
    carregar_domain_profile,
    carregar_keywords_txt,
    carregar_oai_endpoints_txt,
    extrair_termos_de_query,
    gerar_modelo_keywords_txt,
)


def test_carregar_keywords_txt_ignora_comentarios_e_duplicatas(tmp_path):
    arquivo = tmp_path / "keywords.txt"
    arquivo.write_text(
        "# Comentário inicial\n\n"
        'EIXO_A | "open science" AND reproducibility\n'
        'EIXO_A | "open science" AND reproducibility\n'
        "acesso aberto\n",
        encoding="utf-8",
    )

    queries = carregar_keywords_txt(arquivo)
    assert len(queries) == 2
    assert queries[0].eixo == "EIXO_A"
    assert "open science" in queries[0].termos_chave
    assert "reproducibility" in queries[0].termos_chave
    assert queries[1].eixo == "BUSCA_05"


def test_carregar_keywords_txt_inexistente_ou_vazio(tmp_path):
    with pytest.raises(FileNotFoundError):
        carregar_keywords_txt(tmp_path / "nao_existe.txt")

    vazio = tmp_path / "vazio.txt"
    vazio.write_text("# apenas comentários\n   \n", encoding="utf-8")
    with pytest.raises(ValueError):
        carregar_keywords_txt(vazio)


def test_extrair_termos_remove_operadores_booleanos():
    termos = extrair_termos_de_query('"base aberta" AND ciencia OR inovacao NOT ruido')
    assert "base aberta" in termos
    assert "ciencia" in termos
    assert "AND" not in termos
    assert "OR" not in termos
    assert "NOT" not in termos


def test_carregar_oai_endpoints_e_profile_reservado(tmp_path):
    oai = tmp_path / "oai.txt"
    oai.write_text("# header\nUNI_TESTE | https://repositorio.exemplo.edu.br/oai\n", encoding="utf-8")
    endpoints = carregar_oai_endpoints_txt(oai)
    assert len(endpoints) == 1
    assert endpoints[0].codigo == "UNI_TESTE"

    prof_padrao = carregar_domain_profile(None)
    assert prof_padrao.nome == "generico"
    assert prof_padrao.autores_rede == {}

    prof_file = tmp_path / "perfil.json"
    prof_file.write_text(
        json.dumps({"nome": "perfil_teste", "termos_reforco": {"metadados": 4.0}}),
        encoding="utf-8",
    )
    prof_custom = carregar_domain_profile(prof_file)
    assert isinstance(prof_custom, DomainProfile)
    assert prof_custom.nome == "perfil_teste"
    assert prof_custom.termos_reforco["metadados"] == 4.0


def test_gerar_modelo_keywords_txt_protege_sobrescrita_e_valida_leitura(tmp_path):
    destino = tmp_path / "minha_busca.txt"
    gerar_modelo_keywords_txt(destino)
    assert destino.exists()

    queries = carregar_keywords_txt(destino)
    assert len(queries) == 4

    with pytest.raises(FileExistsError):
        gerar_modelo_keywords_txt(destino)


def test_cli_gerar_txt_end_to_end(tmp_path):
    raiz = Path(__file__).resolve().parent.parent
    destino = tmp_path / "nova_pesquisa.txt"
    proc = subprocess.run(
        [sys.executable, "main.py", "--gerar-txt", str(destino)],
        cwd=raiz,
        capture_output=True,
        text=True,
        check=True,
    )
    assert destino.exists()
    assert "Modelo gerado com sucesso" in proc.stdout
    assert len(carregar_keywords_txt(destino)) == 4
