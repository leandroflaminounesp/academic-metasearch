from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "42.DATACITE"


def consultar_datacite(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    page_size: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("datacite", 0.5))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://api.datacite.org/dois"
    q_livre = limpar_query_para_busca_livre(query) or query
    params = {"query": q_livre, "page[size]": page_size}
    headers = {"User-Agent": settings.user_agent, "Accept": "application/vnd.api+json"}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            items = resp.json().get("data", [])
            for item in items:
                attrs = item.get("attributes", {})
                titles = attrs.get("titles") or []
                titulo = titles[0].get("title", "") if titles and isinstance(titles[0], dict) else ""
                descs = attrs.get("descriptions") or []
                resumo = descs[0].get("description", "") if descs and isinstance(descs[0], dict) else ""
                creators = attrs.get("creators") or []
                autores_str = "; ".join(c.get("name", "") for c in creators if isinstance(c, dict) and c.get("name"))
                local = attrs.get("publisher") or "DataCite"
                ano = attrs.get("publicationYear") or ""
                doi = item.get("id") or attrs.get("doi") or ""
                link = attrs.get("url") or (f"https://doi.org/{doi}" if doi else "")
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
