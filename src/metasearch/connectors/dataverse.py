from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager

NOME_API = "13.DATAVERSE"


def _mapear_item(item: Dict[str, Any]) -> RegistroBruto:
    autores = item.get("authors") or []
    return RegistroBruto(
        titulo=item.get("name") or "",
        resumo=item.get("description") or "",
        autores="; ".join(autores) if isinstance(autores, list) else str(autores),
        local="Harvard Dataverse",
        ano=(item.get("published_at") or "")[:4],
        url=item.get("url") or "",
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://dataverse.harvard.edu/api/search",
    delay_key="dataverse",
    delay_padrao=1.0,
    headers_extra={"Accept": "application/json"},
    extrair_itens=lambda dados: dados.get("data", {}).get("items", []),
    mapear_item=_mapear_item,
    nivel_falha_http="AVISO",
)


def consultar_dataverse(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    per_page: int = 15,
) -> List[Dict[str, Any]]:
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, {"q": query, "per_page": per_page})
