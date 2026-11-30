from unittest.mock import MagicMock, patch

from metasearch.config import Settings
from metasearch.connectors import BLOCOS_CONECTORES, resolver_conectores
from metasearch.connectors.arxiv import consultar_arxiv
from metasearch.connectors.bdtd import consultar_bdtd_ibict
from metasearch.connectors.datacite import consultar_datacite
from metasearch.connectors.doaj import consultar_doaj
from metasearch.connectors.eric import consultar_eric
from metasearch.connectors.europe_pmc import consultar_europe_pmc
from metasearch.connectors.hal import consultar_hal_ccsd
from metasearch.connectors.la_referencia import consultar_la_referencia
from metasearch.connectors.oai_pmh import coletar_lote_oai_pmh_paralelo
from metasearch.connectors.openaire import consultar_openaire
from metasearch.connectors.semantic_scholar import consultar_semantic_scholar
from metasearch.loaders import DomainProfile, OaiEndpoint, simplificar_query_doaj
from metasearch.resilience import ResilienceManager
from metasearch.storage import (
    carregar_dataframe_consolidado,
    inicializar_checkpoint_db,
    salvar_checkpoint_query,
)


def _settings_teste(tmp_path) -> Settings:
    s = Settings(output_dir=tmp_path / "output", max_workers=2)
    s.delays = {k: 0.0 for k in s.delays}
    return s


def test_organizacao_em_blocos_e_simplificacao_doaj():
    assert set(BLOCOS_CONECTORES["geral"]) == {
        "openalex", "crossref", "doaj", "openaire", "zenodo", "dataverse",
        "oasisbr", "bdtd", "la_referencia"
    }
    assert "europe_pmc" in BLOCOS_CONECTORES["saude"]
    assert "eric" in BLOCOS_CONECTORES["educacao"]
    assert "semantic_scholar" not in BLOCOS_CONECTORES["geral"]
    assert "scielo" not in BLOCOS_CONECTORES["geral"]
    assert resolver_conectores(["crossref"], bloco="todos") == ["crossref"]

    q = simplificar_query_doaj('"open science" AND "reproducibility" NOT spam')
    assert "spam" not in q
    assert "open science" in q


def test_storage_exporta_exatamente_as_10_colunas_definidas(tmp_path):
    db = tmp_path / "out.db"
    csv = tmp_path / "out.csv"
    inicializar_checkpoint_db(db)
    salvar_checkpoint_query(
        db,
        csv,
        "open science",
        [{
            "ID_Registro": "2025-1234ABCD",
            "Fonte_API": "01.OPENALEX",
            "Perfil_Dominio": "generico",
            "Clusters_Detectados": "N/A",
            "Autores_Perfil": "N/A",
            "Projetos_Perfil": "N/A",
            "Tokens_Capturados": "KW:open science",
            "Score_Confianca": 0.75,
            "Titulo": "Estudo Limpo",
            "Autores": "Autor Teste",
            "Veiculo_Repositorio": "Revista Aberta",
            "Ano": "2025",
            "URL": "https://doi.org/10.1000/limpo",
        }],
    )
    df = carregar_dataframe_consolidado(db)
    assert list(df.columns) == [
        "ID_Registro",
        "Fonte_API",
        "Tokens_Capturados",
        "Score_Confianca",
        "Titulo",
        "Autores",
        "Veiculo_Repositorio",
        "Ano",
        "URL",
        "Query_Origem",
    ]


@patch("metasearch.resilience.requests.get")
def test_openaire_trata_results_none_sem_quebrar(mock_get, tmp_path):
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {"response": {"results": None}},
    )
    res = consultar_openaire("vazio", _settings_teste(tmp_path), ResilienceManager(), DomainProfile(), ["vazio"])
    assert res == []


