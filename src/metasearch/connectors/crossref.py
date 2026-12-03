from typing import Any, Dict, List
import re
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "02.CROSSREF"


def consultar_crossref(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    rows: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("crossref", 0.25))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://api.crossref.org/works"
    query_livre = limpar_query_para_busca_livre(query) or query
    params: Dict[str, Any] = {"query.bibliographic": query_livre, "rows": rows}
    if settings.academic_email:
        params["mailto"] = settings.academic_email

    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            items = resp.json().get("message", {}).get("items", [])
            for item in items:
                titulos = item.get("title") or []
                titulo = titulos[0] if titulos else ""
                resumo = re.sub(r"<[^>]+>", " ", item.get("abstract") or "")
                cont_titles = item.get("container-title") or []
                local = cont_titles[0] if cont_titles else (item.get("publisher") or "Crossref")
                issued = (item.get("issued") or {}).get("date-parts") or [[None]]
                ano = issued[0][0] if issued and issued[0] else ""
                url_trab = item.get("URL") or (f"https://doi.org/{item['DOI']}" if "DOI" in item else "")
                autores_raw = item.get("author", [])
                autores_str = "; ".join(f"{a.get('given', '')} {a.get('family', '')}".strip() for a in autores_raw)
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, local, ano, url_trab,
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
