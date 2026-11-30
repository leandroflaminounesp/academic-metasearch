from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro, reconstruir_resumo_openalex

NOME_API = "01.OPENALEX"


def consultar_openalex(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    per_page: int = 25,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays["openalex"])

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://api.openalex.org/works"
    params: Dict[str, Any] = {"search": query, "per-page": per_page}
    if settings.academic_email:
        params["mailto"] = settings.academic_email
    if settings.openalex_api_key and not resilience.openalex_fallback_sem_chave:
        params["api_key"] = settings.openalex_api_key

    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code in (401, 403) and "api_key" in params:
            resilience.openalex_fallback_sem_chave = True
            params.pop("api_key", None)
            resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)

        if resp.status_code == 200:
            items = resp.json().get("results", [])
            for item in items:
                titulo = item.get("title") or ""
                resumo = reconstruir_resumo_openalex(item.get("abstract_inverted_index") or {})
                ano = item.get("publication_year") or ""
                doi = item.get("doi")
                landing = doi or (item.get("primary_location") or {}).get("landing_page_url") or item.get("id") or ""
                source_info = (item.get("primary_location") or {}).get("source") or {}
                local = source_info.get("display_name") or "OpenAlex"
                autores = [(a.get("author") or {}).get("display_name", "") for a in item.get("authorships", [])]
                autores_str = "; ".join(a for a in autores if a)
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, local, ano, landing,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(items)}", time.time() - t0)
        else:
            resilience.registrar_log("ERRO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
