from collections import defaultdict
from itertools import count
from pathlib import Path
from types import TracebackType
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple, Type
from urllib.parse import urlsplit
import logging
import re
import socket
import threading
import time

import requests
import urllib3
import urllib3.util.connection as urllib3_cn

from metasearch.config import USER_AGENT_PADRAO

CODIGOS_FATAIS: Set[int] = {401, 402, 403, 404}
LIMITE_FALHAS_TRANSITORIAS: int = 6

MARCADORES_ANTIBOT: Tuple[str, ...] = (
    "establishing a secure connection",
    "anubis",
    "not a bot",
    "just a moment",
    "cloudflare",
)

_RE_PARAM_SENSIVEL = re.compile(r"(api_key|x-api-key|mailto|email)=([^&\s'\"]+)", re.IGNORECASE)
_RE_BEARER = re.compile(r"(Bearer)\s+[^\s]+", re.IGNORECASE)
_RE_EMAIL = re.compile(r"[\w.+-]+(?:@|%40)[\w-]+(?:\.[\w-]+)+", re.IGNORECASE)

# Gatilhos dos diagnósticos E01..E08 (docs/specs/project_spec.md), comparados com o detalhe
# já sanitizado e em minúsculas. Códigos HTTP são comparados por igualdade exata.
_GATILHOS_E01 = ("anti-bot", "cloudflare", "anubis", "next.js", "<html", "<!doctype")
_GATILHOS_E02 = ("too many requests",)
_GATILHOS_E03 = (
    "timeout",
    "timed out",
    "connectionerror",
    "max retries",
    "sslerror",
    "name resolution",
    "connection aborted",
    "connection reset",
    "remote end closed",
)
_GATILHOS_E06 = ("identify falhou",)
_GATILHOS_E07 = (
    "jsondecodeerror",
    "expecting value",
    "parseerror",
    "not well-formed",
    "entitiesforbidden",  # XML recusado pela proteção defusedxml (entidades/XXE)
    "externalreferenceforbidden",
    "dtdforbidden",
    "syntax error",
    "unicodedecodeerror",
    "invalid control character",
    "keyerror",
    "typeerror",
    "attributeerror",
    "indexerror",
)

_SEQ_LOGGER = count(1)


def configurar_rede_padrao() -> None:
    """
    Política de rede da CLI, aplicada explicitamente em `main.py` (e não na importação do módulo):
    força IPv4 (alguns portais acadêmicos anunciam IPv6 inalcançável) e silencia o aviso do urllib3
    sobre requisições sem verificação TLS, pois cada fallback é registrado no log de auditoria.
    """
    urllib3_cn.allowed_gai_family = lambda: socket.AF_INET
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def descrever_excecao(exc: BaseException) -> str:
    """Inclui o tipo da exceção na mensagem para permitir o diagnóstico E03 x E07 no relatório."""
    return f"{type(exc).__name__}: {exc}"


def sanitizar_detalhe(texto: Any) -> str:
    """Remove quebras de linha, mascara tokens e e-mails (LGPD) e resume telas anti-bot/Next.js."""
    limpo = re.sub(r"\s+", " ", str(texto or "")).strip()
    limpo = _RE_PARAM_SENSIVEL.sub(r"\1=***", limpo)
    limpo = _RE_BEARER.sub(r"\1 ***", limpo)
    limpo = _RE_EMAIL.sub("***@***", limpo)
    low = limpo.lower()
    if any(k in low for k in MARCADORES_ANTIBOT):
        return "Proteção anti-bot (Cloudflare/Anubis) ativa na plataforma; artigos indexados via OpenAlex/Crossref/DOAJ"
    if "<!doctype html" in low and "next-head" in low:
        return "Portal web migrado para Next.js (API antiga descontinuada); cobertura mantida via BDTD e Oasisbr"
    return limpo[:160]


def _contem(detalhes: Iterable[str], gatilhos: Tuple[str, ...]) -> bool:
    return any(g in det for det in detalhes for g in gatilhos)


