from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "32.PUBMED_NCBI"


def consultar_pubmed(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    retmax: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("pubmed", 0.4))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url_search = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    url_summary = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    q_livre = limpar_query_para_busca_livre(query) or query
    params_search = {
        "db": "pubmed",
        "term": q_livre,
        "retmode": "json",
        "retmax": retmax,
    }
    if settings.academic_email:
        params_search["email"] = settings.academic_email

    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url_search, params=params_search, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            id_list = resp.json().get("esearchresult", {}).get("idlist", [])
            if id_list:
                params_sum = {
                    "db": "pubmed",
                    "id": ",".join(id_list),
                    "retmode": "json",
                }
                if settings.academic_email:
                    params_sum["email"] = settings.academic_email
                resp_sum = requisicao_resiliente(url_summary, params=params_sum, headers=headers, timeout=settings.timeout_padrao)
                if resp_sum.status_code == 200:
                    result_dict = resp_sum.json().get("result", {})
                    for pmid in id_list:
                        item = result_dict.get(pmid) or {}
                        titulo = item.get("title") or ""
                        autores = [a.get("name", "") for a in (item.get("authors") or []) if a.get("name")]
                        ano = (item.get("pubdate") or "")[:4]
                        local = item.get("source") or "PubMed / NCBI"
                        link = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
                        resultados.extend(
                            avaliar_e_formatar_registro(
                                titulo, "", "; ".join(autores), local, ano, link,
                                fonte_api=NOME_API, termos_query=termos_query,
                                profile=profile, score_minimo=settings.score_minimo,
                            )
                        )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"PMIDs={len(id_list)}", time.time() - t0)
        else:
            resilience.registrar_log("AVISO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
