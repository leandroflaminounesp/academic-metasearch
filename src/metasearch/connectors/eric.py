from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "34.ERIC"


def consultar_eric(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    rows: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("eric", 0.5))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://api.ies.ed.gov/eric/"
    q_livre = limpar_query_para_busca_livre(query) or query
    params = {"search": q_livre, "format": "json", "rows": rows}
    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            docs = resp.json().get("response", {}).get("docs", [])
            for doc in docs:
                titulo = doc.get("title") or ""
                resumo = doc.get("description") or ""
                autores = doc.get("author") or []
                autores_str = "; ".join(autores) if isinstance(autores, list) else str(autores)
                local = doc.get("source") or "ERIC"
                ano = doc.get("publicationdateyear") or ""
                eric_id = doc.get("id") or ""
                link = doc.get("url") or (f"https://eric.ed.gov/?id={eric_id}" if eric_id else "")
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, local, ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(docs)}", time.time() - t0)
        else:
            resilience.registrar_log("ERRO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
