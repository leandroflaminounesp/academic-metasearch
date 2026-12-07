from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager

NOME_API = "10.EUROPE_PMC"


def _mapear_item(item: Dict[str, Any]) -> RegistroBruto:
    doi = item.get("doi")
    pmid = item.get("pmid")
    return RegistroBruto(
        titulo=item.get("title") or "",
        resumo=item.get("abstractText") or "",
        autores=item.get("authorString") or "",
        local=item.get("journalTitle") or "Europe PMC",
        ano=item.get("pubYear") or "",
        url=f"https://doi.org/{doi}" if doi else (f"https://europepmc.org/article/MED/{pmid}" if pmid else ""),
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://www.ebi.ac.uk/europepmc/webservices/rest/search",
    delay_key="europe_pmc",
    delay_padrao=0.5,
    extrair_itens=lambda dados: dados.get("resultList", {}).get("result", []),
    mapear_item=_mapear_item,
)


def consultar_europe_pmc(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    page_size: int = 15,
) -> List[Dict[str, Any]]:
    q_livre = limpar_query_para_busca_livre(query) or query
    params = {"query": q_livre, "format": "json", "pageSize": page_size, "resultType": "core"}
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)
