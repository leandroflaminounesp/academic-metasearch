from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "25.HAL_SCIENCE"


def consultar_hal_ccsd(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    rows: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("hal", 0.5))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://api.hal.science/search/"
    params = {
        "q": query,
        "rows": rows,
        "fl": "title_s,authFullName_s,abstract_s,producedDateY_i,uri_s,journalTitle_s,docType_s",
        "wt": "json",
    }
    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            docs = resp.json().get("response", {}).get("docs", [])
            for doc in docs:
                titulos = doc.get("title_s") or []
                titulo = titulos[0] if titulos else ""
                resumos = doc.get("abstract_s") or []
                resumo = " ".join(resumos) if isinstance(resumos, list) else str(resumos)
                autores_str = "; ".join(doc.get("authFullName_s") or [])
                ano = doc.get("producedDateY_i") or ""
                link = doc.get("uri_s") or ""
                journal = doc.get("journalTitle_s") or f"HAL ({doc.get('docType_s', 'Archive')})"
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, journal, ano, link,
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
