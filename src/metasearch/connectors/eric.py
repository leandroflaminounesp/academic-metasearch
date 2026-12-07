from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager

NOME_API = "34.ERIC"


def _mapear_item(doc: Dict[str, Any]) -> RegistroBruto:
    autores = doc.get("author") or []
    eric_id = doc.get("id") or ""
    return RegistroBruto(
        titulo=doc.get("title") or "",
        resumo=doc.get("description") or "",
        autores="; ".join(autores) if isinstance(autores, list) else str(autores),
        local=doc.get("source") or "ERIC",
        ano=doc.get("publicationdateyear") or "",
        url=doc.get("url") or (f"https://eric.ed.gov/?id={eric_id}" if eric_id else ""),
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://api.ies.ed.gov/eric/",
    delay_key="eric",
    delay_padrao=0.5,
    extrair_itens=lambda dados: dados.get("response", {}).get("docs", []),
    mapear_item=_mapear_item,
)


def consultar_eric(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    rows: int = 15,
) -> List[Dict[str, Any]]:
    q_livre = limpar_query_para_busca_livre(query) or query
    params = {"search": q_livre, "format": "json", "rows": rows}
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)
