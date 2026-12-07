from unittest.mock import MagicMock, patch

from metasearch.config import Settings
from metasearch.loaders import QueryItem
from metasearch.pipeline import executar_pipeline
from metasearch.query_adapter import (
    adaptar_query_para_indexer,
    filtrar_apis_por_idioma,
)
from metasearch.query_builder import (
    formatar_termo_booleano,
    gerar_combinacoes_booleanas,
    montar_expressao_booleana,
)
from metasearch.resilience import verificar_conexao_internet
from metasearch.scoring import classificar_registro
from metasearch.translator import traduzir_pt_para_en


def test_montar_expressao_e_combinacoes_booleanas():
    t1 = formatar_termo_booleano("base industrial de defesa", True)
    t2 = formatar_termo_booleano("indústria de defesa", True)
    t3 = formatar_termo_booleano("inovação", False)
    n1 = formatar_termo_booleano("video game", True)
    n2 = formatar_termo_booleano("jogos", False)

    expr = montar_expressao_booleana([[t1, t2], [t3]], [n1, n2])
    assert expr == '("base industrial de defesa" OR "indústria de defesa") AND inovação NOT ("video game" OR jogos)'

    combos = gerar_combinacoes_booleanas(['"defesa"', "inovacao", "offset", "ufsm"], modo="duplas", idx_ancora=0)
    assert combos == [['"defesa"', "inovacao"], ['"defesa"', "offset"], ['"defesa"', "ufsm"]]


def test_scoring_ignora_acentos_na_comparacao():
    score, _, cols = classificar_registro(
        titulo="Indústria de Defesa e Inovação Tecnológica",
        resumo="Transferência de conhecimento científico.",
        termos_query=["industria de defesa", "inovacao"],
    )
    assert score > 0
    assert "KW:industria de defesa" in cols["Tokens_Capturados"]
    assert "KW:inovacao" in cols["Tokens_Capturados"]


@patch("metasearch.translator.requests.get")
def test_tradutor_multi_provedor_com_fallback(mock_get):
    falha = MagicMock(status_code=500, json=lambda: {})
    sucesso_wiki = MagicMock(
        status_code=200,
        json=lambda: {"query": {"pages": {"1": {"title": "Indústria de defesa", "langlinks": [{"*": "Defense industry"}]}}}},
    )
    mock_get.side_effect = [falha, sucesso_wiki]

    trad, prov = traduzir_pt_para_en("indústria de defesa")
    assert trad == "Defense industry"
    assert prov == "WikipediaConceito"
    assert "mymemory" in mock_get.call_args_list[0].args[0]

    mock_get.side_effect = RuntimeError("Sem rede")
    trad_off, prov_off = traduzir_pt_para_en("inovação")
    assert trad_off == "inovação"
    assert prov_off == "manual"


def test_adaptador_por_indexador_e_idioma():
    q_grande = '("a" OR "b") AND "c" AND "d" AND "e" AND "f" NOT "spam"'
    q_doaj, st_doaj, _ = adaptar_query_para_indexer(q_grande, "doaj")
    assert st_doaj in ("ADAPTADA", "ALERTA")
    assert "spam" not in q_doaj

    q_arxiv, st_arxiv, _ = adaptar_query_para_indexer(q_grande, "arxiv")
    assert st_arxiv == "ALERTA"
    assert "AND" not in q_arxiv
    assert "spam" not in q_arxiv

    q_zen, st_zen, _ = adaptar_query_para_indexer('"open science" AND site:br', "zenodo")
    assert st_zen == "ADAPTADA"
    assert ":" not in q_zen

    q_oa, st_oa, _ = adaptar_query_para_indexer('("open science" OR "ciência aberta") AND "AI" NOT "games"', "openalex")
    assert st_oa == "OK"
    assert "NOT" in q_oa

    apis = ["openalex", "crossref", "pubmed", "bdtd", "scielo"]
    assert "pubmed" not in filtrar_apis_por_idioma(apis, "pt")
    assert "bdtd" not in filtrar_apis_por_idioma(apis, "en")
    assert "openalex" in filtrar_apis_por_idioma(apis, "pt")
    assert "pubmed" in filtrar_apis_por_idioma(apis, "en")


