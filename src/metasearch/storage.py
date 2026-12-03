from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import re
import sqlite3
import unicodedata
import pandas as pd

_RE_CTRL_EXCEL = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]")
_RE_DOI = re.compile(r"(10\.\d{4,9}/[^\s\"'<>?#]+)", re.IGNORECASE)

ARQUIVOS_SAIDA_GERADOS = (
    "checkpoint_busca.db",
    "checkpoint_busca.db-wal",
    "checkpoint_busca.db-shm",
    "resultados_busca.csv",
    "resultados_busca.xlsx",
    "auditoria_apis.log",
)


def limpar_resultados_pasta(output_dir: Path) -> List[str]:
    """Remove resultados/logs/checkpoints anteriores preservando arquivos .txt de configuração."""
    removidos: List[str] = []
    if not output_dir.exists():
        return removidos
    for nome in ARQUIVOS_SAIDA_GERADOS:
        alvo = output_dir / nome
        if alvo.exists() and alvo.is_file():
            alvo.unlink()
            removidos.append(nome)
    return removidos


def normalizar_titulo(titulo: str, ano: Any = "") -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", (titulo or "").lower())
        if not unicodedata.combining(c)
    )
    t_norm = re.sub(r"\W+", "", sem_acento)
    if not t_norm:
        return ""
    ano_str = str(ano or "").strip()[:4]
    if len(t_norm) < 12 and ano_str.isdigit():
        return f"{t_norm}_{ano_str}"
    return t_norm


def extrair_doi_normalizado(url: str) -> str:
    """Extrai e normaliza o identificador DOI a partir da URL retornada pela API."""
    m = _RE_DOI.search(url or "")
    if not m:
        return ""
    return m.group(1).rstrip(".,;)]}").lower().strip()


def normalizar_titulo_sem_subtitulo(titulo: str) -> str:
    """Extrai a parte principal do título (antes de ':' ou travessão) se tiver extensão segura."""
    base = re.split(r"\s*(?::|—|–|\s-\s)\s*", (titulo or "").strip(), maxsplit=1)[0]
    norm = normalizar_titulo(base)
    if len(norm) >= 28:
        return norm
    return ""


def _limpar_dataframe_excel(df: pd.DataFrame) -> pd.DataFrame:
    df_out = df.copy()
    for col in df_out.select_dtypes(include=["object", "string"]).columns:
        df_out[col] = df_out[col].apply(
            lambda v: _RE_CTRL_EXCEL.sub(" ", v) if isinstance(v, str) else v
        )
    return df_out


