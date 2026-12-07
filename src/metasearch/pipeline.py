from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from typing import Any, Callable, Dict, List, Optional, Tuple
import shutil
import sys
import time
import pandas as pd

from metasearch.config import Settings
from metasearch.connectors import CONECTORES_DISPONIVEIS, resolver_conectores
from metasearch.connectors.oai_pmh import coletar_lote_oai_pmh_paralelo
from metasearch.loaders import DomainProfile, OaiEndpoint, QueryItem
from metasearch.resilience import ResilienceManager, descrever_excecao
from metasearch.storage import (
    carregar_dataframe_consolidado,
    exportar_resultados,
    inicializar_checkpoint_db,
    limpar_resultados_pasta,
    obter_queries_ja_concluidas,
    obter_total_acumulado_sqlite,
    salvar_checkpoint_query,
)


def _ativar_cores_ansi_windows() -> None:
    """Habilita cores ANSI no Prompt de Comando (DOS/CMD) do Windows 10/11."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_ulong()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


def _fmt_tempo(segundos: float) -> str:
    seg = max(0, int(segundos))
    m, s = divmod(seg, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}h{m:02d}m"
    if m > 0:
        return f"{m:02d}m{s:02d}s"
    return f"{s:02d}s"


class BarraProgressoVisual:
    AMARELO = "\033[93m"
    VERDE = "\033[92m"
    CIANO = "\033[96m"
    NEGRITO = "\033[1m"
    CINZA = "\033[90m"
    RESET = "\033[0m"
    LIMPAR_LINHA = "\033[2K"

    def __init__(self, total_queries: int, total_apis: int, resilience: ResilienceManager):
        _ativar_cores_ansi_windows()
        self.total_queries = max(total_queries, 1)
        self.total_apis = max(total_apis, 1)
        self.total_passos = self.total_queries * self.total_apis
        self.t_inicio = time.time()
        self.t_inicio_query = self.t_inicio
        self.acumulado_sqlite = 0
        self.resilience = resilience
        self._linhas_visiveis = 0
        self._eh_tty = bool(getattr(sys.stdout, "isatty", lambda: False)())

    def iniciar_query(self, idx_query: int, eixo: str, query: str, nomes_apis: List[str]) -> None:
        with self.resilience.console_lock():
            self.t_inicio_query = time.time()
            self._linhas_visiveis = 0
            q_exib = query if len(query) <= 105 else (query[:102] + "...")
            bases_str = ", ".join(nomes_apis)
            if len(bases_str) > 95:
                bases_str = bases_str[:92] + "..."
            bloco_cab = (
                f"\n{self.CINZA}{'─' * 78}{self.RESET}\n"
                f"  {self.NEGRITO}[Query {idx_query}/{self.total_queries}]{self.RESET} "
                f"Eixo: {self.CIANO}{eixo}{self.RESET}\n"
                f"  {self.NEGRITO}Descritores:{self.RESET} {q_exib}\n"
                f"  {self.NEGRITO}Bases ({len(nomes_apis)}):{self.RESET} {bases_str}\n"
            )
            sys.stdout.write(bloco_cab)
            sys.stdout.flush()

    def atualizar(
        self,
        idx_query: int,
        idx_api: int,
        nome_api: str,
        eixo: str,
        acumulado: Optional[int] = None,
        total_apis_query: Optional[int] = None,
        salvos_query: int = 0,
    ) -> None:
        with self.resilience.console_lock():
            if acumulado is not None:
                self.acumulado_sqlite = acumulado
            tot_q_apis = max(total_apis_query or self.total_apis, 1)
            passo_atual = ((idx_query - 1) * self.total_apis) + min(idx_api, self.total_apis)
            pct = min(100.0, (passo_atual / self.total_passos) * 100.0)
            largura = 16
            preenchido = int(largura * pct / 100.0)
            cheio = "█" * preenchido
            vazio = "░" * (largura - preenchido)

            agora = time.time()
            decorrido_q = max(agora - self.t_inicio_query, 0.01)
            restante_q = (decorrido_q / max(idx_api, 1)) * max(tot_q_apis - idx_api, 0)

            decorrido_tot = max(agora - self.t_inicio, 0.01)
            restante_tot = (decorrido_tot / max(passo_atual, 1)) * max(self.total_passos - passo_atual, 0)

            cb_ativas = max(0, self.total_apis - len(self.resilience.apis_desativadas))
            cols = shutil.get_terminal_size((120, 24)).columns

            if cols >= 105:
                linha_1 = (
                    f"  {self.AMARELO}[{cheio}{self.CINZA}{vazio}{self.AMARELO}]{self.RESET} "
                    f"{self.NEGRITO}{pct:5.1f}%{self.RESET} | "
                    f"Base: {self.CIANO}{nome_api[:14]:<14}{self.RESET} ({idx_api}/{tot_q_apis}) | "
                    f"Tempo est. query: ~{_fmt_tempo(restante_q)} | "
                    f"Tempo est. total: ~{_fmt_tempo(restante_tot)}"
                )
                linha_2 = (
                    f"  Salvos na query: {self.CIANO}{salvos_query}{self.RESET} | "
                    f"Total único salvo: {self.VERDE}{self.NEGRITO}{self.acumulado_sqlite}{self.RESET} | "
                    f"Bases ativas: {cb_ativas}/{self.total_apis}"
                )
            else:
                linha_1 = (
                    f"  {self.AMARELO}[{cheio}{self.CINZA}{vazio}{self.AMARELO}]{self.RESET} "
                    f"{pct:5.1f}% | {self.CIANO}{nome_api[:12]:<12}{self.RESET} ({idx_api}/{tot_q_apis}) | "
                    f"Q:~{_fmt_tempo(restante_q)} | Tot:~{_fmt_tempo(restante_tot)}"
                )
                linha_2 = (
                    f"  Query:{self.CIANO}{salvos_query}{self.RESET} | "
                    f"Total:{self.VERDE}{self.acumulado_sqlite}{self.RESET} | "
                    f"Ativas:{cb_ativas}/{self.total_apis}"
                )

            if self._eh_tty:
                if self._linhas_visiveis == 2:
                    sys.stdout.write(f"\033[1A\r{self.LIMPAR_LINHA}{linha_1}\n{self.LIMPAR_LINHA}{linha_2}")
                else:
                    sys.stdout.write(f"\r{self.LIMPAR_LINHA}{linha_1}\n{self.LIMPAR_LINHA}{linha_2}")
                    self._linhas_visiveis = 2
            else:
                sys.stdout.write(f"\r{self.LIMPAR_LINHA}{linha_1} || {linha_2.strip()}")
            sys.stdout.flush()

    def finalizar_query(self, idx_query: int, eixo: str, novos: int, acumulado: int) -> None:
        with self.resilience.console_lock():
            self.acumulado_sqlite = acumulado
            duracao_q = time.time() - self.t_inicio_query
            limp_bloco = f"\033[1A\r{self.LIMPAR_LINHA}\n\r{self.LIMPAR_LINHA}\033[1A\r" if (self._eh_tty and self._linhas_visiveis == 2) else f"\r{self.LIMPAR_LINHA}"
            self._linhas_visiveis = 0
            linha = (
                f"{limp_bloco}"
                f"  {self.VERDE}[OK]{self.RESET} Query {self.NEGRITO}{idx_query}/{self.total_queries}{self.RESET} "
                f"concluída em {duracao_q:.1f}s | "
                f"Eixo: {self.CIANO}{eixo[:24]}{self.RESET} | "
                f"{self.VERDE}+{novos} novos únicos{self.RESET} | "
                f"Total único salvo: {self.NEGRITO}{self.AMARELO}{acumulado}{self.RESET}\n"
            )
            sys.stdout.write(linha)
            sys.stdout.flush()


def _resolver_nome_api(cod_api: str, func_api: Callable) -> str:
    mod = sys.modules.get(func_api.__module__)
    return getattr(mod, "NOME_API", cod_api)


def _executar_api_thread(
    cod_api: str,
    func_api: Callable,
    item_q: QueryItem,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
) -> Tuple[str, List[Dict[str, Any]]]:
    api_id = _resolver_nome_api(cod_api, func_api)
    if not resilience.deve_executar_api(api_id):
        return cod_api, []
    if not resilience.tentar_registrar_query(api_id, item_q.query_canonica):
        return cod_api, []

    with resilience.api_lock(api_id):
        if not resilience.deve_executar_api(api_id):
            return cod_api, []
        try:
            query_envio = item_q.queries_por_api.get(cod_api, item_q.query_canonica)
            novos = func_api(
                query_envio,
                settings,
                resilience,
                profile,
                item_q.termos_chave,
            )
            return cod_api, (novos or [])
        except Exception as exc:  # noqa: BLE001 - isola a falha de uma base sem derrubar as demais
            resilience.registrar_log(
                "ERRO", api_id, item_q.query_canonica, "THREAD_EXC", 0, descrever_excecao(exc), 0.0
            )
            return cod_api, []


def executar_pipeline(
    queries: List[QueryItem],
    settings: Settings,
    profile: Optional[DomainProfile] = None,
    oai_endpoints: Optional[List[OaiEndpoint]] = None,
    apis_selecionadas: Optional[List[str]] = None,
    bloco: str = "geral",
    limpar_antes: bool = False,
) -> pd.DataFrame:
    t_pipeline_inicio = time.time()
    prof = profile or DomainProfile()

    if limpar_antes:
        limpar_resultados_pasta(settings.output_dir)

    resilience = ResilienceManager(
        log_path=settings.log_path,
        agrupar_por_query=True,
        log_mode="w" if limpar_antes else "a",
        permitir_fallback_tls=settings.permitir_fallback_tls,
    )
    with resilience:
        return _executar_pipeline_com_auditoria(
            queries, settings, prof, resilience, oai_endpoints, apis_selecionadas, bloco, t_pipeline_inicio
        )


def _executar_pipeline_com_auditoria(
    queries: List[QueryItem],
    settings: Settings,
    prof: DomainProfile,
    resilience: ResilienceManager,
    oai_endpoints: Optional[List[OaiEndpoint]],
    apis_selecionadas: Optional[List[str]],
    bloco: str,
    t_pipeline_inicio: float,
) -> pd.DataFrame:
    inicializar_checkpoint_db(settings.db_path)

    nomes_apis = resolver_conectores(apis_selecionadas, bloco=bloco)
    pipeline_apis = [(nome, CONECTORES_DISPONIVEIS[nome]) for nome in nomes_apis if nome in CONECTORES_DISPONIVEIS]
    if not pipeline_apis and not oai_endpoints:
        raise ValueError("Nenhum conector ou repositório válido selecionado.")

    concluidas = obter_queries_ja_concluidas(settings.db_path)
    acumulado = obter_total_acumulado_sqlite(settings.db_path)

    resilience.audit_logger.info("=" * 72)
    resilience.audit_logger.info(
        f"INÍCIO SESSÃO | Perfil: {prof.nome} | Bloco: {bloco} | APIs: {len(pipeline_apis)} | Queries: {len(queries)} | Concluídas: {len(concluidas)}"
    )
    resilience.audit_logger.info("=" * 72)

    if "OAI_PMH_BATCH" not in concluidas and oai_endpoints:
        termos_globais = sorted({t for q in queries for t in q.termos_chave})
        termos_not_comuns = (
            sorted(set.intersection(*(set(q.termos_not) for q in queries)))
            if queries
            else []
        )
        prof_oai = replace(
            prof,
            termos_exclusao_query=list(prof.termos_exclusao_query) + termos_not_comuns,
        )
        lote_oai = coletar_lote_oai_pmh_paralelo(oai_endpoints, settings, resilience, prof_oai, termos_globais)
        if lote_oai:
            _, acumulado = salvar_checkpoint_query(
                settings.db_path, settings.csv_path, "OAI_PMH_BATCH", lote_oai, forcar_dump_csv=True
            )

    if pipeline_apis:
        nomes_selecionados = [nome for nome, _ in pipeline_apis]
        assinatura_apis = ",".join(sorted(nomes_selecionados))
        progresso = BarraProgressoVisual(len(queries), len(pipeline_apis), resilience)
        with ThreadPoolExecutor(max_workers=settings.max_workers) as executor:
            for idx_q, item_q in enumerate(queries, start=1):
                checkpoint_key = f"{item_q.query_canonica} || apis={assinatura_apis}"
                if checkpoint_key in concluidas:
                    progresso.atualizar(idx_q, len(pipeline_apis), "CHECKPOINT_SKIP", item_q.eixo, acumulado)
                    continue

                apis_desta_query = [
                    (nome, func)
                    for nome, func in pipeline_apis
                    if item_q.apis_alvo is None or nome in item_q.apis_alvo
                ]
                if not apis_desta_query:
                    continue

                nomes_exec = [nome for nome, _ in apis_desta_query]
                progresso.iniciar_query(idx_q, item_q.eixo, item_q.query_canonica, nomes_exec)
                prof_query = replace(
                    prof,
                    termos_exclusao_query=list(prof.termos_exclusao_query) + list(item_q.termos_not),
                )
                resilience.iniciar_bloco_query()
                registros_query: List[Dict[str, Any]] = []
                futures = {
                    executor.submit(_executar_api_thread, nome, func, item_q, settings, resilience, prof_query): nome
                    for nome, func in apis_desta_query
                }

                concluidas_api = 0
                for fut in as_completed(futures):
                    concluidas_api += 1
                    nome_done = futures[fut]
                    _, res = fut.result()
                    if res:
                        registros_query.extend(res)
                    progresso.atualizar(
                        idx_q,
                        concluidas_api,
                        nome_done,
                        item_q.eixo,
                        acumulado,
                        total_apis_query=len(apis_desta_query),
                        salvos_query=len(registros_query),
                    )

                dump_csv = (idx_q % settings.csv_flush_interval == 0) or (idx_q == len(queries))
                novos, acumulado = salvar_checkpoint_query(
                    settings.db_path,
                    settings.csv_path,
                    checkpoint_key,
                    registros_query,
                    forcar_dump_csv=dump_csv,
                    query_origem=item_q.eixo,
                )
                resilience.finalizar_bloco_query(
                    idx_q, len(queries), item_q.eixo, item_q.query_canonica,
                    bloco, nomes_exec, novos, acumulado
                )
                progresso.finalizar_query(idx_q, item_q.eixo, novos, acumulado)

    df_final = carregar_dataframe_consolidado(settings.db_path)
    exportar_resultados(df_final, settings.csv_path, settings.excel_path)
    resilience.registrar_resumo_final(len(df_final), time.time() - t_pipeline_inicio)
    return df_final
