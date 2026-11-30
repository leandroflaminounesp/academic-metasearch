from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "13.DATAVERSE"


def consultar_dataverse(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    per_page: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("dataverse", 1.0))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://dataverse.harvard.edu/api/search"
    params = {"q": query, "per_page": per_page}
    headers = {"User-Agent": settings.user_agent, "Accept": "application/json"}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            items = resp.json().get("data", {}).get("items", [])
            for item in items:
                titulo = item.get("name") or ""
                resumo = item.get("description") or ""
                autores = item.get("authors") or []
                autores_str = "; ".join(autores) if isinstance(autores, list) else str(autores)
                ano = (item.get("published_at") or "")[:4]
                link = item.get("url") or ""
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, "Harvard Dataverse", ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(items)}", time.time() - t0)
        else:
            resilience.registrar_log("AVISO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
