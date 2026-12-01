from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import re
import sqlite3
import unicodedata
import pandas as pd

_RE_CTRL_EXCEL = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]")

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
                query_origem TEXT
            )
        """)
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
            t_norm = normalizar_titulo(reg.get("Titulo", ""), reg.get("Ano", ""))
            if not t_norm:
                continue
            novo_score = float(reg.get("Score_Confianca", 0.0))
            cursor.execute(
                "SELECT score_confianca FROM trabalhos_coletados WHERE titulo_norm = ?",
                (t_norm,),
            )
            existente = cursor.fetchone()
            if existente is None:
                cursor.execute("""
                    INSERT INTO trabalhos_coletados (
                        titulo_norm, id_registro, fonte_api,
                        tokens_capturados, score_confianca, titulo, autores,
                        veiculo_repositorio, ano, url, query_origem
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    t_norm,
                    reg.get("ID_Registro", ""),
                    reg.get("Fonte_API", ""),
                    reg.get("Tokens_Capturados", ""),
                    novo_score,
                    reg.get("Titulo", ""),
                    reg.get("Autores", ""),
                    reg.get("Veiculo_Repositorio", ""),
                    str(reg.get("Ano", "")),
                    reg.get("URL", ""),
                    origem_final,
                ))
                novos += 1
            elif novo_score > float(existente[0] or 0.0):
                cursor.execute("""
                    UPDATE trabalhos_coletados SET
                        id_registro = ?, fonte_api = ?,
                        tokens_capturados = ?, score_confianca = ?, titulo = ?, autores = ?,
                        veiculo_repositorio = ?, ano = ?, url = ?, query_origem = ?
                    WHERE titulo_norm = ?
                """, (
                    reg.get("ID_Registro", ""),
                    reg.get("Fonte_API", ""),
                    reg.get("Tokens_Capturados", ""),
                    novo_score,
                    reg.get("Titulo", ""),
                    reg.get("Autores", ""),
                    reg.get("Veiculo_Repositorio", ""),
                    str(reg.get("Ano", "")),
                    reg.get("URL", ""),
                    origem_final,
                    t_norm,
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
