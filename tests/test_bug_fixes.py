from unittest.mock import MagicMock, patch
from openpyxl import load_workbook
import pandas as pd

from metasearch.config import Settings
from metasearch.connectors.openaire import consultar_openaire
from metasearch.connectors.pubmed import consultar_pubmed
from metasearch.connectors.scielo import consultar_scielo
from metasearch.loaders import (
    DomainProfile,
    QueryItem,
    extrair_termos_not,
    simplificar_query_doaj,
)
from metasearch.pipeline import executar_pipeline
from metasearch.resilience import ResilienceManager, sanitizar_detalhe
from metasearch.scoring import avaliar_e_formatar_registro
from metasearch.storage import (
    carregar_dataframe_consolidado,
    exportar_resultados,
    inicializar_checkpoint_db,
    salvar_checkpoint_query,
)


def _settings(tmp_path) -> Settings:
    s = Settings(output_dir=tmp_path / "out", max_workers=2)
    s.delays = {k: 0.0 for k in s.delays}
    return s


def test_exclusao_not_bloqueia_registro_no_scoring():
    termos_not = extrair_termos_not('("smart city" OR "cidades inteligentes") AND governance NOT ("video game" OR "jogos")')
    assert "video game" in termos_not
    assert "jogos" in termos_not

    bloqueado = avaliar_e_formatar_registro(
        titulo="Smart city governance platform",
        resumo="This paper analyzes a video game simulation.",
        autores_str="Autor A",
        local="Journal",
        ano=2025,
        url="https://exemplo.org/1",
        fonte_api="02.CROSSREF",
        termos_query=["smart city", "governance"],
        termos_not=termos_not,
    )
    assert bloqueado == []


def test_doaj_preserva_operador_and_e_remove_not():
    q = simplificar_query_doaj('("open science" OR "ciência aberta") AND "reproducibility" NOT "spam"')
    assert "spam" not in q
    assert " AND " in q
    assert "reproducibility" in q


def test_deduplicacao_ignora_acentos_e_salva_eixo_em_query_origem(tmp_path):
    db = tmp_path / "db.sqlite"
    csv = tmp_path / "res.csv"
    inicializar_checkpoint_db(db)

    reg1 = {
        "ID_Registro": "2025-1",
        "Fonte_API": "01.OPENALEX",
        "Tokens_Capturados": "KW:ciencia",
        "Score_Confianca": 0.6,
        "Titulo": "Ciência Aberta e Inovação",
        "Autores": "Ana",
        "Veiculo_Repositorio": "Repo",
        "Ano": "2025",
        "URL": "https://exemplo.org/1",
    }
    reg2 = {**reg1, "Titulo": "Ciencia Aberta e Inovacao", "Score_Confianca": 0.8}

    n1, t1 = salvar_checkpoint_query(db, csv, "q1", [reg1], query_origem="EIXO_A")
    n2, t2 = salvar_checkpoint_query(db, csv, "q2", [reg2], query_origem="EIXO_B")
    assert (n1, t1) == (1, 1)
    assert (n2, t2) == (0, 1)

    df = carregar_dataframe_consolidado(db)
    assert df.loc[0, "Query_Origem"] == "EIXO_B"
    assert df.loc[0, "Score_Confianca"] == 0.8