def inicializar_checkpoint_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path, timeout=60.0) as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS queries_processadas (
                query TEXT PRIMARY KEY,
                processado_em TEXT,
                qtd_novos_registros INTEGER
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trabalhos_coletados (
                titulo_norm TEXT PRIMARY KEY,
                id_registro TEXT,
                fonte_api TEXT,
                tokens_capturados TEXT,
                score_confianca REAL,
                titulo TEXT,
                autores TEXT,
                veiculo_repositorio TEXT,
                ano TEXT,
                url TEXT,
                query_origem TEXT,
                doi_norm TEXT
            )
        """)
        cursor.execute("PRAGMA table_info(trabalhos_coletados)")
        colunas_existentes = {row[1] for row in cursor.fetchall()}
        if "doi_norm" not in colunas_existentes:
            cursor.execute("ALTER TABLE trabalhos_coletados ADD COLUMN doi_norm TEXT DEFAULT ''")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_trabalhos_doi ON trabalhos_coletados(doi_norm)")
        conn.commit()


def obter_queries_ja_concluidas(db_path: Path) -> set[str]:
    with sqlite3.connect(db_path, timeout=60.0) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT query FROM queries_processadas")
        return {row[0] for row in cursor.fetchall()}


def obter_total_acumulado_sqlite(db_path: Path) -> int:
    with sqlite3.connect(db_path, timeout=60.0) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM trabalhos_coletados")
        row = cursor.fetchone()
        return int(row[0]) if row else 0


def _buscar_duplicata_hibrida(
    cursor: sqlite3.Cursor,
    t_norm: str,
    doi_norm: str,
    titulo: str,
    ano_str: str,
) -> Optional[Tuple[Any, ...]]:
    """
    Deduplicação híbrida em 3 camadas:
      1) DOI normalizado idêntico (mesmo se um título tiver subtítulo e o outro não);
      2) Título exato normalizado (sem acentos/pontuação);
      3) Título principal sem subtítulo ou similaridade alta (>= 0.92) no mesmo ano.
    """
    if doi_norm:
        cursor.execute(
            "SELECT titulo_norm, score_confianca, titulo, autores, url, doi_norm FROM trabalhos_coletados WHERE doi_norm = ?",
            (doi_norm,),
        )
        achado = cursor.fetchone()
        if achado is not None:
            return achado

    cursor.execute(
        "SELECT titulo_norm, score_confianca, titulo, autores, url, doi_norm FROM trabalhos_coletados WHERE titulo_norm = ?",
        (t_norm,),
    )
    achado = cursor.fetchone()
    if achado is not None:
        return achado

    base_nova = normalizar_titulo_sem_subtitulo(titulo)
    nums_novo = re.findall(r"\d+", t_norm)
    if ano_str:
        cursor.execute(
            "SELECT titulo_norm, score_confianca, titulo, autores, url, doi_norm FROM trabalhos_coletados WHERE ano = ? OR ano = ''",
            (ano_str,),
        )
    else:
        cursor.execute(
            "SELECT titulo_norm, score_confianca, titulo, autores, url, doi_norm FROM trabalhos_coletados"
        )

    for cand in cursor.fetchall():
        cand_t_norm, _, cand_titulo, _, _, cand_doi = cand
        cand_base = normalizar_titulo_sem_subtitulo(cand_titulo or "")

        if base_nova and (base_nova == cand_t_norm or (cand_base and base_nova == cand_base)):
            if not (doi_norm and cand_doi and doi_norm != cand_doi):
                return cand
        if cand_base and cand_base == t_norm:
            if not (doi_norm and cand_doi and doi_norm != cand_doi):
                return cand

        if (not doi_norm or not cand_doi) and min(len(t_norm), len(cand_t_norm)) >= 20:
            if nums_novo == re.findall(r"\d+", cand_t_norm):
                dif_len = abs(len(t_norm) - len(cand_t_norm))
                lim_len = max(12, int(max(len(t_norm), len(cand_t_norm)) * 0.15))
                if dif_len <= lim_len and SequenceMatcher(None, t_norm, cand_t_norm).ratio() >= 0.92:
                    return cand
    return None


def salvar_checkpoint_query(
    db_path: Path,
    csv_path: Path,
    query: str,
    registros_query: List[Dict[str, Any]],
    forcar_dump_csv: bool = False,
    query_origem: Optional[str] = None,
) -> Tuple[int, int]:
    novos = 0
    origem_final = query_origem if query_origem is not None else query
    with sqlite3.connect(db_path, timeout=60.0) as conn:
        cursor = conn.cursor()
        for reg in registros_query:
            titulo_raw = reg.get("Titulo", "")
            ano_raw = str(reg.get("Ano", "")).strip()[:4]
            t_norm = normalizar_titulo(titulo_raw, ano_raw)
            if not t_norm:
                continue
            url_raw = reg.get("URL", "")
            doi_norm = extrair_doi_normalizado(url_raw)
            autores_raw = reg.get("Autores", "")
            novo_score = float(reg.get("Score_Confianca", 0.0))

            existente = _buscar_duplicata_hibrida(cursor, t_norm, doi_norm, titulo_raw, ano_raw)
            if existente is None:
                cursor.execute("""
                    INSERT INTO trabalhos_coletados (
                        titulo_norm, id_registro, fonte_api,
                        tokens_capturados, score_confianca, titulo, autores,
                        veiculo_repositorio, ano, url, query_origem, doi_norm
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    t_norm,
                    reg.get("ID_Registro", ""),
                    reg.get("Fonte_API", ""),
                    reg.get("Tokens_Capturados", ""),
                    novo_score,
                    titulo_raw,
                    autores_raw,
                    reg.get("Veiculo_Repositorio", ""),
                    ano_raw,
                    url_raw,
                    origem_final,
                    doi_norm,
                ))
                novos += 1
            else:
                chave_ex, score_ex, tit_ex, aut_ex, url_ex, doi_ex = existente
                titulo_melhor = titulo_raw if len(titulo_raw) >= len(tit_ex or "") else tit_ex
                autores_melhor = (
                    autores_raw
                    if (autores_raw and autores_raw != "Autor não informado")
                    else (aut_ex or autores_raw)
                )
                url_melhor = url_raw or url_ex
                doi_melhor = doi_norm or doi_ex or ""

                if novo_score > float(score_ex or 0.0):
                    cursor.execute("""
                        UPDATE trabalhos_coletados SET
                            id_registro = ?, fonte_api = ?,
                            tokens_capturados = ?, score_confianca = ?, titulo = ?, autores = ?,
                            veiculo_repositorio = ?, ano = ?, url = ?, query_origem = ?, doi_norm = ?
                        WHERE titulo_norm = ?
                    """, (
                        reg.get("ID_Registro", ""),
                        reg.get("Fonte_API", ""),
                        reg.get("Tokens_Capturados", ""),
                        novo_score,
                        titulo_melhor,
                        autores_melhor,
                        reg.get("Veiculo_Repositorio", ""),
                        ano_raw,
                        url_melhor,
                        origem_final,
                        doi_melhor,
                        chave_ex,
                    ))
                else:
                    cursor.execute("""
                        UPDATE trabalhos_coletados SET
                            titulo = ?, autores = ?, url = ?, doi_norm = ?
                        WHERE titulo_norm = ?
                    """, (
                        titulo_melhor,
                        autores_melhor,
                        url_melhor,
                        doi_melhor,
                        chave_ex,
                    ))

        cursor.execute("""
            INSERT OR REPLACE INTO queries_processadas (query, processado_em, qtd_novos_registros)
            VALUES (?, ?, ?)
        """, (query, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), novos))
        conn.commit()

        cursor.execute("SELECT COUNT(*) FROM trabalhos_coletados")
        total_acumulado = int(cursor.fetchone()[0])

    if forcar_dump_csv and total_acumulado > 0:
        df = carregar_dataframe_consolidado(db_path)
        if not df.empty:
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            df.to_csv(csv_path, index=False, encoding="utf-8-sig")

    return novos, total_acumulado


