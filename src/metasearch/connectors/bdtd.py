from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.vufind import consultar_vufind
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager

NOME_API = "22.BDTD_IBICT"


def consultar_bdtd_ibict(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    limit: int = 15,
) -> List[Dict[str, Any]]:
    return consultar_vufind(
        url="https://bdtd.ibict.br/vufind/api/v1/search",
        nome_api=NOME_API,
        nome_fonte="BDTD / IBICT",
        delay_key="bdtd",
        base_record_url="https://bdtd.ibict.br/vufind/Record",
        query=query,
        settings=settings,
        resilience=resilience,
        profile=profile,
        termos_query=termos_query,
        limit=limit,
    )