@patch("metasearch.resilience.requests.get")
def test_pipeline_limpar_antes_zera_log_e_reexecuta_do_zero(mock_get, tmp_path):
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "results": [{
                "title": "Artigo OpenAlex",
                "abstract_inverted_index": {"open": [0], "science": [1]},
                "publication_year": 2025,
                "doi": "https://doi.org/10.1000/oa2",
                "primary_location": {"source": {"display_name": "OA"}},
                "authorships": [],
            }]
        },
    )
    settings = _settings(tmp_path)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    txt_pesquisa = settings.output_dir / "out.txt"
    txt_pesquisa.write_text('EIXO | "open science"\n', encoding="utf-8")
    settings.log_path.write_text("INÍCIO SESSÃO\nINÍCIO SESSÃO\n", encoding="utf-8")

    queries = [QueryItem(eixo="MEU_EIXO", query_canonica="open science", termos_chave=["open science"])]
    df1 = executar_pipeline(queries, settings, apis_selecionadas=["openalex"], limpar_antes=True)
    assert len(df1) == 1
    assert df1.loc[0, "Query_Origem"] == "MEU_EIXO"
    assert txt_pesquisa.exists()

    log_txt = settings.log_path.read_text(encoding="utf-8")
    assert log_txt.count("INÍCIO SESSÃO") == 1


@patch("metasearch.resilience.requests.get")
def test_pipeline_reexecuta_ao_trocar_bloco_ou_apis(mock_get, tmp_path):
    def fake_get(url, **kwargs):
        if "crossref.org" in url:
            return MagicMock(
                status_code=200,
                json=lambda: {
                    "message": {
                        "items": [{
                            "title": ["Artigo Crossref Novo"],
                            "abstract": "open science",
                            "container-title": ["CR"],
                            "issued": {"date-parts": [[2025]]},
                            "DOI": "10.1000/cr2",
                            "author": [],
                        }]
                    }
                },
            )
        return MagicMock(
            status_code=200,
            json=lambda: {
                "results": [{
                    "title": "Artigo OpenAlex",
                    "abstract_inverted_index": {"open": [0], "science": [1]},
                    "publication_year": 2025,
                    "doi": "https://doi.org/10.1000/oa2",
                    "primary_location": {"source": {"display_name": "OA"}},
                    "authorships": [],
                }]
            },
        )

    mock_get.side_effect = fake_get
    settings = _settings(tmp_path)
    queries = [QueryItem(eixo="MEU_EIXO", query_canonica="open science", termos_chave=["open science"])]

    df1 = executar_pipeline(queries, settings, apis_selecionadas=["openalex"])
    assert len(df1) == 1

    df2 = executar_pipeline(queries, settings, apis_selecionadas=["openalex", "crossref"])
    assert len(df2) == 2


@patch("metasearch.resilience.requests.get")
def test_pubmed_efetch_xml_extrai_resumo(mock_get, tmp_path):
    resp_search = MagicMock(status_code=200, json=lambda: {"esearchresult": {"idlist": ["999"]}})
    xml_fetch = """<?xml version="1.0" encoding="UTF-8"?>
    <PubmedArticleSet>
      <PubmedArticle>
        <MedlineCitation>
          <PMID>999</PMID>
          <Article>
            <Journal>
              <Title>Brazilian Health Journal</Title>
              <JournalIssue><PubDate><Year>2025</Year></PubDate></JournalIssue>
            </Journal>
            <ArticleTitle>Public Health Study</ArticleTitle>
            <Abstract><AbstractText>Detailed abstract on epidemiology.</AbstractText></Abstract>
            <AuthorList><Author><LastName>Souza</LastName><ForeName>Joao</ForeName></Author></AuthorList>
          </Article>
        </MedlineCitation>
      </PubmedArticle>
    </PubmedArticleSet>"""
    resp_fetch = MagicMock(status_code=200, text=xml_fetch)
    mock_get.side_effect = [resp_search, resp_fetch]

    res = consultar_pubmed("epidemiology", _settings(tmp_path), ResilienceManager(), DomainProfile(), ["epidemiology"])
    assert len(res) == 1
    assert "KW:epidemiology" in res[0]["Tokens_Capturados"]
    assert res[0]["Autores"] == "Joao Souza"


