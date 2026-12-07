from typing import Any, Dict, List
import re

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager

NOME_API = "02.CROSSREF"


def _mapear_item(item: Dict[str, Any]) -> RegistroBruto:
    titulos = item.get("title") or []
    cont_titles = item.get("container-title") or []
    issued = (item.get("issued") or {}).get("date-parts") or [[None]]
    autores_raw = item.get("author", [])
    return RegistroBruto(
        titulo=titulos[0] if titulos else "",
        resumo=re.sub(r"<[^>]+>", " ", item.get("abstract") or ""),
        autores="; ".join(f"{a.get('given', '')} {a.get('family', '')}".strip() for a in autores_raw),
        local=cont_titles[0] if cont_titles else (item.get("publisher") or "Crossref"),
        ano=issued[0][0] if issued and issued[0] else "",
        url=item.get("URL") or (f"https://doi.org/{item['DOI']}" if "DOI" in item else ""),
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://api.crossref.org/works",
    delay_key="crossref",
    delay_padrao=0.25,
    extrair_itens=lambda dados: dados.get("message", {}).get("items", []),
    mapear_item=_mapear_item,
)


def consultar_crossref(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    rows: int = 15,
) -> List[Dict[str, Any]]:
    query_livre = limpar_query_para_busca_livre(query) or query
    params: Dict[str, Any] = {"query.bibliographic": query_livre, "rows": rows}
    if settings.academic_email:
        params["mailto"] = settings.academic_email
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)