@patch("metasearch.resilience.requests.get")
def test_novos_conectores_gerais_e_opcionais_sinteticos(mock_get, tmp_path):
    s = _settings_teste(tmp_path)
    rm = ResilienceManager()
    prof = DomainProfile()

    mock_get.return_value = MagicMock(
        status_code=200,
        headers={"Content-Type": "application/json"},
        json=lambda: {
            "results": [{
                "bibjson": {
                    "title": "DOAJ Open Science Article",
                    "abstract": "Open science methods.",
                    "author": [{"name": "Alice"}],
                    "year": "2024",
                    "journal": {"title": "DOAJ Journal"},
                    "link": [{"url": "https://doaj.org/article/1"}],
                }
            }]
        },
    )
    assert len(consultar_doaj("open science", s, rm, prof, ["open science"])) == 1

    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "response": {
                "results": {
                    "result": [{
                        "metadata": {
                            "oaf:entity": {
                                "oaf:result": {
                                    "title": {"$": "OpenAIRE Paper"},
                                    "description": {"$": "Open science EU"},
                                    "creator": [{"$": "Bob"}],
                                    "dateofacceptance": {"$": "2024-05-01"},
                                    "children": {"instance": [{"webresource": [{"url": {"$": "https://openaire.eu/1"}}]}]},
                                }
                            }
                        }
                    }]
                }
            }
        },
    )
    assert len(consultar_openaire("open science", s, rm, prof, ["open science"])) == 1

    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "response": {
                "docs": [{
                    "title_s": ["HAL Science Study"],
                    "abstract_s": ["Open research"],
                    "authFullName_s": ["Jean Dupont"],
                    "producedDateY_i": 2023,
                    "uri_s": "https://hal.science/hal-1",
                    "journalTitle_s": "HAL Archive",
                }]
            }
        },
    )
    assert len(consultar_hal_ccsd("open research", s, rm, prof, ["open research"])) == 1

    mock_get.return_value = MagicMock(
        status_code=200,
        headers={"Content-Type": "application/json"},
        json=lambda: {
            "records": [{
                "id": "bdtd1",
                "title": "Tese Brasileira Sintética",
                "summary": ["Ciência aberta no Brasil"],
                "authors": {"primary": {"Carlos Silva": {}}},
                "publicationDates": ["2024"],
                "urls": [],
                "institutions": ["UNESP"],
            }]
        },
    )
    assert "bdtd.ibict.br" in consultar_bdtd_ibict("ciência aberta", s, rm, prof, ["ciência aberta"])[0]["URL"]
    assert "lareferencia.info" in consultar_la_referencia("ciência aberta", s, rm, prof, ["ciência aberta"])[0]["URL"]

    xml_arxiv = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>http://arxiv.org/abs/2401.00001</id>
        <published>2024-01-10T00:00:00Z</published>
        <title>Preprint Test</title>
        <summary>Open science preprint.</summary>
        <author><name>Ada Lovelace</name></author>
      </entry>
    </feed>"""
    mock_get.return_value = MagicMock(status_code=200, text=xml_arxiv)
    assert len(consultar_arxiv("open science", s, rm, prof, ["open science"])) == 1

    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "resultList": {
                "result": [{
                    "title": "Public Health Study",
                    "abstractText": "Epidemiology research.",
                    "authorString": "Dr. House",
                    "journalTitle": "Health Journal",
                    "pubYear": "2024",
                    "doi": "10.1000/epmc",
                }]
            }
        },
    )
    assert len(consultar_europe_pmc("public health", s, rm, prof, ["public health"])) == 1

    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "response": {
                "docs": [{
                    "id": "ED123456",
                    "title": "Higher Education Reform",
                    "description": "University pedagogy.",
                    "author": ["Paulo Freire"],
                    "source": "Education Review",
                    "publicationdateyear": 2024,
                }]
            }
        },
    )
    assert "eric.ed.gov" in consultar_eric("higher education", s, rm, prof, ["higher education"])[0]["URL"]

    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "data": [{
                "id": "10.5281/zenodo.123",
                "attributes": {
                    "titles": [{"title": "Open Dataset"}],
                    "descriptions": [{"description": "Dataset description"}],
                    "creators": [{"name": "Data Author"}],
                    "publisher": "Zenodo",
                    "publicationYear": 2024,
                },
            }]
        },
    )
    assert "doi.org" in consultar_datacite("open dataset", s, rm, prof, ["open dataset"])[0]["URL"]


@patch("metasearch.resilience.requests.get")
def test_semantic_scholar_faz_retry_apos_429(mock_get, tmp_path):
    resp_429 = MagicMock(status_code=429, headers={}, text="Rate limited")
    resp_200 = MagicMock(
        status_code=200,
        json=lambda: {"data": [{"title": "Retry OK", "abstract": "open science", "year": 2025, "authors": []}]},
    )
    mock_get.side_effect = [resp_429, resp_200]
    res = consultar_semantic_scholar("open science", _settings_teste(tmp_path), ResilienceManager(), DomainProfile(), ["open science"])
    assert len(res) == 1
    assert mock_get.call_count == 2


@patch("metasearch.resilience.requests.get")
def test_oai_pmh_aborta_listrecords_se_identify_falhar(mock_get, tmp_path):
    mock_get.return_value = MagicMock(status_code=403, text="Forbidden")
    res = coletar_lote_oai_pmh_paralelo(
        [OaiEndpoint(codigo="UNI_OFF", url="https://uni.br/oai")],
        _settings_teste(tmp_path),
        ResilienceManager(),
        DomainProfile(),
        ["ciencia"],
    )
    assert res == []
    assert mock_get.call_count == 1


def test_resilience_gera_resumo_final_com_totais(tmp_path):
    log_file = tmp_path / "audit.log"
    rm = ResilienceManager(log_path=log_file)
    rm.registrar_log("SUCESSO", "01.OPENALEX", "q1", 200, 25, "Brutos=25", 1.2)
    rm.registrar_log("SUCESSO", "02.CROSSREF", "q1", 200, 15, "Brutos=15", 0.9)
    rm.registrar_resumo_final(total_unicos=34, elapsed_total=2.1)

    conteudo = log_file.read_text(encoding="utf-8")
    assert "RESUMO FINAL DA AUDITORIA" in conteudo
    assert "01.OPENALEX" in conteudo
    assert "TOTAL BRUTO SOMADO (todas as indexacoes) : 40" in conteudo
    assert "TOTAL UNICO CONSOLIDADO (SQLite/CSV/XLSX): 34" in conteudo


def test_auditoria_agrupa_por_query_com_erros_ao_final(tmp_path):
    log_file = tmp_path / "audit_grouped.log"
    rm = ResilienceManager(log_path=log_file, agrupar_por_query=True)
    rm.iniciar_bloco_query()
    rm.registrar_log("ERRO", "21.OASISBR_IBICT", "q1", "EXCECAO", 0, "Timeout simulado", 5.0)
    rm.registrar_log("SUCESSO", "01.OPENALEX", "q1", 200, 20, "Brutos=20", 1.0)
    rm.finalizar_bloco_query(1, 1, "EIXO_1", "q1", "geral", ["openalex", "oasisbr"], 18, 18)
    rm.registrar_resumo_final(total_unicos=18, elapsed_total=6.0)

    texto = log_file.read_text(encoding="utf-8")
    assert "[QUERY 1/1] EIXO: EIXO_1 | BLOCO: geral" in texto
    assert texto.index("01.OPENALEX") < texto.index("OCORRENCIAS / ERROS DESTA QUERY")
    assert texto.index("OCORRENCIAS / ERROS DESTA QUERY") < texto.index("21.OASISBR_IBICT")
    assert "2) ERROS E AVISOS OCORRIDOS NA SESSAO" in texto