def carregar_dataframe_consolidado(db_path: Path) -> pd.DataFrame:
    with sqlite3.connect(db_path, timeout=60.0) as conn:
        return pd.read_sql_query("""
            SELECT
                id_registro AS "ID_Registro",
                fonte_api AS "Fonte_API",
                tokens_capturados AS "Tokens_Capturados",
                score_confianca AS "Score_Confianca",
                titulo AS "Titulo",
                autores AS "Autores",
                veiculo_repositorio AS "Veiculo_Repositorio",
                ano AS "Ano",
                url AS "URL",
                query_origem AS "Query_Origem"
            FROM trabalhos_coletados
            ORDER BY score_confianca DESC, ano DESC, titulo ASC
        """, conn)


def exportar_resultados(df: pd.DataFrame, csv_path: Path, excel_path: Path) -> None:
    if df.empty:
        return
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    try:
        from openpyxl.utils import get_column_letter

        df_excel = _limpar_dataframe_excel(df)
        with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
            df_excel.to_excel(writer, index=False, sheet_name="Resultados")
            ws = writer.sheets["Resultados"]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col_idx, col_name in enumerate(df_excel.columns, start=1):
                amostra = [len(str(col_name))] + [
                    len(str(val)) for val in df_excel[col_name].head(100)
                ]
                ws.column_dimensions[get_column_letter(col_idx)].width = min(
                    max(max(amostra) + 3, 12), 55
                )
    except Exception as exc:
        print(f"[AVISO] Não foi possível gerar o arquivo Excel ({excel_path}): {exc}")
