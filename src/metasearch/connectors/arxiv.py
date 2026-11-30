from typing import Any, Dict, List
import time
import xml.etree.ElementTree as ET

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "09.ARXIV"


def consultar_arxiv(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    max_results: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("arxiv", 3.0))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://export.arxiv.org/api/query"
    q_livre = limpar_query_para_busca_livre(query) or query
    params = {"search_query": f"all:{q_livre}", "start": 0, "max_results": max_results}
    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            root = ET.fromstring(resp.text)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            entries = root.findall("atom:entry", ns)
            for entry in entries:
                titulo = (entry.findtext("atom:title", "", ns) or "").strip()
                resumo = (entry.findtext("atom:summary", "", ns) or "").strip()
                ano = (entry.findtext("atom:published", "", ns) or "")[:4]
                link = (entry.findtext("atom:id", "", ns) or "").strip()
                autores_str = "; ".join(
                    a.findtext("atom:name", "", ns) or ""
                    for a in entry.findall("atom:author", ns)
                    if a.findtext("atom:name", "", ns)
                )
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, "arXiv Preprint", ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(entries)}", time.time() - t0)
        else:
            resilience.registrar_log("ERRO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
