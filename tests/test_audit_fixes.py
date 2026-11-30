from unittest.mock import MagicMock, patch

from metasearch.config import Settings
from metasearch.connectors.scielo import consultar_scielo
from metasearch.loaders import (
    DomainProfile,
    carregar_keywords_txt,
    extrair_termos_de_query,
    limpar_query_para_busca_livre,
)
from metasearch.resilience import ResilienceManager
from metasearch.storage import (
    carregar_dataframe_consolidado,
    inicializar_checkpoint_db,
    salvar_checkpoint_query,
)


@patch("metasearch.resilience.requests.get")
def test_scielo_preserva_pid_completo_com_hifen(mock_get, tmp_path):
    mock_get.return_value = MagicMock(
        status_code=200,
        headers={"Content-Type": "application/json"},
        json=lambda: {
            "diaServerResponse": [{
                "response": {
                    "docs": [{
                        "ti": ["Artigo SciELO Teste"],
                        "ab": ["Resumo"],
                        "au": ["Autor Teste"],
                        "ta": ["Revista Teste"],
                        "da": "2024-01-01",
                        "id": "art-S0100-000120240001-scl",
                    }]
                }
            }]
        },
    )
    settings = Settings(output_dir=tmp_path)
    settings.delays = {k: 0.0 for k in settings.delays}
    res = consultar_scielo("teste", settings, ResilienceManager(), DomainProfile(), ["teste"])
    assert len(res) == 1
    assert "pid=S0100-000120240001" in res[0]["URL"]


def test_circuit_breaker_detecta_html_antibot_em_http_200():
    rm = ResilienceManager()
    for _ in range(3):
        rm.registrar_resultado_api("19.SCIELO", 200, "<!doctype html><html>not a bot</html>")
    assert rm.deve_executar_api("19.SCIELO") is False


def test_query_not_e_busca_livre_e_encoding_cp1252(tmp_path):
    termos = extrair_termos_de_query('("smart city" OR "cidades inteligentes") AND governance NOT "video game"')
    assert "smart city" in termos
    assert "governance" in termos
    assert "video game" not in termos

    limpa = limpar_query_para_busca_livre('("smart city" OR "cidades inteligentes") AND governance NOT "video game"')
    assert "video game" not in limpa
    assert "NOT" not in limpa
    assert "smart city" in limpa

    arq = tmp_path / "windows_ansi.txt"
    arq.write_bytes('EIXO | "ciência aberta"'.encode("cp1252"))
    queries = carregar_keywords_txt(arq)
    assert len(queries) == 1
    assert "ciência aberta" in queries[0].termos_chave


def test_storage_atualiza_registro_duplicado_quando_score_melhora(tmp_path):
    db = tmp_path / "test.db"
    csv = tmp_path / "test.csv"
    inicializar_checkpoint_db(db)

    reg_fraco = {
        "ID_Registro": "2025-AAA",
        "Fonte_API": "02.CROSSREF",
        "Perfil_Dominio": "generico",
        "Clusters_Detectados": "N/A",
        "Autores_Perfil": "N/A",
        "Projetos_Perfil": "N/A",
        "Tokens_Capturados": "Match_Indexador",
        "Score_Confianca": 0.1,
        "Titulo": "Estudo Duplicado",
        "Autores": "Autor não informado",
        "Veiculo_Repositorio": "Crossref",
        "Ano": "2025",
        "URL": "https://exemplo.org/1",
    }
    reg_rico = {**reg_fraco, "Fonte_API": "01.OPENALEX", "Score_Confianca": 0.85, "Autores": "Maria Silva"}

    novos1, total1 = salvar_checkpoint_query(db, csv, "q1", [reg_fraco])
    novos2, total2 = salvar_checkpoint_query(db, csv, "q2", [reg_rico])
    assert (novos1, total1) == (1, 1)
    assert (novos2, total2) == (0, 1)

    df = carregar_dataframe_consolidado(db)
    assert df.loc[0, "Fonte_API"] == "01.OPENALEX"
    assert df.loc[0, "Score_Confianca"] == 0.85
    assert df.loc[0, "Autores"] == "Maria Silva"
