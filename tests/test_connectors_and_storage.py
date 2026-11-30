from unittest.mock import MagicMock, patch

from metasearch.config import Settings
from metasearch.connectors.crossref import consultar_crossref
from metasearch.connectors.oai_pmh import coletar_lote_oai_pmh_paralelo
from metasearch.connectors.oasisbr import consultar_oasisbr_ibict
from metasearch.connectors.openalex import consultar_openalex
from metasearch.connectors.scielo import consultar_scielo
from metasearch.connectors.semantic_scholar import consultar_semantic_scholar
from metasearch.loaders import DomainProfile, OaiEndpoint, QueryItem
from metasearch.pipeline import executar_pipeline
from metasearch.resilience import ResilienceManager


def _settings_teste(tmp_path) -> Settings:
    s = Settings(output_dir=tmp_path / "output", max_workers=2)
    s.delays = {k: 0.0 for k in s.delays}
    return s


@patch("metasearch.resilience.requests.get")
def test_semantic_scholar_nao_envia_header_chave_quando_vazia(mock_get, tmp_path):
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "data": [{
                "title": "Synthetic Open Science Paper",
                "abstract": "Testing open science metadata.",
                "year": 2025,
                "venue": "Synthetic Journal",
                "authors": [{"name": "Jane Doe"}],
                "externalIds": {"DOI": "10.1234/s2"},
            }]
        },
    )
    settings = _settings_teste(tmp_path)
    rm = ResilienceManager()
    res = consultar_semantic_scholar("open science", settings, rm, DomainProfile(), ["open science"])

    assert len(res) == 1
    assert res[0]["Fonte_API"] == "03.SEMANTIC_SCHOLAR"
    headers_enviados = mock_get.call_args.kwargs["headers"]
    assert "x-api-key" not in headers_enviados


@patch("metasearch.resilience.requests.get")
def test_openalex_fallback_sem_chave_quando_chave_invalida(mock_get, tmp_path):
    resp_401 = MagicMock(status_code=401, text="Unauthorized")
    resp_200 = MagicMock(
        status_code=200,
        json=lambda: {
            "results": [{
                "title": "OpenAlex Synthetic Study",
                "abstract_inverted_index": {"Open": [0], "science": [1]},
                "publication_year": 2024,
                "doi": "https://doi.org/10.1234/oa",
                "primary_location": {"source": {"display_name": "OpenAlex Journal"}},
                "authorships": [{"author": {"display_name": "Fulano Teste"}}],
            }]
        },
    )
    mock_get.side_effect = [resp_401, resp_200]

    settings = _settings_teste(tmp_path)
    settings.openalex_api_key = "chave_invalida_sintetica"
    rm = ResilienceManager()
    res = consultar_openalex("open science", settings, rm, DomainProfile(), ["open science"])

    assert rm.openalex_fallback_sem_chave is True
    assert len(res) == 1
    assert res[0]["Titulo"] == "OpenAlex Synthetic Study"


