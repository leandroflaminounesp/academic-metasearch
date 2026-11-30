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
    resilience.respeitar_rate_limit(NOME_API, settings.delays["semantic_scholar"])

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
        else:
            resilience.registrar_log("ERRO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