@patch("metasearch.resilience.requests.get")
def test_openaire_trata_dateofacceptance_em_lista_e_scielo_url_sem_j(mock_get, tmp_path):
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "response": {
                "results": {
                    "result": [{
                        "metadata": {
                            "oaf:entity": {
                                "oaf:result": {
                                    "title": {"$": "OpenAIRE List Date"},
                                    "description": {"$": "open science"},
                                    "creator": [{"$": "Maria"}],
                                    "dateofacceptance": [{"$": "2024-03-01"}],
                                }
                            }
                        }
                    }]
                }
            }
        },
    )
    res_oa = consultar_openaire("open science", _settings(tmp_path), ResilienceManager(), DomainProfile(), ["open science"])
    assert res_oa[0]["Ano"] == "2024"

    mock_get.return_value = MagicMock(
        status_code=200,
        headers={"Content-Type": "application/json"},
        json=lambda: {
            "diaServerResponse": [{
                "response": {
                    "docs": [{
                        "ti": ["SciELO Sem Barra J"],
                        "ab": ["Resumo"],
                        "au": ["Autor"],
                        "ta": ["Revista"],
                        "da": "2024-01-01",
                        "id": "art-S0100-000120240002-scl",
                    }]
                }
            }]
        },
    )
    res_sci = consultar_scielo("resumo", _settings(tmp_path), ResilienceManager(), DomainProfile(), ["resumo"])
    assert res_sci[0]["URL"] == "https://www.scielo.br/scielo.php?script=sci_arttext&pid=S0100-000120240002"


def test_exportar_excel_sanitiza_caracteres_de_controle_e_bearer_log(tmp_path):
    assert "SEGREDO" not in sanitizar_detalhe("Authorization: Bearer SEGREDO_TOKEN_XYZ")
    df = pd.DataFrame([{
        "ID_Registro": "2025-1",
        "Fonte_API": "01.OPENALEX",
        "Tokens_Capturados": "KW:teste",
        "Score_Confianca": 0.9,
        "Titulo": "Titulo\x00Com\x0bControle",
        "Autores": "Autor",
        "Veiculo_Repositorio": "Revista",
        "Ano": "2025",
        "URL": "https://exemplo.org",
        "Query_Origem": "EIXO_1",
    }])
    xlsx = tmp_path / "saida.xlsx"
    exportar_resultados(df, tmp_path / "saida.csv", xlsx)
    assert xlsx.exists()
    wb = load_workbook(xlsx)
    ws = wb["Resultados"]
    assert ws["E2"].value == "Titulo Com Controle"


@patch("metasearch.resilience.requests.get")
def test_pipeline_aceita_somente_oai_pmh_sem_rest(mock_get, tmp_path):
    from metasearch.loaders import OaiEndpoint
    xml_id = """<?xml version="1.0" encoding="UTF-8"?>
    <OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><Identify/></OAI-PMH>"""
    xml_rec = """<?xml version="1.0" encoding="UTF-8"?>
    <OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
      <ListRecords>
        <record><metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/">
          <dc:title>Open Science Repository</dc:title>
          <dc:description>open science</dc:description>
          <dc:creator>Autor</dc:creator>
          <dc:date>2025</dc:date>
          <dc:identifier>https://repo.br/1</dc:identifier>
        </oai_dc:dc></metadata></record>
      </ListRecords>
    </OAI-PMH>"""
    mock_get.side_effect = [
        MagicMock(status_code=200, text=xml_id),
        MagicMock(status_code=200, text=xml_rec),
    ]
    s = _settings(tmp_path)
    q = [QueryItem(eixo="EIXO", query_canonica="open science", termos_chave=["open science"])]
    df = executar_pipeline(
        q, s, oai_endpoints=[OaiEndpoint(codigo="UNI_SP", url="https://repo.br/oai")],
        apis_selecionadas=[], bloco="2b", limpar_antes=True
    )
    assert len(df) == 1


