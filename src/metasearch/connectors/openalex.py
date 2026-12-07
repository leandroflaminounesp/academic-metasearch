from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager
from metasearch.scoring import reconstruir_resumo_openalex

NOME_API = "01.OPENALEX"


def _mapear_item(item: Dict[str, Any]) -> RegistroBruto:
    local_primario = item.get("primary_location") or {}
    landing = item.get("doi") or local_primario.get("landing_page_url") or item.get("id") or ""
    autores = [(a.get("author") or {}).get("display_name", "") for a in item.get("authorships", [])]
    return RegistroBruto(
        titulo=item.get("title") or "",
        resumo=reconstruir_resumo_openalex(item.get("abstract_inverted_index") or {}),
        autores="; ".join(a for a in autores if a),
        local=(local_primario.get("source") or {}).get("display_name") or "OpenAlex",
        ano=item.get("publication_year") or "",
        url=landing,
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://api.openalex.org/works",
    delay_key="openalex",
    delay_padrao=0.15,
    extrair_itens=lambda dados: dados.get("results", []),
    mapear_item=_mapear_item,
)


def consultar_openalex(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    per_page: int = 25,
) -> List[Dict[str, Any]]:
    params: Dict[str, Any] = {"search": query, "per-page": per_page}
    if settings.academic_email:
        params["mailto"] = settings.academic_email
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)
