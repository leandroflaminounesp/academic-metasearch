from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, List, Optional, Tuple
import sys
import time
import pandas as pd

from metasearch.config import Settings
from metasearch.connectors import CONECTORES_DISPONIVEIS
from metasearch.connectors.oai_pmh import coletar_lote_oai_pmh_paralelo
from metasearch.loaders import DomainProfile, OaiEndpoint, QueryItem
from metasearch.resilience import ResilienceManager
from metasearch.storage import (
    carregar_dataframe_consolidado,
    exportar_resultados,
    inicializar_checkpoint_db,
    obter_queries_ja_concluidas,
    obter_total_acumulado_sqlite,
    salvar_checkpoint_query,
)


class BarraProgressoVisual:
    def __init__(self, total_queries: int, total_apis: int, resilience: ResilienceManager):
        self.total_queries = max(total_queries, 1)
        self.total_apis = max(total_apis, 1)
        self.total_passos = self.total_queries * self.total_apis
        self.t_inicio = time.time()
        self.acumulado_sqlite = 0
        self.resilience = resilience

    def atualizar(self, idx_query: int, idx_api: int, nome_api: str, eixo: str, acumulado: Optional[int] = None) -> None:
        with self.resilience.console_lock():
            if acumulado is not None:
                self.acumulado_sqlite = acumulado
            passo_atual = ((idx_query - 1) * self.total_apis) + idx_api
            pct = min(100.0, (passo_atual / self.total_passos) * 100.0)
            preenchido = int(24 * pct / 100.0)
            barra = "=" * preenchido + "-" * (24 - preenchido)
            cb_ativas = self.total_apis - len(self.resilience.apis_desativadas)
            linha = (
                f"\r[{barra}] {pct:5.1f}% | Q: {idx_query}/{self.total_queries} | "
                f"API: {nome_api[:18]:<18} | SQLite: {self.acumulado_sqlite} | APIs ON: {cb_ativas}   "
            )
            sys.stdout.write(linha)
            sys.stdout.flush()

    def finalizar_query(self, idx_query: int, eixo: str, novos: int, acumulado: int) -> None:
        with self.resilience.console_lock():
            self.acumulado_sqlite = acumulado
            pct_q = (idx_query / self.total_queries) * 100.0
            sys.stdout.write(
                f"\r[OK] QUERY [{idx_query}/{self.total_queries}] ({pct_q:.1f}%) | "
                f"EIXO: {eixo[:28]:<28} | +{novos:<3} novos | Total SQLite: {acumulado}\n"
            )
            sys.stdout.flush()


def _executar_api_thread(
    cod_api: str,
    func_api: Callable,
    item_q: QueryItem,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
) -> Tuple[str, List[Dict[str, Any]]]:
    if not resilience.deve_executar_api(cod_api):
        return cod_api, []
    if not resilience.tentar_registrar_query(cod_api, item_q.query_canonica):
        return cod_api, []

    with resilience.api_lock(cod_api):
        if not resilience.deve_executar_api(cod_api):
            return cod_api, []
        try:
            novos = func_api(
                item_q.query_canonica,
                settings,
                resilience,
                profile,
                item_q.termos_chave,
            )
            return cod_api, (novos or [])
        except Exception as exc:
            resilience.registrar_log("ERRO", cod_api, item_q.query_canonica, "THREAD_EXC", 0, str(exc), 0.0)
            return cod_api, []


def executar_pipeline(
    queries: List[QueryItem],
    settings: Settings,
    profile: Optional[DomainProfile] = None,
    oai_endpoints: Optional[List[OaiEndpoint]] = None,
    apis_selecionadas: Optional[List[str]] = None,
) -> pd.DataFrame:
    prof = profile or DomainProfile()
    resilience = ResilienceManager(log_path=settings.log_path)
    inicializar_checkpoint_db(settings.db_path)

    nomes_apis = apis_selecionadas or list(CONECTORES_DISPONIVEIS.keys())
    pipeline_apis = [(nome, CONECTORES_DISPONIVEIS[nome]) for nome in nomes_apis if nome in CONECTORES_DISPONIVEIS]
    if not pipeline_apis:
        raise ValueError("Nenhum conector válido selecionado.")

    concluidas = obter_queries_ja_concluidas(settings.db_path)
    acumulado = obter_total_acumulado_sqlite(settings.db_path)

    resilience.audit_logger.info("=" * 72)
    resilience.audit_logger.info(
        f"INÍCIO SESSÃO | Perfil: {prof.nome} | Queries: {len(queries)} | Concluídas: {len(concluidas)}"
    )
    resilience.audit_logger.info("=" * 72)

    if len(concluidas) == 0 and oai_endpoints:
        termos_globais = sorted({t for q in queries for t in q.termos_chave})
        lote_oai = coletar_lote_oai_pmh_paralelo(oai_endpoints, settings, resilience, prof, termos_globais)
        if lote_oai:
            _, acumulado = salvar_checkpoint_query(
                settings.db_path, settings.csv_path, "OAI_PMH_BATCH", lote_oai, forcar_dump_csv=True
            )

    progresso = BarraProgressoVisual(len(queries), len(pipeline_apis), resilience)
    with ThreadPoolExecutor(max_workers=settings.max_workers) as executor:
        for idx_q, item_q in enumerate(queries, start=1):
            if item_q.query_canonica in concluidas:
                progresso.atualizar(idx_q, len(pipeline_apis), "CHECKPOINT_SKIP", item_q.eixo, acumulado)
                continue

            registros_query: List[Dict[str, Any]] = []
            futures = {
                executor.submit(_executar_api_thread, nome, func, item_q, settings, resilience, prof): nome
                for nome, func in pipeline_apis
            }

            concluidas_api = 0
            for fut in as_completed(futures):
                concluidas_api += 1
                nome_done = futures[fut]
                _, res = fut.result()
                if res:
                    registros_query.extend(res)
                progresso.atualizar(idx_q, concluidas_api, nome_done, item_q.eixo, acumulado)

            dump_csv = (idx_q % settings.csv_flush_interval == 0) or (idx_q == len(queries))
            novos, acumulado = salvar_checkpoint_query(
                settings.db_path, settings.csv_path, item_q.query_canonica, registros_query, forcar_dump_csv=dump_csv
            )
            progresso.finalizar_query(idx_q, item_q.eixo, novos, acumulado)

    df_final = carregar_dataframe_consolidado(settings.db_path)
    exportar_resultados(df_final, settings.csv_path, settings.excel_path)
    return df_final
