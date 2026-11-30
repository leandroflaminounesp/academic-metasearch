from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "04.CORE"


def consultar_core_api(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    limit: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("core", 1.0))

    if not settings.core_api_key:
        resilience.registrar_log(
            "AVISO", NOME_API, query, "SEM_CHAVE", 0,
            "Requer CORE_API_KEY gratuita no .env (https://core.ac.uk/services/api)", 0.0
        )
        return []

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://api.core.ac.uk/v3/search/works"
    headers = {
        "Authorization": f"Bearer {settings.core_api_key}",
        "User-Agent": settings.user_agent,
    }
    params = {"q": query, "limit": limit}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            items = resp.json().get("results", [])
            for item in items:
                titulo = item.get("title") or ""
                resumo = item.get("abstract") or ""
                ano = item.get("yearPublished") or ""
                autores_str = "; ".join(a.get("name", "") for a in (item.get("authors") or []) if a.get("name"))
                local = item.get("publisher") or "CORE Repository"
                link = (
                    item.get("downloadUrl")
                    or (item.get("sourceFulltextUrls") or [""])[0]
                    or (f"https://doi.org/{item['doi']}" if item.get("doi") else "")
                )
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
