from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager

NOME_API = "25.HAL_SCIENCE"
_CAMPOS = "title_s,authFullName_s,abstract_s,producedDateY_i,uri_s,journalTitle_s,docType_s"


def _mapear_item(doc: Dict[str, Any]) -> RegistroBruto:
    titulos = doc.get("title_s") or []
    resumos = doc.get("abstract_s") or []
    return RegistroBruto(
        titulo=titulos[0] if titulos else "",
        resumo=" ".join(resumos) if isinstance(resumos, list) else str(resumos),
        autores="; ".join(doc.get("authFullName_s") or []),
        local=doc.get("journalTitle_s") or f"HAL ({doc.get('docType_s', 'Archive')})",
        ano=doc.get("producedDateY_i") or "",
        url=doc.get("uri_s") or "",
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://api.hal.science/search/",
    delay_key="hal",
    delay_padrao=0.5,
    extrair_itens=lambda dados: dados.get("response", {}).get("docs", []),
    mapear_item=_mapear_item,
)


def consultar_hal_ccsd(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    rows: int = 15,
) -> List[Dict[str, Any]]:
    params = {"q": query, "rows": rows, "fl": _CAMPOS, "wt": "json"}
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)