@patch("metasearch.resilience.requests.get")
def test_openaire_aceita_creator_e_description_inteiros_sem_quebrar(mock_get, tmp_path):
    mock_get.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "response": {
                "results": {
                    "result": [{
                        "metadata": {
                            "oaf:entity": {
                                "oaf:result": {
                                    "title": {"$": "OpenAIRE Mixed Types"},
                                    "description": [{"$": "open science"}, {"$": 2025}],
                                    "creator": [{"$": "Maria"}, 12345],
                                    "dateofacceptance": {"$": 2025},
                                }
                            }
                        }
                    }]
                }
            }
        },
    )
    res = consultar_openaire("open science", _settings(tmp_path), ResilienceManager(), DomainProfile(), ["open science"])
    assert len(res) == 1
    assert "Maria" in res[0]["Autores"]


@patch("metasearch.resilience.time.sleep")
@patch("metasearch.resilience.requests.get")
def test_requisicao_resiliente_faz_retry_apos_timeout(mock_get, _mock_sleep):
    import requests
    from metasearch.resilience import requisicao_resiliente
    mock_get.side_effect = [requests.exceptions.ReadTimeout("timeout 1"), MagicMock(status_code=200)]
    resp = requisicao_resiliente("https://oasisbr.ibict.br/vufind/api/v1/search")
    assert resp.status_code == 200
    assert mock_get.call_count == 2

def test_auditoria_gera_guia_diagnostico_e03_em_timeout(tmp_path):
    log_file = tmp_path / "audit_diag.log"
    rm = ResilienceManager(log_path=log_file, agrupar_por_query=True)
    rm.iniciar_bloco_query()
    rm.registrar_log("ERRO", "21.OASISBR_IBICT", "q1", "EXCECAO", 0, "ReadTimeout simulado", 5.0)
    rm.finalizar_bloco_query(1, 1, "EIXO_1", "q1", "geral", ["oasisbr"], 0, 0)
    rm.registrar_resumo_final(total_unicos=0, elapsed_total=5.0)

    conteudo = log_file.read_text(encoding="utf-8")
    assert "3) DIAGNOSTICO E COMO AGIR" in conteudo
    assert "[E03 - INSTABILIDADE DE REDE/TIMEOUT]" in conteudo


@patch("metasearch.resilience.requests.get")
def test_pipeline_aplica_not_comum_no_lote_oai_pmh(mock_get, tmp_path):
    from metasearch.loaders import OaiEndpoint
    xml_id = '<?xml version="1.0" encoding="UTF-8"?><OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><Identify/></OAI-PMH>'
    xml_rec = """<?xml version="1.0" encoding="UTF-8"?>
    <OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
      <ListRecords>
        <record><metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/">
          <dc:title>Open Science and Video Game Study</dc:title>
          <dc:description>open science simulation</dc:description>
          <dc:creator>Autor</dc:creator>
          <dc:date>2025</dc:date>
          <dc:identifier>https://repo.br/2</dc:identifier>
        </oai_dc:dc></metadata></record>
      </ListRecords>
    </OAI-PMH>"""
    mock_get.side_effect = [MagicMock(status_code=200, text=xml_id), MagicMock(status_code=200, text=xml_rec)]
    s = _settings(tmp_path)
    q = [QueryItem(eixo="EIXO", query_canonica="open science NOT game", termos_chave=["open science"], termos_not=["game"])]
    df = executar_pipeline(
        q, s, oai_endpoints=[OaiEndpoint(codigo="UNI_SP", url="https://repo.br/oai")],
        apis_selecionadas=[], bloco="2b", limpar_antes=True
    )
    assert len(df) == 0

