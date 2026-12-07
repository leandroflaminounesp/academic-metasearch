"""Infraestrutura comum aos conectores: ciclo de consulta auditada e leitura segura de XML externo.

Todo conector de busca cumpre o mesmo contrato (AGENTS.md §3, "Polite Scraping"):

1. respeita o Circuit Breaker da sessão (`deve_executar_api`);
2. respeita o intervalo mínimo entre consultas à mesma API (`respeitar_rate_limit`);
3. identifica-se com `User-Agent` e passa pela requisição resiliente (retentativa e fallback TLS);
4. isola qualquer exceção, registrando-a no `auditoria_apis.log` (E01–E08) sem derrubar o motor.

`executar_consulta` garante 1, 2 e 4; `ConsultaFonte.get` garante 3. Um conector novo só escreve o que
é específico da fonte: a URL, os parâmetros e como transformar cada item em `RegistroBruto`.

- Caso comum (uma requisição -> lista de itens): declare uma `FonteRest` e chame `consultar_fonte_rest`.
- Casos com várias etapas (rotas alternativas, busca + detalhamento, fallback): use `executar_consulta`
  com uma função `corpo(consulta)` que usa `consulta.get`, `consulta.adicionar` e `consulta.registrar*`.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple
import time

import defusedxml.ElementTree as DefusedET
import requests

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, descrever_excecao, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

Registro = Dict[str, Any]


def ler_xml(texto: str) -> Any:
    """Converte XML vindo de fonte externa em árvore, recusando entidades e referências externas.

    Bloqueia ataques como "billion laughs" (expansão de entidades) e XXE (leitura de arquivos locais).
    A falha levanta `EntitiesForbidden`/`ExternalReferenceForbidden`, registrada como E07 no log.
    """
    return DefusedET.fromstring(texto)


def resposta_e_json(resp: requests.Response) -> bool:
    """Indica se a resposta declara JSON (portais que devolvem HTML anti-bot com HTTP 200 ficam de fora)."""
    return "application/json" in resp.headers.get("Content-Type", "").lower()


class RegistroBruto(NamedTuple):
    """Campos extraídos de um item da fonte, antes da pontuação BM25 e da formatação final."""

    titulo: Any
    resumo: Any
    autores: str
    local: str
    ano: Any
    url: str


@dataclass
class ConsultaFonte:
    """Estado de uma consulta a uma fonte: requisições identificadas, registros aprovados e log de auditoria."""

    nome_api: str
    query: str  # texto registrado no log de auditoria
    settings: Settings
    resilience: ResilienceManager
    profile: DomainProfile
    termos_query: List[str]
    t0: float = field(default_factory=time.time)
    resultados: List[Registro] = field(default_factory=list)

    def get(
        self,
        url: str,
        params: Optional[Mapping[str, Any]] = None,
        headers_extra: Optional[Mapping[str, str]] = None,
        timeout: Optional[Tuple[float, float]] = None,
    ) -> requests.Response:
        """GET resiliente com `User-Agent` identificável e o timeout padrão das configurações."""
        headers = {"User-Agent": self.settings.user_agent, **(headers_extra or {})}
        return requisicao_resiliente(
            url,
            params=params,
            headers=headers,
            timeout=self.settings.timeout_padrao if timeout is None else timeout,
            resilience=self.resilience,
        )

    def adicionar(
        self, registro: RegistroBruto, *, score_minimo: Optional[float] = None, fonte_api: Optional[str] = None
    ) -> None:
        """Pontua o item (BM25 + filtro NOT) e guarda-o se atingir o score mínimo."""
        self.resultados.extend(
            avaliar_e_formatar_registro(
                registro.titulo, registro.resumo, registro.autores, registro.local, registro.ano, registro.url,
                fonte_api=fonte_api or self.nome_api,
                termos_query=self.termos_query,
                profile=self.profile,
                score_minimo=self.settings.score_minimo if score_minimo is None else score_minimo,
            )
        )

    def registrar(
        self, nivel: str, codigo: Any, quantidade: int, info: str, *, api: Optional[str] = None, query: Optional[str] = None
    ) -> None:
        self.resilience.registrar_log(
            nivel, api or self.nome_api, self.query if query is None else query, codigo, quantidade, info, time.time() - self.t0
        )

    def registrar_sucesso(self, codigo: Any, info: str) -> None:
        self.registrar("SUCESSO", codigo, len(self.resultados), info)

    def registrar_falha_http(self, resp: requests.Response, nivel: str = "ERRO") -> None:
        self.registrar(nivel, resp.status_code, 0, resp.text[:100])


def executar_consulta(
    nome_api: str,
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    corpo: Callable[[ConsultaFonte], None],
    *,
    delay_key: str,
    delay_padrao: float,
    query_log: Optional[str] = None,
) -> List[Registro]:
    """Executa `corpo` dentro do contrato comum (Circuit Breaker, rate limit e isolamento de exceções).

    Devolve os registros aprovados; se `corpo` falhar no meio, devolve o que já tinha sido aprovado.
    """
    if not resilience.deve_executar_api(nome_api):
        return []
    resilience.respeitar_rate_limit(nome_api, settings.delays.get(delay_key, delay_padrao))

    consulta = ConsultaFonte(
        nome_api=nome_api,
        query=query if query_log is None else query_log,
        settings=settings,
        resilience=resilience,
        profile=profile,
        termos_query=termos_query,
    )
    try:
        corpo(consulta)
    except Exception as exc:  # noqa: BLE001 - isola a falha da fonte e segue para as demais (E03/E07 no log)
        consulta.registrar("ERRO", "EXCECAO", 0, descrever_excecao(exc))
    return consulta.resultados


def _ler_json(resp: requests.Response) -> Any:
    return resp.json()


@dataclass(frozen=True)
class FonteRest:
    """Descrição declarativa de uma fonte do tipo "uma requisição -> lista de itens"."""

    nome_api: str
    url: str
    delay_key: str
    delay_padrao: float
    extrair_itens: Callable[[Any], Sequence[Any]]
    mapear_item: Callable[[Any], Optional[RegistroBruto]]
    headers_extra: Mapping[str, str] = field(default_factory=dict)
    exigir_json: bool = False  # exige Content-Type JSON além do HTTP 200
    nivel_falha_http: str = "ERRO"  # nível registrado quando a fonte responde sem sucesso
    ler_corpo: Callable[[requests.Response], Any] = _ler_json


def consultar_rest(consulta: ConsultaFonte, fonte: FonteRest, params: Optional[Mapping[str, Any]] = None) -> None:
    """Uma requisição à `fonte`: mapeia cada item em registro e registra sucesso ou falha HTTP no log."""
    resp = consulta.get(fonte.url, params=params, headers_extra=fonte.headers_extra)
    if resp.status_code == 200 and (not fonte.exigir_json or resposta_e_json(resp)):
        itens = fonte.extrair_itens(fonte.ler_corpo(resp))
        for item in itens:
            registro = fonte.mapear_item(item)
            if registro is not None:
                consulta.adicionar(registro)
        consulta.registrar_sucesso(resp.status_code, f"Brutos={len(itens)}")
    else:
        consulta.registrar_falha_http(resp, fonte.nivel_falha_http)


def consultar_fonte_rest(
    fonte: FonteRest,
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    params: Optional[Mapping[str, Any]] = None,
) -> List[Registro]:
    """Atalho para conectores declarativos: contrato comum + uma requisição à `fonte`."""
    return executar_consulta(
        fonte.nome_api, query, settings, resilience, profile, termos_query,
        lambda consulta: consultar_rest(consulta, fonte, params),
        delay_key=fonte.delay_key,
        delay_padrao=fonte.delay_padrao,
    )
