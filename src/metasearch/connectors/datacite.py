from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager

NOME_API = "42.DATACITE"


def _mapear_item(item: Dict[str, Any]) -> RegistroBruto:
    attrs = item.get("attributes", {})
    titles = attrs.get("titles") or []
    descs = attrs.get("descriptions") or []
    creators = attrs.get("creators") or []
    doi = item.get("id") or attrs.get("doi") or ""
    return RegistroBruto(
        titulo=titles[0].get("title", "") if titles and isinstance(titles[0], dict) else "",
        resumo=descs[0].get("description", "") if descs and isinstance(descs[0], dict) else "",
        autores="; ".join(c.get("name", "") for c in creators if isinstance(c, dict) and c.get("name")),
        local=attrs.get("publisher") or "DataCite",
        ano=attrs.get("publicationYear") or "",
        url=attrs.get("url") or (f"https://doi.org/{doi}" if doi else ""),
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://api.datacite.org/dois",
    delay_key="datacite",
    delay_padrao=0.5,
    headers_extra={"Accept": "application/vnd.api+json"},
    extrair_itens=lambda dados: dados.get("data", []),
    mapear_item=_mapear_item,
)


def consultar_datacite(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    page_size: int = 15,
) -> List[Dict[str, Any]]:
    q_livre = limpar_query_para_busca_livre(query) or query
    params = {"query": q_livre, "page[size]": page_size}
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)