def test_deduplicacao_hibrida_por_doi_e_subtitulo_e_preserva_10_colunas(tmp_path):
    db = tmp_path / "dedup_hibrido.db"
    csv = tmp_path / "dedup_hibrido.csv"
    inicializar_checkpoint_db(db)

    reg_curto = {
        "ID_Registro": "2025-968AB4F9",
        "Fonte_API": "07.OPENAIRE",
        "Tokens_Capturados": "KW:defense innovation",
        "Score_Confianca": 0.9981,
        "Titulo": "Strategic Innovation in Economic Development and Defense Industries",
        "Autores": "Autor não informado",
        "Veiculo_Repositorio": "OpenAIRE Graph",
        "Ano": "2025",
        "URL": "https://doi.org/https://doi.org/10.4018/979-8-3373-1687-1.ch007",
    }
    reg_subtitulo = {
        "ID_Registro": "2025-968AB4F9",
        "Fonte_API": "01.OPENALEX",
        "Tokens_Capturados": "KW:defense innovation",
        "Score_Confianca": 0.9897,
        "Titulo": "Strategic Innovation in Economic Development and Defense Industries: Harnessing Technology for Industrial Growth",
        "Autores": "Dian Damayanti; Cicih Ratnasih",
        "Veiculo_Repositorio": "Book Series",
        "Ano": "2025",
        "URL": "https://doi.org/10.4018/979-8-3373-1687-1.ch007",
    }
    # Sem DOI, mas mesmo titulo base com e sem subtitulo
    reg_sem_doi_1 = {
        "ID_Registro": "2024-ABC1",
        "Fonte_API": "22.BDTD_IBICT",
        "Tokens_Capturados": "KW:defesa",
        "Score_Confianca": 0.70,
        "Titulo": "Base Industrial de Defesa e Arranjos Institucionais no Brasil",
        "Autores": "Silva, A.",
        "Veiculo_Repositorio": "BDTD",
        "Ano": "2024",
        "URL": "https://hdl.handle.net/10183/1",
    }
    reg_sem_doi_2 = {
        **reg_sem_doi_1,
        "Fonte_API": "21.OASISBR_IBICT",
        "Score_Confianca": 0.65,
        "Titulo": "Base Industrial de Defesa e Arranjos Institucionais no Brasil: Uma Perspectiva Comparada",
        "URL": "https://oasisbr.ibict.br/rec/1",
    }
    # Parte 1 vs Parte 2 sem DOI nao devem ser fundidos
    reg_p1 = {**reg_sem_doi_1, "Titulo": "Politica Industrial de Defesa no Brasil Parte 1", "URL": "https://repo.br/p1"}
    reg_p2 = {**reg_sem_doi_1, "Titulo": "Politica Industrial de Defesa no Brasil Parte 2", "URL": "https://repo.br/p2"}

    salvar_checkpoint_query(db, csv, "q1", [reg_curto, reg_sem_doi_1, reg_p1], query_origem="E1")
    novos, total = salvar_checkpoint_query(db, csv, "q2", [reg_subtitulo, reg_sem_doi_2, reg_p2], query_origem="E2")

    assert novos == 1  # apenas reg_p2 eh novo!
    assert total == 4
    df = carregar_dataframe_consolidado(db)
    assert len(df.columns) == 10
    linha_doi = df[df["Fonte_API"] == "07.OPENAIRE"].iloc[0]
    assert "Harnessing Technology" in linha_doi["Titulo"]
    assert linha_doi["Autores"] == "Dian Damayanti; Cicih Ratnasih"


def test_auditoria_gera_guia_diagnostico_e07_em_falha_parsing(tmp_path):
    log_file = tmp_path / "audit_e07.log"
    rm = ResilienceManager(log_path=log_file, agrupar_por_query=True)
    rm.iniciar_bloco_query()
    rm.registrar_log("ERRO", "07.OPENAIRE", "q1", "EXCECAO", 0, "JSONDecodeError: Expecting value", 0.5)
    rm.finalizar_bloco_query(1, 1, "EIXO_1", "q1", "geral", ["openaire"], 0, 0)
    rm.registrar_resumo_final(total_unicos=0, elapsed_total=0.5)

    conteudo = log_file.read_text(encoding="utf-8")
    assert "[E07 - FALHA DE PARSING XML/JSON]" in conteudo
