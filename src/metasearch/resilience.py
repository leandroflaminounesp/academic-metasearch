from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
import logging
import re
import threading
import time
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CODIGOS_FATAIS: Set[int] = {401, 402, 403, 404}
LIMITE_FALHAS_TRANSITORIAS: int = 6


def sanitizar_detalhe(texto: Any) -> str:
    """Remove quebras de linha e mascara eventuais tokens em mensagens de erro/log."""
    limpo = re.sub(r"\s+", " ", str(texto or "")).strip()
    limpo = re.sub(r"(api_key|x-api-key)=([^&\s]+)", r"\1=***", limpo, flags=re.IGNORECASE)
    return limpo[:160]


class ResilienceManager:
    """Controla rate limit, circuit breaker, buffer por query e relatório final de auditoria."""

    def __init__(self, log_path: Optional[Path] = None, agrupar_por_query: bool = False):
        self._lock_global = threading.Lock()
        self._lock_console = threading.Lock()
        self._api_locks: Dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._ultimo_disparo: Dict[str, float] = defaultdict(float)
        self._cache_queries: Dict[str, Set[str]] = defaultdict(set)
        self.falhas_consecutivas: Dict[str, int] = defaultdict(int)
        self.apis_desativadas: Set[str] = set()
        self.openalex_fallback_sem_chave: bool = False
        self.scielo_oai_ja_coletado: bool = False

        self.agrupar_por_query: bool = agrupar_por_query
        self.contagem_ok_por_api: Dict[str, int] = defaultdict(int)
        self.erros_por_api: Dict[str, List[str]] = defaultdict(list)
        self._buffer_sucessos: List[Tuple[str, str]] = []
        self._buffer_erros: List[Tuple[str, str, str]] = []

        self.audit_logger = logging.getLogger(f"AuditoriaAPIs_{id(self)}")
        self.audit_logger.setLevel(logging.INFO)
        self.audit_logger.propagate = False
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
            handler.setFormatter(
                logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%Y-%m-%d %H:%M:%S")
            )
            self.audit_logger.addHandler(handler)

    def deve_executar_api(self, nome_api: str) -> bool:
        with self._lock_global:
            return nome_api not in self.apis_desativadas

    def tentar_registrar_query(self, nome_api: str, query: str) -> bool:
        with self._lock_global:
            if query in self._cache_queries[nome_api]:
                return False
            self._cache_queries[nome_api].add(query)
            return True

    def api_lock(self, nome_api: str) -> threading.Lock:
        with self._lock_global:
            return self._api_locks[nome_api]

    def console_lock(self) -> threading.Lock:
        return self._lock_console

    def respeitar_rate_limit(self, nome_api: str, delay_minimo: float) -> None:
        with self._lock_global:
            agora = time.monotonic()
            ultimo = self._ultimo_disparo.get(nome_api, 0.0)
            espera = max(0.0, delay_minimo - (agora - ultimo))
        if espera > 0:
            time.sleep(espera)
        with self._lock_global:
            self._ultimo_disparo[nome_api] = time.monotonic()

    def iniciar_bloco_query(self) -> None:
        with self._lock_global:
            self._buffer_sucessos.clear()
            self._buffer_erros.clear()

    def finalizar_bloco_query(
        self,
        idx_q: int,
        total_q: int,
        eixo: str,
        query: str,
        bloco: str,
        apis_executadas: List[str],
        novos: int,
        total_acumulado: int,
    ) -> None:
        with self._lock_global:
            sucessos = sorted(self._buffer_sucessos, key=lambda x: x[0])
            erros = sorted(self._buffer_erros, key=lambda x: x[0])
            self._buffer_sucessos.clear()
            self._buffer_erros.clear()

            self.audit_logger.info("-" * 72)
            self.audit_logger.info(f"[QUERY {idx_q}/{total_q}] EIXO: {eixo} | BLOCO: {bloco}")
            self.audit_logger.info(f"BUSCA: {query}")
            self.audit_logger.info(f"INDEXACOES ACIONADAS ({len(apis_executadas)}): {', '.join(apis_executadas)}")
            self.audit_logger.info("-" * 72)

            if sucessos:
                for _, msg in sucessos:
                    self.audit_logger.info(msg)
            else:
                self.audit_logger.info("  (Nenhuma base retornou sucesso nesta query)")

            if erros:
                self.audit_logger.warning("--- OCORRENCIAS / ERROS DESTA QUERY (AO FINAL) ---")
                for _, status_item, msg in erros:
                    if status_item == "AVISO":
                        self.audit_logger.warning(msg)
                    else:
                        self.audit_logger.error(msg)

            self.audit_logger.info(
                f"SUBTOTAL QUERY [{idx_q}/{total_q}] -> +{novos} novos unicos | Total SQLite: {total_acumulado}"
            )
            self.audit_logger.info("-" * 72)

    def registrar_resultado_api(self, nome_api: str, status_http: Any, info_texto: str) -> None:
        info_low = (info_texto or "").lower()
        try:
            codigo_num: Optional[int] = int(status_http)
        except (ValueError, TypeError):
            codigo_num = None

        if codigo_num in (200, 202) and (
            "not a bot" in info_low
            or "anubis" in info_low
            or "<!doctype html" in info_low
            or "<html" in info_low
        ):
            codigo_num = 403

        with self._lock_global:
            if codigo_num == 200:
                self.falhas_consecutivas[nome_api] = 0
                return
            if codigo_num in CODIGOS_FATAIS:
                self.falhas_consecutivas[nome_api] += 2
            else:
                self.falhas_consecutivas[nome_api] += 1

            if self.falhas_consecutivas[nome_api] >= LIMITE_FALHAS_TRANSITORIAS:
                if nome_api not in self.apis_desativadas:
                    self.apis_desativadas.add(nome_api)
                    self.audit_logger.warning(
                        f"CIRCUIT BREAKER: {nome_api} desativada temporariamente (HTTP: {status_http})."
                    )

    def registrar_log(
        self,
        status: str,
        api_nome: str,
        query: str,
        http_code: Any,
        qtd_aprovados: int,
        detalhe: str = "",
        elapsed: float = 0.0,
    ) -> None:
        detalhe_limpo = sanitizar_detalhe(detalhe)
        q_curta = (query[:55] + "...") if len(query) > 58 else query
        msg = (
            f"API: {api_nome:<20} | STATUS: {status:<8} | HTTP: {str(http_code):<11} | "
            f"OK: {qtd_aprovados:<3} | TEMPO: {elapsed:>5.2f}s | "
            f"QUERY: '{q_curta}' | INFO: {detalhe_limpo}"
        )
        with self._lock_global:
            if status == "SUCESSO":
                self.contagem_ok_por_api[api_nome] += int(qtd_aprovados)
            else:
                self.erros_por_api[api_nome].append(f"[{status} HTTP {http_code}] {detalhe_limpo}")

            if self.agrupar_por_query and not query.startswith("OAI_PMH:"):
                if status == "SUCESSO":
                    self._buffer_sucessos.append((api_nome, msg))
                else:
                    self._buffer_erros.append((api_nome, status, msg))
            else:
                if status == "SUCESSO":
                    self.audit_logger.info(msg)
                elif status == "AVISO":
                    self.audit_logger.warning(msg)
                else:
                    self.audit_logger.error(msg)

        if not query.startswith("OAI_PMH:"):
            self.registrar_resultado_api(api_nome, http_code, detalhe_limpo)

    def registrar_resumo_final(self, total_unicos: int, elapsed_total: float) -> None:
        with self._lock_global:
            total_bruto = sum(self.contagem_ok_por_api.values())
            itens = sorted(self.contagem_ok_por_api.items())
            erros_itens = sorted(self.erros_por_api.items())
            cb_off = sorted(self.apis_desativadas)
            m, s = divmod(int(elapsed_total), 60)
            h, m = divmod(m, 60)
            tempo_str = f"{h:02d}h{m:02d}m{s:02d}s" if h > 0 else f"{m:02d}m{s:02d}s"

            self.audit_logger.info("=" * 72)
            self.audit_logger.info("RESUMO FINAL DA AUDITORIA")
            self.audit_logger.info("-" * 72)
            self.audit_logger.info("1) REGISTROS APROVADOS POR INDEXACAO (SUCESSO):")
            if itens:
                for api_nome, qtd in itens:
                    self.audit_logger.info(f"  - {api_nome:<22}: {qtd} registros aprovados")
            else:
                self.audit_logger.info("  (Nenhuma nova requisicao executada; dados carregados do checkpoint)")
            self.audit_logger.info("-" * 72)
            self.audit_logger.info(f"TOTAL BRUTO SOMADO (todas as indexacoes) : {total_bruto}")
            self.audit_logger.info(f"TOTAL UNICO CONSOLIDADO (SQLite/CSV/XLSX): {total_unicos}")
            self.audit_logger.info("-" * 72)
            self.audit_logger.info("2) ERROS E AVISOS OCORRIDOS NA SESSAO (CONSOLIDADO FINAL):")
            if erros_itens:
                for api_nome, lista_err in erros_itens:
                    ultimo = lista_err[-1]
                    cb_flag = " [DESATIVADA PELO CIRCUIT BREAKER]" if api_nome in cb_off else ""
                    self.audit_logger.warning(f"  - {api_nome:<22}: {len(lista_err)} falha(s){cb_flag} | Ultimo: {ultimo}")
            else:
                self.audit_logger.info("  Nenhum erro ou aviso registrado nesta execucao!")
            self.audit_logger.info("-" * 72)
            self.audit_logger.info(f"TEMPO TOTAL DA EXECUCAO                  : {tempo_str}")
            self.audit_logger.info("=" * 72)


def requisicao_resiliente(
    url: str,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, Any]] = None,
    timeout: Tuple[int, int] = (5, 25),
) -> requests.Response:
    """Executa GET com fallback SSL controlado para repositorios institucionais."""
    try:
        return requests.get(url, params=params, headers=headers, timeout=timeout, verify=True)
    except requests.exceptions.SSLError:
        return requests.get(url, params=params, headers=headers, timeout=timeout, verify=False)
