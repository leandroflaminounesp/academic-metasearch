from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "03.SEMANTIC_SCHOLAR"


def consultar_semantic_scholar(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    limit: int = 20,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []

    delay_s2 = settings.delays.get("semantic_scholar", 1.2)
    resilience.respeitar_rate_limit(NOME_API, delay_s2)

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {
        "query": limpar_query_para_busca_livre(query) or query,
        "limit": limit,
        "fields": "title,abstract,authors,year,venue,url,externalIds",
    }
    headers = {"User-Agent": settings.user_agent}
    if settings.s2_api_key:
        headers["x-api-key"] = settings.s2_api_key

    max_tentativas = 3
    for tentativa in range(1, max_tentativas + 1):
        try:
            resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
            if resp.status_code == 200:
                items = resp.json().get("data", [])
                for item in items:
                    titulo = item.get("title") or ""
                    resumo = item.get("abstract") or ""
                    ano = item.get("year") or ""
                    local = item.get("venue") or "Semantic Scholar"
                    autores_str = "; ".join(a.get("name", "") for a in (item.get("authors") or []) if a.get("name"))
                    ext_ids = item.get("externalIds") or {}
                    doi = ext_ids.get("DOI")
                    link = f"https://doi.org/{doi}" if doi else (item.get("url") or "")
                    resultados.extend(
                        avaliar_e_formatar_registro(
                            titulo, resumo, autores_str, local, ano, link,
                            fonte_api=NOME_API, termos_query=termos_query,
                            profile=profile, score_minimo=settings.score_minimo,
                        )
                    )
                resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(items)}", time.time() - t0)
                return resultados

            if resp.status_code == 429 and tentativa < max_tentativas:
                if delay_s2 > 0:
                    retry_after = getattr(resp, "headers", {}).get("Retry-After")
                    espera = float(retry_after) if (retry_after and str(retry_after).isdigit()) else (2.0 ** tentativa) + 1.0
                    time.sleep(min(espera, 12.0))
                continue

            resilience.registrar_log("ERRO", NOME_API, query, resp.status_code, 0, getattr(resp, "text", "")[:100], time.time() - t0)
            break
        except Exception as exc:
            if tentativa == max_tentativas:
                resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
            elif delay_s2 > 0:
                time.sleep(1.5 * tentativa)
    return resultados
