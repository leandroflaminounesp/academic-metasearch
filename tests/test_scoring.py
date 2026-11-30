from metasearch.loaders import DomainProfile
from metasearch.scoring import (
    avaliar_e_formatar_registro,
    classificar_registro,
    reconstruir_resumo_openalex,
)


def test_scoring_modo_generico_com_keywords_do_usuario():
    score, conf, cols = classificar_registro(
        titulo="Open Science and Reproducibility in Digital Repositories",
        resumo="This paper discusses open science standards.",
        autores="Silva, A.",
        ano=2025,
        url="https://doi.org/10.1000/sintetico",
        termos_query=["open science", "reproducibility"],
    )
    assert score > 0
    assert 0.0 < conf <= 1.0
    assert cols["Perfil_Dominio"] == "generico"
    assert "KW:open science" in cols["Tokens_Capturados"]


def test_scoring_espaco_reservado_prosopografia_e_coautoria():
    perfil_sintetico = DomainProfile(
        nome="prosopografia_sintetica",
        autores_rede={
            "Autor Ficticio Um": {"cluster": "C1", "aliases": ["Autor Ficticio Um"], "projetos": ["P1"]},
            "Autor Ficticio Dois": {"cluster": "C2", "aliases": ["Autor Ficticio Dois"], "projetos": ["P2"]},
        },
    )
    score, _, cols = classificar_registro(
        titulo="Estudo bibliométrico sintético",
        resumo="Análise de redes acadêmicas.",
        autores="Autor Ficticio Um; Autor Ficticio Dois",
        ano=2024,
        termos_query=["bibliométrico"],
        profile=perfil_sintetico,
    )
    assert score >= 17.0  # 2 autores (12) + bônus coautoria (5) + termo
    assert "COAUTORIA_REDE:2" in cols["Tokens_Capturados"]
    assert "C1" in cols["Clusters_Detectados"]
    assert "P2" in cols["Projetos_Perfil"]


def test_escudo_anti_ruido_e_desambiguacao_janela():
    perfil_filtro = DomainProfile(
        nome="filtro_teste",
        bloqueios_ruido=["ruido_biomedico_ficticio"],
        regras_desambiguacao={
            "alfa": {"positivas": ["repositorio", "academico"], "stop": ["proteina", "enzima"]}
        },
    )

    bloqueado = avaliar_e_formatar_registro(
        titulo="Estudo sobre ruido_biomedico_ficticio",
        resumo="Texto qualquer",
        autores_str="Pesquisador X",
        local="Revista Teste",
        ano=2025,
        url="https://exemplo.org/1",
        fonte_api="TESTE",
        profile=perfil_filtro,
    )
    assert bloqueado == []

    homonimo_bloqueado = avaliar_e_formatar_registro(
        titulo="Analise de alfa em proteina e enzima",
        resumo="Ensaio bioquimico",
        autores_str="Pesquisador Y",
        local="Revista Teste",
        ano=2025,
        url="https://exemplo.org/2",
        fonte_api="TESTE",
        profile=perfil_filtro,
    )
    assert homonimo_bloqueado == []


def test_reconstruir_resumo_openalex():
    resumo = reconstruir_resumo_openalex({"Ciência": [0], "aberta": [1], "funciona": [2]})
    assert resumo == "Ciência aberta funciona"
