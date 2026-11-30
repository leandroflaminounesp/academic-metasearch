from typing import Any, Dict, List
import re
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "19.SCIELO"


def consultar_scielo(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    count: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays["scielo"])

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://search.scielo.org/"
    params = {"q": query, "lang": "pt", "count": count, "from": 1, "output": "json", "format": "summary"}
    headers = {"User-Agent": settings.user_agent, "Accept": "application/json"}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200 and "application/json" in resp.headers.get("Content-Type", "").lower():
            docs = resp.json().get("diaServerResponse", [{}])[0].get("response", {}).get("docs", [])
            for doc in docs:
                titulos = doc.get("ti") or []
                titulo = titulos[0] if isinstance(titulos, list) and titulos else str(titulos or "")
                resumos = doc.get("ab") or []
                resumo = " ".join(resumos) if isinstance(resumos, list) else str(resumos or "")
                autores_lista = doc.get("au") or []
                autores_str = "; ".join(autores_lista) if isinstance(autores_lista, list) else str(autores_lista)
                revistas = doc.get("ta") or doc.get("fo") or ["SciELO"]
                local = revistas[0] if isinstance(revistas, list) and revistas else str(revistas)
                ano = (doc.get("da") or "")[:4]
                pid = doc.get("id") or ""
                pid_clean = re.sub(r"^art-", "", pid).strip()
                pid_clean = re.sub(r"-[a-z]{2,3}$", "", pid_clean)
                link = f"https://www.scielo.br/j/scielo.php?script=sci_arttext&pid={pid_clean}" if pid_clean else ""
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, f"SciELO - {local}", ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(docs)}", time.time() - t0)
        else:
            resilience.registrar_log("AVISO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
