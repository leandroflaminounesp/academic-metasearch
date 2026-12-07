"""Deduplicação híbrida: fusões corretas, recusas corretas, coerência e gestão de conexões (offline)."""

from difflib import SequenceMatcher
from unittest.mock import patch
import random
import re
import sqlite3

import pytest

from metasearch.storage import (
    LIMIAR_SIMILARIDADE,
    MIN_CHARS_SIMILARIDADE,
    _IndiceDeduplicacao,
    carregar_dataframe_consolidado,
    inicializar_checkpoint_db,
    normalizar_titulo,
    obter_queries_ja_concluidas,
    obter_total_acumulado_sqlite,
    salvar_checkpoint_query,
)


def _reg(titulo, autores="Silva, A.", ano="2023", url="", score=0.5, fonte="01.OPENALEX", **extra):
    return {
        "ID_Registro": f"{ano}-{abs(hash(titulo)) % 10**8:08d}",
        "Fonte_API": fonte,
        "Tokens_Capturados": "KW:teste",
        "Score_Confianca": score,
        "Titulo": titulo,
        "Autores": autores,
        "Veiculo_Repositorio": extra.get("veiculo", "Repositorio"),
        "Ano": ano,
        "URL": url,
    }


@pytest.fixture
def db(tmp_path):
    caminho = tmp_path / "dedup.db"
    inicializar_checkpoint_db(caminho)
    return caminho


def test_nao_funde_mesmo_titulo_principal_com_subtitulos_diferentes(db, tmp_path):
    revisao = _reg(
        "Artificial intelligence in higher education: a systematic review",
        autores="Silva, A.", url="https://bdtd.ibict.br/vufind/Record/A", score=0.8, fonte="22.BDTD_IBICT",
    )
    desafios = _reg(
        "Artificial intelligence in higher education: challenges for Brazilian public universities",
        autores="Souza, B.", url="https://oasisbr.ibict.br/vufind/Record/B", score=0.6, fonte="21.OASISBR_IBICT",
    )
    novos, total = salvar_checkpoint_query(db, tmp_path / "r.csv", "q", [revisao, desafios])

    assert (novos, total) == (2, 2)
    df = carregar_dataframe_consolidado(db).set_index("Fonte_API")
    # Cada linha continua coerente: título, autoria e URL do MESMO trabalho
    assert df.loc["22.BDTD_IBICT", "Titulo"].endswith("a systematic review")
    assert df.loc["22.BDTD_IBICT", "Autores"] == "Silva, A."
    assert df.loc["22.BDTD_IBICT", "URL"].endswith("/Record/A")
    assert df.loc["21.OASISBR_IBICT", "Autores"] == "Souza, B."
    assert df.loc["21.OASISBR_IBICT", "URL"].endswith("/Record/B")


def test_titulo_sem_subtitulo_nao_funde_quando_autoria_conflita(db, tmp_path):
    livro = _reg("Artificial intelligence in higher education", autores="Pereira, C.")
    artigo = _reg("Artificial intelligence in higher education: a review", autores="Costa, D.")
    _, total = salvar_checkpoint_query(db, tmp_path / "r.csv", "q", [livro, artigo])
    assert total == 2


def test_titulo_sem_subtitulo_funde_quando_um_lado_nao_tem_autoria(db, tmp_path):
    curto = _reg("Artificial intelligence in higher education", autores="Autor não informado", score=0.4)
    completo = _reg("Artificial intelligence in higher education: a review", autores="Costa, D.", score=0.3)
    _, total = salvar_checkpoint_query(db, tmp_path / "r.csv", "q", [curto, completo])

    assert total == 1
    linha = carregar_dataframe_consolidado(db).iloc[0]
    assert linha["Titulo"].endswith(": a review")  # subtítulo enriquece o título
    assert linha["Autores"] == "Costa, D."  # autoria preenchida a partir do registro absorvido


def test_fusao_mantem_registro_vencedor_coerente_e_so_preenche_lacunas(db, tmp_path):
    doi = "https://doi.org/10.1000/coerencia"
    vencedor = _reg("Open science practices in Brazil", autores="Silva, A.", ano="", url=doi, score=0.9, fonte="01.OPENALEX")
    perdedor = _reg(
        "Open science practices in Brazil", autores="Lima, E.", ano="2021", url=doi, score=0.2, fonte="02.CROSSREF",
    )
    salvar_checkpoint_query(db, tmp_path / "r.csv", "q1", [vencedor], query_origem="EIXO_A")
    salvar_checkpoint_query(db, tmp_path / "r.csv", "q2", [perdedor], query_origem="EIXO_B")

    linha = carregar_dataframe_consolidado(db).iloc[0]
    assert linha["Fonte_API"] == "01.OPENALEX"
    assert linha["Autores"] == "Silva, A."  # não mistura a autoria do perdedor
    assert linha["Query_Origem"] == "EIXO_A"
    assert linha["Ano"] == "2021"  # lacuna preenchida


