from typing import Any, Dict, List
import re
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "12.ZENODO"


def consultar_zenodo(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    size: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("zenodo", 0.6))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://zenodo.org/api/records"
    params = {"q": query, "size": size}
    headers = {"User-Agent": settings.user_agent, "Accept": "application/json"}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            hits = resp.json().get("hits", {}).get("hits", [])
            for h in hits:
                meta = h.get("metadata", {})
                titulo = meta.get("title") or ""
                resumo = re.sub(r"<[^>]+>", " ", meta.get("description") or "")
                creators = meta.get("creators") or []
                autores_str = "; ".join(c.get("name", "") for c in creators if c.get("name"))
                ano = (meta.get("publication_date") or "")[:4]
                link = (h.get("links") or {}).get("html") or h.get("doi_url") or ""
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, "Zenodo", ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(hits)}", time.time() - t0)
        else:
            resilience.registrar_log("AVISO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
