from typing import Any, Dict, List
import re

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager

NOME_API = "12.ZENODO"


def _mapear_item(h: Dict[str, Any]) -> RegistroBruto:
    meta = h.get("metadata", {})
    creators = meta.get("creators") or []
    return RegistroBruto(
        titulo=meta.get("title") or "",
        resumo=re.sub(r"<[^>]+>", " ", meta.get("description") or ""),
        autores="; ".join(c.get("name", "") for c in creators if c.get("name")),
        local="Zenodo",
        ano=(meta.get("publication_date") or "")[:4],
        url=(h.get("links") or {}).get("html") or h.get("doi_url") or "",
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://zenodo.org/api/records",
    delay_key="zenodo",
    delay_padrao=0.6,
    headers_extra={"Accept": "application/json"},
    extrair_itens=lambda dados: dados.get("hits", {}).get("hits", []),
    mapear_item=_mapear_item,
    nivel_falha_http="AVISO",
)


def consultar_zenodo(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    size: int = 15,
) -> List[Dict[str, Any]]:
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, {"q": query, "size": size})