def test_memoria_de_variantes_absorvidas_entre_lotes(db, tmp_path):
    # Uma grafia com erro vence pelo score e absorve a grafia correta no 1º lote...
    com_erro = _reg("Ngtwork data learning network impact learning", score=0.96)
    correta = _reg("Network data learning network impact learning", score=0.63)
    salvar_checkpoint_query(db, tmp_path / "r.csv", "q1", [com_erro])
    salvar_checkpoint_query(db, tmp_path / "r.csv", "q2", [correta])
    # ...e no lote seguinte a versão com subtítulo da grafia correta ainda é reconhecida.
    com_subtitulo = _reg("Network data learning network impact learning: governance evidence", score=0.39)
    novos, total = salvar_checkpoint_query(db, tmp_path / "r.csv", "q3", [com_subtitulo])

    assert (novos, total) == (0, 1)


def test_similaridade_alta_funde_mesmo_ano_mas_nao_anos_diferentes(db, tmp_path):
    original = _reg("Governance of digital public infrastructure in Latin America", ano="2022")
    digitado = _reg("Governance of digital public infrastucture in Latin America", ano="2022")
    outro_ano = _reg("Governance of digital public infrastucture in Latin Amerika", ano="2019")
    novos, total = salvar_checkpoint_query(db, tmp_path / "r.csv", "q", [original, digitado, outro_ano])
    assert (novos, total) == (2, 2)


def _fuzzy_referencia(t_norm, chaves):
    """Regra fuzzy original (antes da otimização), aplicada por força bruta em ordem de inserção."""
    for chave in chaves:
        tam_a, tam_b = len(t_norm), len(chave)
        if min(tam_a, tam_b) < MIN_CHARS_SIMILARIDADE:
            continue
        if re.findall(r"\d+", t_norm) != re.findall(r"\d+", chave):
            continue
        if abs(tam_a - tam_b) > max(12, int(max(tam_a, tam_b) * 0.15)):
            continue
        if SequenceMatcher(None, t_norm, chave).ratio() >= LIMIAR_SIMILARIDADE:
            return chave
    return None


def test_prefiltro_vetorizado_equivale_a_regra_fuzzy_original():
    rnd = random.Random(42)
    palavras = ["analysis", "policy", "education", "health", "model", "data", "network", "brazil", "ciência", "2020"]

    def titulo():
        return " ".join(rnd.choice(palavras) for _ in range(rnd.randint(4, 9)))

    def com_erro(t):
        i = rnd.randrange(len(t))
        return t[:i] + rnd.choice("abcxyz") + t[i + 1:]

    indice = _IndiceDeduplicacao()
    chaves = []
    for _ in range(300):
        chave = normalizar_titulo(titulo(), "2024")
        if chave and chave not in indice.registros:
            indice.adicionar({"titulo_norm": chave, "titulo": chave, "ano": "2024", "autores": "", "doi_norm": ""})
            chaves.append(chave)

    sondas = [normalizar_titulo(com_erro(rnd.choice(chaves)), "2024") for _ in range(400)]
    sondas += [normalizar_titulo(titulo(), "2024") for _ in range(200)]
    comparadas = 0
    for sonda in sondas:
        if not sonda or sonda in indice.por_titulo:
            continue
        comparadas += 1
        assert indice.buscar(sonda, "", sonda, "2024", "") == _fuzzy_referencia(sonda, chaves)
    assert comparadas > 300


def test_conexoes_sqlite_sempre_fechadas(tmp_path):
    abertas = []
    conectar_original = sqlite3.connect

    def conectar_rastreado(*args, **kwargs):
        conn = conectar_original(*args, **kwargs)
        abertas.append(conn)
        return conn

    caminho = tmp_path / "conexoes.db"
    with patch("metasearch.storage.sqlite3.connect", side_effect=conectar_rastreado):
        inicializar_checkpoint_db(caminho)
        salvar_checkpoint_query(caminho, tmp_path / "r.csv", "q", [_reg("Um titulo longo o bastante para teste")], forcar_dump_csv=True)
        obter_queries_ja_concluidas(caminho)
        obter_total_acumulado_sqlite(caminho)
        carregar_dataframe_consolidado(caminho)

    assert len(abertas) >= 5
    for conn in abertas:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")