@patch("metasearch.resilience.requests.get")
def test_crossref_scielo_oasisbr_e_oai_pmh_sinteticos(mock_get, tmp_path):
    settings = _settings_teste(tmp_path)
    rm = ResilienceManager()
    prof = DomainProfile()

    # Crossref
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "message": {
                "items": [{
                    "title": ["Crossref Synthetic Title"],
                    "abstract": "<p>Reproducibility study</p>",
                    "container-title": ["CR Journal"],
                    "issued": {"date-parts": [[2023]]},
                    "DOI": "10.1000/cr",
                    "author": [{"given": "Maria", "family": "Silva"}],
                }]
            }
        },
    )
    assert len(consultar_crossref("reproducibility", settings, rm, prof, ["reproducibility"])) == 1

    # SciELO
    mock_get.return_value = MagicMock(
        status_code=200,
        headers={"Content-Type": "application/json"},
        json=lambda: {
            "diaServerResponse": [{
                "response": {
                    "docs": [{
                        "ti": ["Artigo SciELO Sintético"],
                        "ab": ["Resumo de ciência aberta"],
                        "au": ["João Souza"],
                        "ta": ["Revista Brasileira Teste"],
                        "da": "2024-01-01",
                        "id": "S0100-000120240001",
                    }]
                }
            }]
        },
    )
    assert len(consultar_scielo("ciência aberta", settings, rm, prof, ["ciência aberta"])) == 1

    # Oasisbr / IBICT
    mock_get.return_value = MagicMock(
        status_code=200,
        headers={"Content-Type": "application/json"},
        json=lambda: {
            "records": [{
                "id": "rec123",
                "title": "Dissertação Sintética IBICT",
                "summary": ["Repositórios institucionais"],
                "authors": {"primary": {"Ana Lima": {}}},
                "publicationDates": ["2022"],
                "urls": [],
            }]
        },
    )
    res_oasis = consultar_oasisbr_ibict("repositórios", settings, rm, prof, ["repositórios"])
    assert len(res_oasis) == 1
    assert "oasisbr.ibict.br" in res_oasis[0]["URL"]

    # OAI-PMH XML
    xml_oai = """<?xml version="1.0" encoding="UTF-8"?>
    <OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"
             xmlns:dc="http://purl.org/dc/elements/1.1/">
      <ListRecords>
        <record><metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/">
          <dc:title>Ciencia Aberta na Universidade</dc:title>
          <dc:description>Estudo sobre ciencia aberta</dc:description>
          <dc:creator>Autor OAI</dc:creator>
          <dc:date>2024</dc:date>
          <dc:identifier>https://repo.uni.br/handle/1</dc:identifier>
        </oai_dc:dc></metadata></record>
      </ListRecords>
    </OAI-PMH>"""
    mock_get.return_value = MagicMock(status_code=200, text=xml_oai)
    endpoints = [OaiEndpoint(codigo="UNI_FAKE", url="https://repo.uni.br/oai")]
    res_oai = coletar_lote_oai_pmh_paralelo(endpoints, settings, rm, prof, ["ciencia aberta"])
    assert len(res_oai) == 1


@patch("metasearch.resilience.requests.get")
def test_pipeline_completo_deduplica_e_faz_checkpoint_sqlite(mock_get, tmp_path):
    # Mesmo título retornado por 2 APIs diferentes -> deve deduplicar para 1 registro no SQLite
    def fake_get(url, **kwargs):
        if "crossref.org" in url:
            return MagicMock(
                status_code=200,
                json=lambda: {
                    "message": {
                        "items": [{
                            "title": ["Titulo Unico Deduplicado"],
                            "abstract": "Open science",
                            "container-title": ["Journal A"],
                            "issued": {"date-parts": [[2025]]},
                            "DOI": "10.1000/dup",
                            "author": [],
                        }]
                    }
                },
            )
        return MagicMock(
            status_code=200,
            json=lambda: {
                "results": [{
                    "title": "Titulo Unico Deduplicado",
                    "abstract_inverted_index": {"Open": [0], "science": [1]},
                    "publication_year": 2025,
                    "doi": "https://doi.org/10.1000/dup",
                    "primary_location": {"source": {"display_name": "Journal A"}},
                    "authorships": [],
                }]
            },
        )

    mock_get.side_effect = fake_get
    settings = _settings_teste(tmp_path)
    queries = [QueryItem(eixo="TESTE", query_canonica="open science", termos_chave=["open science"])]

    df1 = executar_pipeline(queries, settings, apis_selecionadas=["openalex", "crossref"])
    assert len(df1) == 1
    assert settings.db_path.exists()
    assert settings.csv_path.exists()
    assert settings.log_path.exists()

    # Segunda execução com a mesma query: não deve refazer requisições HTTP (usa checkpoint SQLite)
    mock_get.reset_mock()
    df2 = executar_pipeline(queries, settings, apis_selecionadas=["openalex", "crossref"])
    assert len(df2) == 1
    assert mock_get.call_count == 0
