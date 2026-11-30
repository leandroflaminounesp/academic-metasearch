from typing import Any, Dict, List
import time
import urllib.parse

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, simplificar_query_doaj
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "14.DOAJ"


def consultar_doaj(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    page_size: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("doaj", 0.8))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    q_sanitizada = simplificar_query_doaj(query, max_termos=4)
    q_encoded = urllib.parse.quote(q_sanitizada, safe="")
    rotas = [
        f"https://doaj.org/api/v3/search/articles/{q_encoded}",
        f"https://doaj.org/api/v2/search/articles/{q_encoded}",
        f"https://doaj.org/api/search/articles/{q_encoded}",
    ]
    headers = {"Accept": "application/json", "User-Agent": settings.user_agent}
    params = {"pageSize": page_size}
    ultimo_status: Any = "ERR"
    ultimo_texto = ""

    try:
        for url in rotas:
            resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
            ultimo_status = resp.status_code
            ultimo_texto = resp.text[:100]
            if resp.status_code == 200 and "application/json" in resp.headers.get("Content-Type", "").lower():
                items = resp.json().get("results", [])
                for item in items:
                    bib = item.get("bibjson", {})
                    titulo = bib.get("title") or ""
                    resumo = bib.get("abstract") or ""
                    autores_str = "; ".join(a.get("name", "") for a in (bib.get("author") or []) if a.get("name"))
                    ano = bib.get("year") or ""
                    local = (bib.get("journal") or {}).get("title") or "DOAJ"
                    links = bib.get("link") or []
                    link = links[0].get("url", "") if links and isinstance(links[0], dict) else ""
                    resultados.extend(
                        avaliar_e_formatar_registro(
                            titulo, resumo, autores_str, local, ano, link,
                            fonte_api=NOME_API, termos_query=termos_query,
                            profile=profile, score_minimo=settings.score_minimo,
                        )
                    )
                resilience.registrar_log("SUCESSO", NOME_API, q_sanitizada, resp.status_code, len(resultados), f"Brutos={len(items)}", time.time() - t0)
                return resultados
        resilience.registrar_log("AVISO", NOME_API, q_sanitizada, ultimo_status, 0, ultimo_texto, time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, q_sanitizada, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