@patch("metasearch.resilience.requests.get")
def test_verificar_conexao_internet_online_e_offline(mock_get):
    mock_get.return_value = MagicMock(status_code=200)
    ok, _ = verificar_conexao_internet()
    assert ok is True

    mock_get.side_effect = RuntimeError("Network unreachable")
    ok_off, _ = verificar_conexao_internet()
    assert ok_off is False


@patch("metasearch.resilience.requests.get")
def test_pipeline_injeta_query_personalizada_e_apis_alvo(mock_get, tmp_path):
    urls_chamadas = []
    queries_enviadas = []

    def fake_get(url, **kwargs):
        urls_chamadas.append(url)
        queries_enviadas.append((kwargs.get("params") or {}).get("search") or (kwargs.get("params") or {}).get("query.bibliographic"))
        return MagicMock(
            status_code=200,
            json=lambda: {
                "results": [{
                    "title": "Defense Industry Innovation Study",
                    "abstract_inverted_index": {"defense": [0], "innovation": [1]},
                    "publication_year": 2025,
                    "doi": "https://doi.org/10.1000/def1",
                    "primary_location": {"source": {"display_name": "Journal"}},
                    "authorships": [],
                }]
            },
        )

    mock_get.side_effect = fake_get
    s = Settings(output_dir=tmp_path / "out", max_workers=2)
    s.delays = {k: 0.0 for k in s.delays}
    q = QueryItem(
        eixo="DEFESA_EN",
        query_canonica='("defense industry") AND "innovation" NOT "games"',
        termos_chave=["defense industry", "innovation"],
        termos_not=["games"],
        queries_por_api={"openalex": "QUERY_ESPECIFICA_OPENALEX"},
        apis_alvo=["openalex"],
    )
    df = executar_pipeline([q], s, apis_selecionadas=["openalex", "crossref"], limpar_antes=True)
    assert len(df) == 1
    assert all("openalex" in u for u in urls_chamadas)
    assert "QUERY_ESPECIFICA_OPENALEX" in queries_enviadas


@patch("metasearch.translator.requests.post")
def test_verificar_ortografia_termos_languagetool(mock_post):
    from metasearch.translator import verificar_ortografia_termos
    # Simula bloco "triplice helice\ninovacao" (offset 0..8 = triplice, offset 16..24 = inovacao)
    mock_post.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "matches": [
                {"offset": 0, "length": 8, "replacements": [{"value": "tríplice"}]},
                {"offset": 9, "length": 6, "replacements": [{"value": "hélice"}]},
                {"offset": 16, "length": 8, "replacements": [{"value": "inovação"}]},
            ]
        },
    )
    res = verificar_ortografia_termos(["triplice helice", "inovacao"])
    assert res[0] == "tríplice hélice"
    assert res[1] == "inovação"


@patch("metasearch.translator.requests.post")
def test_languagetool_preserva_sigla_etec_e_esgotamento(mock_post):
    from metasearch.translator import verificar_ortografia_termos
    # Simula LanguageTool sugerindo 'tecnológica' no offset 10..21 e tentando corromper 'ETEC' (23..27) para 'etc.'
    mock_post.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "matches": [
                {"offset": 10, "length": 11, "replacements": [{"value": "tecnológica"}]},
                {"offset": 23, "length": 4, "replacements": [{"value": "etc."}]},
            ]
        },
    )
    res = verificar_ortografia_termos(["encomenda tecnologica (ETEC)"])
    assert res[0] == "encomenda tecnológica (ETEC)"

    esgot = gerar_combinacoes_booleanas(["A", "B", "C", "D"], modo="esgotamento")
    assert ["A", "B", "C", "D"] in esgot
    assert ["A", "B"] in esgot
    assert ["A", "B", "C"] in esgot


