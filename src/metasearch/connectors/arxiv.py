from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest, ler_xml
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager

NOME_API = "09.ARXIV"
_NS = {"atom": "http://www.w3.org/2005/Atom"}


def _mapear_entrada(entry: Any) -> RegistroBruto:
    return RegistroBruto(
        titulo=(entry.findtext("atom:title", "", _NS) or "").strip(),
        resumo=(entry.findtext("atom:summary", "", _NS) or "").strip(),
        autores="; ".join(
            a.findtext("atom:name", "", _NS) or ""
            for a in entry.findall("atom:author", _NS)
            if a.findtext("atom:name", "", _NS)
        ),
        local="arXiv Preprint",
        ano=(entry.findtext("atom:published", "", _NS) or "")[:4],
        url=(entry.findtext("atom:id", "", _NS) or "").strip(),
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://export.arxiv.org/api/query",
    delay_key="arxiv",
    delay_padrao=3.0,
    ler_corpo=lambda resp: ler_xml(resp.text),
    extrair_itens=lambda raiz: raiz.findall("atom:entry", _NS),
    mapear_item=_mapear_entrada,
)


def consultar_arxiv(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    max_results: int = 15,
) -> List[Dict[str, Any]]:
    q_livre = limpar_query_para_busca_livre(query) or query
    params = {"search_query": f"all:{q_livre}", "start": 0, "max_results": max_results}
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)
