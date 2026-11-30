from typing import Callable, Dict
from metasearch.connectors.crossref import consultar_crossref
from metasearch.connectors.oasisbr import consultar_oasisbr_ibict
from metasearch.connectors.openalex import consultar_openalex
from metasearch.connectors.scielo import consultar_scielo
from metasearch.connectors.semantic_scholar import consultar_semantic_scholar

CONECTORES_DISPONIVEIS: Dict[str, Callable] = {
    "openalex": consultar_openalex,
    "crossref": consultar_crossref,
    "semantic_scholar": consultar_semantic_scholar,
    "scielo": consultar_scielo,
    "oasisbr": consultar_oasisbr_ibict,
}
