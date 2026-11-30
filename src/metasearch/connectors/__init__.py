from typing import Callable, Dict, List, Optional

from metasearch.connectors.arxiv import consultar_arxiv
from metasearch.connectors.bdtd import consultar_bdtd_ibict
from metasearch.connectors.brcris import consultar_brcris_ibict
from metasearch.connectors.core import consultar_core_api
from metasearch.connectors.crossref import consultar_crossref
from metasearch.connectors.datacite import consultar_datacite
from metasearch.connectors.dataverse import consultar_dataverse
from metasearch.connectors.doaj import consultar_doaj
from metasearch.connectors.eric import consultar_eric
from metasearch.connectors.europe_pmc import consultar_europe_pmc
from metasearch.connectors.hal import consultar_hal_ccsd
from metasearch.connectors.la_referencia import consultar_la_referencia
from metasearch.connectors.oasisbr import consultar_oasisbr_ibict
from metasearch.connectors.openaire import consultar_openaire
from metasearch.connectors.openalex import consultar_openalex
from metasearch.connectors.pubmed import consultar_pubmed
from metasearch.connectors.scielo import consultar_scielo
from metasearch.connectors.semantic_scholar import consultar_semantic_scholar
from metasearch.connectors.zenodo import consultar_zenodo

CONECTORES_DISPONIVEIS: Dict[str, Callable] = {
    # TIER 1: 100% Gratuitas e Abertas (Zero Chaves / Zero Cadastro)
    "openalex": consultar_openalex,
    "crossref": consultar_crossref,
    "doaj": consultar_doaj,
    "openaire": consultar_openaire,
    "zenodo": consultar_zenodo,
    "dataverse": consultar_dataverse,
    "oasisbr": consultar_oasisbr_ibict,
    "bdtd": consultar_bdtd_ibict,
    "brcris": consultar_brcris_ibict,
    "la_referencia": consultar_la_referencia,
    "pubmed": consultar_pubmed,
    "europe_pmc": consultar_europe_pmc,
    "eric": consultar_eric,
    "arxiv": consultar_arxiv,
    "hal": consultar_hal_ccsd,
    "datacite": consultar_datacite,
    "scielo": consultar_scielo,
    # TIER 2: Gratuitas com Cadastro / Chave Opcional no .env
    "semantic_scholar": consultar_semantic_scholar,
    "core": consultar_core_api,
}

BLOCOS_CONECTORES: Dict[str, List[str]] = {
    "geral": [
        "openalex", "crossref", "doaj", "openaire", "zenodo", "dataverse",
        "la_referencia", "bdtd", "oasisbr",
    ],
    "brasil": [
        "bdtd", "oasisbr", "brcris", "la_referencia", "scielo",
    ],
    "saude": [
        "pubmed", "europe_pmc", "openalex", "doaj",
    ],
    "educacao": [
        "eric", "openalex", "doaj", "bdtd", "oasisbr",
    ],
    "exatas": [
        "arxiv", "hal", "datacite", "openalex",
    ],
    "chaves": [
        "semantic_scholar", "core",
    ],
    "todos": list(CONECTORES_DISPONIVEIS.keys()),
}


def resolver_conectores(apis_selecionadas: Optional[List[str]] = None, bloco: str = "geral") -> List[str]:
    if apis_selecionadas:
        return [a for a in apis_selecionadas if a in CONECTORES_DISPONIVEIS]
    return list(BLOCOS_CONECTORES.get(bloco, BLOCOS_CONECTORES["geral"]))
