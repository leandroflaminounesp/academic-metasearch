from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple
import re
import sqlite3
import pandas as pd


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
                perfil_dominio TEXT,
                clusters_detectados TEXT,
                autores_perfil TEXT,
                projetos_perfil TEXT,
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
) -> Tuple[int, int]:
    novos = 0
    with sqlite3.connect(db_path, timeout=60.0) as conn:
        cursor = conn.cursor()
        for reg in registros_query:
            t_norm = re.sub(r"\W+", "", reg.get("Titulo", "").lower())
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
                        titulo_norm, id_registro, fonte_api, perfil_dominio,
                        clusters_detectados, autores_perfil, projetos_perfil,
                        tokens_capturados, score_confianca, titulo, autores,
                        veiculo_repositorio, ano, url, query_origem
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    t_norm,
                    reg.get("ID_Registro", ""),
                    reg.get("Fonte_API", ""),
                    reg.get("Perfil_Dominio", ""),
                    reg.get("Clusters_Detectados", ""),
                    reg.get("Autores_Perfil", ""),
                    reg.get("Projetos_Perfil", ""),
                    reg.get("Tokens_Capturados", ""),
                    novo_score,
                    reg.get("Titulo", ""),
                    reg.get("Autores", ""),
                    reg.get("Veiculo_Repositorio", ""),
                    str(reg.get("Ano", "")),
                    reg.get("URL", ""),
                    query,
                ))
                novos += 1
            elif novo_score > float(existente[0] or 0.0):
                cursor.execute("""
                    UPDATE trabalhos_coletados SET
                        id_registro = ?, fonte_api = ?, perfil_dominio = ?,
                        clusters_detectados = ?, autores_perfil = ?, projetos_perfil = ?,
                        tokens_capturados = ?, score_confianca = ?, titulo = ?, autores = ?,
                        veiculo_repositorio = ?, ano = ?, url = ?, query_origem = ?
                    WHERE titulo_norm = ?
                """, (
                    reg.get("ID_Registro", ""),
                    reg.get("Fonte_API", ""),
                    reg.get("Perfil_Dominio", ""),
                    reg.get("Clusters_Detectados", ""),
                    reg.get("Autores_Perfil", ""),
                    reg.get("Projetos_Perfil", ""),
                    reg.get("Tokens_Capturados", ""),
                    novo_score,
                    reg.get("Titulo", ""),
                    reg.get("Autores", ""),
                    reg.get("Veiculo_Repositorio", ""),
                    str(reg.get("Ano", "")),
                    reg.get("URL", ""),
                    query,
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
                perfil_dominio AS "Perfil_Dominio",
                clusters_detectados AS "Clusters_Detectados",
                autores_perfil AS "Autores_Perfil",
                projetos_perfil AS "Projetos_Perfil",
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
        df.to_excel(excel_path, index=False)
    except Exception as exc:
        print(f"[AVISO] Não foi possível gerar o arquivo Excel ({excel_path}): {exc}")