def test_esgotamento_9_termos_com_ancora_gera_256_sem_teto_20():
    termos = [f"T{i}" for i in range(1, 10)]
    combos = gerar_combinacoes_booleanas(termos, modo="esgotamento", idx_ancora=0, max_queries=None)
    assert len(combos) == 256
    assert ["T1"] in combos
    assert termos in combos

@patch("metasearch.translator.requests.get")
def test_traducao_cientifica_comparativa_wikipedia_e_preserva_sigla(mock_get):
    from metasearch.translator import sugerir_traducoes_cientificas

    resp_wiki = MagicMock(
        status_code=200,
        json=lambda: {
            "query": {
                "pages": {
                    "10": {
                        "title": "Base industrial de defesa",
                        "langlinks": [{"*": "Defense industrial base"}],
                    }
                }
            }
        },
    )
    resp_mymem = MagicMock(status_code=200, json=lambda: {"responseData": {"translatedText": "industrial defense base"}})
    mock_get.side_effect = [resp_wiki, resp_mymem]

    opcoes = sugerir_traducoes_cientificas("base industrial de defesa (BID)")
    assert opcoes == [
        ("Defense industrial base (BID)", "WikipediaConceito"),
        ("industrial defense base (BID)", "MyMemory"),
    ]


def test_query_builder_renderiza_variacoes_pt_unidas_com_or():
    from metasearch.query_builder import _LinhaManual, _TemaRascunho, _render_linha_manual

    rasc = _TemaRascunho(
        termos_brutos=["encomenda tecnológica", "inovação"],
        aspas_map={0: True, 1: False},
        variacoes_pt={0: ["encomenda tecnológica"], 1: ["inovação", "inovacao"]},
    )
    linha = _LinhaManual(indices_pos=[0, 1], operador="AND")
    expr = _render_linha_manual(linha, 2, rasc, not_list=["jogos"])
    assert expr == '"encomenda tecnológica" AND (inovação OR inovacao) NOT jogos'


@patch("metasearch.translator.requests.post")
def test_languagetool_ignora_maiuscula_inicial_e_corrige_acentuacao_e_digitacao(mock_post):
    from metasearch.translator import verificar_ortografia_termos

    mock_post.return_value = MagicMock(
        status_code=200,
        json=lambda: {
            "matches": [
                # Regra de início de frase tentando capitalizar sem acentuar -> ignorada!
                {"offset": 0, "length": 12, "rule": {"id": "UPPERCASE_SENTENCE_START"}, "replacements": [{"value": "Inteligencia"}]},
                # Correção real de acentuação vinda capitalizada -> preserva minúscula original!
                {"offset": 0, "length": 12, "rule": {"id": "HUNSPELL_RULE"}, "replacements": [{"value": "Inteligência"}]},
                # Troca de letra de digitação (m/n) -> aceita!
                {"offset": 13, "length": 10, "rule": {"id": "MORFOLOGIK_RULE_PT_BR"}, "replacements": [{"value": "tecnologia"}]},
            ]
        },
    )
    res = verificar_ortografia_termos(["inteligencia", "tecmologia"])
    assert res[0] == "inteligência"
    assert res[1] == "tecnologia"


def test_query_adapter_nao_cita_not_quando_nao_ha_exclusoes():
    _, st, nota = adaptar_query_para_indexer('"open science" AND "artificial intelligence"', "crossref")
    assert st == "ADAPTADA"
    assert "NOT" not in nota
    assert "texto livre" in nota


def test_consultas_do_construtor_chegam_a_todas_as_bases_selecionadas():
    from metasearch.query_builder import _TemaRascunho, _gerar_queries_do_rascunho

    rascunho = _TemaRascunho(nome_eixo="TEMA_01", termos_brutos=["evasão", "ensino técnico"])
    geradas = _gerar_queries_do_rascunho(rascunho)
    assert geradas and all(idioma == "multi" for _, _, idioma in geradas)
    apis = ["openalex", "bdtd", "pubmed", "doaj", "eric", "arxiv"]
    assert filtrar_apis_por_idioma(apis, geradas[0][2]) == apis