class ResilienceManager:
    """Controla rate limit, circuit breaker, buffer por query e relatório final de auditoria."""

    def __init__(
        self,
        log_path: Optional[Path] = None,
        agrupar_por_query: bool = False,
        log_mode: str = "a",
        permitir_fallback_tls: bool = True,
    ):
        self._lock_global = threading.Lock()
        self._lock_console = threading.Lock()
        self._api_locks: Dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._ultimo_disparo: Dict[str, float] = defaultdict(float)
        self._cache_queries: Dict[str, Set[str]] = defaultdict(set)
        self.falhas_consecutivas: Dict[str, int] = defaultdict(int)
        self.apis_desativadas: Set[str] = set()
        self.scielo_oai_ja_coletado: bool = False
        self.permitir_fallback_tls: bool = permitir_fallback_tls
        self.fallbacks_tls_por_host: Dict[str, int] = defaultdict(int)

        self.agrupar_por_query: bool = agrupar_por_query
        self.contagem_ok_por_api: Dict[str, int] = defaultdict(int)
        self.erros_por_api: Dict[str, List[str]] = defaultdict(list)
        # (api, código HTTP exato, detalhe sanitizado em minúsculas) de cada falha/aviso da sessão
        self._ocorrencias: List[Tuple[str, str, str]] = []
        self._buffer_sucessos: List[Tuple[str, str]] = []
        self._buffer_erros: List[Tuple[str, str, str]] = []

        # Nome sequencial: nunca é reaproveitado entre instâncias (id() pode ser), evitando que uma
        # execução nova herde o FileHandler de uma anterior e escreva no log errado.
        self.audit_logger = logging.getLogger(f"metasearch.auditoria.{next(_SEQ_LOGGER)}")
        self.audit_logger.setLevel(logging.INFO)
        self.audit_logger.propagate = False
        for antigo in list(self.audit_logger.handlers):  # defensivo (ex.: módulo recarregado)
            self.audit_logger.removeHandler(antigo)
            antigo.close()
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            handler: logging.Handler = logging.FileHandler(log_path, mode=log_mode, encoding="utf-8")
            handler.setFormatter(
                logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%Y-%m-%d %H:%M:%S")
            )
        else:
            handler = logging.NullHandler()
        self.audit_logger.addHandler(handler)

    def fechar(self) -> None:
        """Fecha e desanexa os handlers do log de auditoria (libera o arquivo, inclusive no Windows)."""
        for handler in list(self.audit_logger.handlers):
            self.audit_logger.removeHandler(handler)
            handler.close()

    def __enter__(self) -> "ResilienceManager":
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc: Optional[BaseException],
        tb: Optional[TracebackType],
    ) -> None:
        self.fechar()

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

    def registrar_fallback_tls(self, url: str) -> None:
        """Registra que a verificação de certificado foi desativada para um host (sem query string)."""
        host = urlsplit(url).hostname or "host-desconhecido"
        with self._lock_global:
            self.fallbacks_tls_por_host[host] += 1
            primeira_vez = self.fallbacks_tls_por_host[host] == 1
            if primeira_vez:
                self.audit_logger.warning(
                    f"TLS SEM VERIFICACAO: certificado de '{host}' nao pode ser validado; "
                    "requisicao repetida sem verificar o certificado (desative com PERMITIR_FALLBACK_TLS=0)."
                )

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
                f"SUBTOTAL QUERY [{idx_q}/{total_q}] -> +{novos:02d} novos unicos | Total SQLite: {total_acumulado}"
            )
            self.audit_logger.info("-" * 72)

    def registrar_resultado_api(self, nome_api: str, status_http: Any, info_texto: str) -> None:
        info_low = (info_texto or "").lower()
        try:
            codigo_num: Optional[int] = int(status_http)
        except (ValueError, TypeError):
            codigo_num = None

        eh_antibot_html = any(k in info_low for k in MARCADORES_ANTIBOT)
        if codigo_num in (200, 202) and (
            eh_antibot_html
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
                        f"CIRCUIT BREAKER: {nome_api} desativada ate o fim desta execucao (HTTP: {status_http})."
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
        q_curta = (query[:33] + "...") if len(query) > 36 else query
        q_col = f"'{q_curta}'"
        ok_val = 0 if status != "SUCESSO" else int(qtd_aprovados)
        tempo_val = 0.0 if status != "SUCESSO" else float(elapsed)
        ok_col = f"{ok_val:02d}"
        msg = (
            f"API: {api_nome:<20} | STATUS: {status:<8} | HTTP: {http_code!s:<11} | "
            f"OK: {ok_col:<3} | TEMPO: {tempo_val:>6.2f}s | "
            f"QUERY: {q_col:<38} | INFO: {detalhe_limpo}"
        )
        with self._lock_global:
            if status == "SUCESSO":
                self.contagem_ok_por_api[api_nome] += int(qtd_aprovados)
            else:
                self.erros_por_api[api_nome].append(f"[{status} HTTP {http_code}] {detalhe_limpo}")
                self._ocorrencias.append((api_nome, str(http_code).strip(), detalhe_limpo.lower()))

            if self.agrupar_por_query and not query.startswith("OAI_PMH:"):
                if status == "SUCESSO":
                    self._buffer_sucessos.append((api_nome, msg))
                else:
                    self._buffer_erros.append((api_nome, status, msg))
            elif status == "SUCESSO":
                self.audit_logger.info(msg)
            elif status == "AVISO":
                self.audit_logger.warning(msg)
            else:
                self.audit_logger.error(msg)

        if not query.startswith("OAI_PMH:"):
            self.registrar_resultado_api(api_nome, http_code, detalhe_limpo)

    def _gerar_diagnosticos_spec(
        self,
        cb_off: List[str],
        total_bruto: int,
        houve_execucao: bool,
    ) -> List[str]:
        """Mapeia as ocorrências da sessão para a taxonomia E01..E08 de docs/specs/project_spec.md."""
        codigos = {http for _, http, _ in self._ocorrencias}
        detalhes = [det for _, _, det in self._ocorrencias]
        dicas: List[str] = []
        if codigos & {"401", "403"} or _contem(detalhes, _GATILHOS_E01):
            dicas.append(
                "[E01 - BLOQUEIO/ANTI-BOT] Portal com protecao anti-bot ou acesso restrito; use fontes abertas redundantes (OpenAlex/Crossref/DOAJ)."
            )
        if "429" in codigos or _contem(detalhes, _GATILHOS_E02):
            dicas.append(
                "[E02 - RATE LIMIT HTTP 429] Limite de requisicoes atingido; aguarde alguns minutos ou aumente 'delays' em config.py."
            )
        erro_servidor = any(len(c) == 3 and c.isdigit() and c.startswith("5") for c in codigos)
        if erro_servidor or _contem(detalhes, _GATILHOS_E03):
            dicas.append(
                "[E03 - INSTABILIDADE DE REDE/TIMEOUT] Queda ou lentidao no servidor remoto; voce pode reexecutar com '--retomar'."
            )
        if codigos & {"400", "414", "422"}:
            dicas.append(
                "[E04 - SINTAXE/TAMANHO DE QUERY] Expressao longa ou operador nao aceito; ajuste no passo de Pre-Visualizacao por Indexador."
            )
        if "404" in codigos:
            dicas.append(
                "[E05 - ENDPOINT INDISPONIVEL] Rota de API alterada na origem; utilize conector alternativo do grupo."
            )
        if _contem(detalhes, _GATILHOS_E06):
            dicas.append(
                "[E06 - OAI-PMH INACESSIVEL] Repositorio nao respondeu ao 'Identify'; o motor abortou 'ListRecords' para evitar travamento."
            )
        if "THREAD_EXC" in codigos or _contem(detalhes, _GATILHOS_E07):
            dicas.append(
                "[E07 - FALHA DE PARSING XML/JSON] Resposta inesperada da fonte isolada sem travar o motor; inspecione o campo INFO no log."
            )
        if cb_off:
            dicas.append(
                f"[CIRCUIT BREAKER ATIVO] Base(s) pausada(s) apos falhas seguidas ({', '.join(cb_off)}) para proteger o tempo da busca."
            )
        if self.fallbacks_tls_por_host:
            hosts = ", ".join(sorted(self.fallbacks_tls_por_host))
            dicas.append(
                f"[TLS SEM VERIFICACAO] Certificado invalido em: {hosts}; os dados vieram sem verificacao TLS (use PERMITIR_FALLBACK_TLS=0 para bloquear)."
            )
        if total_bruto == 0 and houve_execucao and not self._ocorrencias:
            dicas.append(
                "[E08 - ZERO RESULTADOS COM HTTP 200] As APIs responderam, mas nada casou; reduza blocos AND ou ative a lista em Ingles."
            )
        return dicas

    def registrar_resumo_final(self, total_unicos: int, elapsed_total: float) -> None:
        with self._lock_global:
            total_bruto = sum(self.contagem_ok_por_api.values())
            itens = sorted(self.contagem_ok_por_api.items())
            erros_itens = sorted(self.erros_por_api.items())
            total_erros = sum(len(lista_err) for _, lista_err in erros_itens)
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
                    self.audit_logger.info(f"  - {api_nome:<22}: {qtd:02d} registros aprovados")
            else:
                self.audit_logger.info("  (Nenhuma nova requisicao executada; dados carregados do checkpoint)")
            self.audit_logger.info("-" * 72)
            self.audit_logger.info(f"TOTAL BRUTO SOMADO (todas as indexacoes) : {total_bruto}")
            self.audit_logger.info(f"TOTAL UNICO CONSOLIDADO (SQLite/CSV/XLSX): {total_unicos}")
            self.audit_logger.info(f"TOTAL DE ERROS E AVISOS NA SESSAO        : {total_erros}")
            self.audit_logger.info("-" * 72)
            self.audit_logger.info("2) ERROS E AVISOS OCORRIDOS NA SESSAO (CONSOLIDADO FINAL):")
            if erros_itens:
                for api_nome, lista_err in erros_itens:
                    ultimo = lista_err[-1]
                    cb_flag = " [DESATIVADA PELO CIRCUIT BREAKER]" if api_nome in cb_off else ""
                    self.audit_logger.warning(
                        f"  - {api_nome:<22}: {len(lista_err):02d} falha(s){cb_flag} | Ultimo: {ultimo}"
                    )
            else:
                self.audit_logger.info("  Nenhum erro ou aviso registrado nesta execucao!")
            for host, qtd in sorted(self.fallbacks_tls_por_host.items()):
                self.audit_logger.warning(f"  - TLS sem verificacao em {host:<26}: {qtd:02d} requisicao(oes)")
            diagnosticos = self._gerar_diagnosticos_spec(
                cb_off=cb_off,
                total_bruto=total_bruto,
                houve_execucao=bool(itens),
            )
            if diagnosticos:
                self.audit_logger.info("-" * 72)
                self.audit_logger.info("3) DIAGNOSTICO E COMO AGIR (REFERENCIA PROJECT_SPEC E01-E08):")
                for diag in diagnosticos:
                    self.audit_logger.info(f"  * {diag}")
            self.audit_logger.info("-" * 72)
            self.audit_logger.info(f"TEMPO TOTAL DA EXECUCAO                  : {tempo_str}")
            self.audit_logger.info("=" * 72)


def requisicao_resiliente(
    url: str,
    params: Optional[Mapping[str, Any]] = None,
    headers: Optional[Mapping[str, Any]] = None,
    timeout: Tuple[float, float] = (12, 35),
    resilience: Optional[ResilienceManager] = None,
) -> requests.Response:
    """
    Executa GET com 1 retentativa em timeout/queda transitória.

    Se o certificado TLS do servidor for inválido, repete sem verificação apenas quando permitido
    (`resilience.permitir_fallback_tls`, padrão True) e registra o host no log de auditoria.
    """
    permitir_fallback = resilience.permitir_fallback_tls if resilience is not None else True

    def _get(verificar_tls: bool) -> requests.Response:
        return requests.get(url, params=params, headers=headers, timeout=timeout, verify=verificar_tls)

    def _get_com_fallback_tls() -> requests.Response:
        try:
            return _get(True)
        except requests.exceptions.SSLError:
            if not permitir_fallback:
                raise
            if resilience is not None:
                resilience.registrar_fallback_tls(url)
            return _get(False)

    try:
        return _get_com_fallback_tls()
    except requests.exceptions.SSLError:
        # SSLError herda de ConnectionError, mas repetir não resolve certificado inválido.
        raise
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
        time.sleep(1.2)
        return _get_com_fallback_tls()


def verificar_conexao_internet(timeout: float = 3.0) -> Tuple[bool, str]:
    """Verifica rapidamente se há conexão ativa com a internet para consultar as APIs."""
    alvos = (
        ("OpenAlex", "https://api.openalex.org/works?per-page=1"),
        ("Crossref", "https://api.crossref.org/works?rows=1"),
    )
    for nome, url in alvos:
        try:
            resp = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT_PADRAO})
            if resp.status_code < 500:
                return True, f"Conexão ativa ({nome} acessível)"
        except Exception:  # noqa: BLE001 - sonda de conectividade: qualquer falha significa "offline"
            continue
    return False, "Sem conexão com a internet ou APIs inacessíveis no momento"
