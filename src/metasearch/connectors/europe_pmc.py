from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "10.EUROPE_PMC"


def consultar_europe_pmc(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    page_size: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("europe_pmc", 0.5))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    q_livre = limpar_query_para_busca_livre(query) or query
    params = {"query": q_livre, "format": "json", "pageSize": page_size, "resultType": "core"}
    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            items = resp.json().get("resultList", {}).get("result", [])
            for item in items:
                titulo = item.get("title") or ""
                resumo = item.get("abstractText") or ""
                autores_str = item.get("authorString") or ""
                local = item.get("journalTitle") or "Europe PMC"
                ano = item.get("pubYear") or ""
                doi = item.get("doi")
                pmid = item.get("pmid")
                link = (
                    f"https://doi.org/{doi}"
                    if doi
                    else (f"https://europepmc.org/article/MED/{pmid}" if pmid else "")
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
