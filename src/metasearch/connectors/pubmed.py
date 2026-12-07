from typing import Any, Dict, List, Optional
import re

from metasearch.config import Settings
from metasearch.connectors.base import ConsultaFonte, RegistroBruto, executar_consulta, ler_xml
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager

NOME_API = "32.PUBMED_NCBI"
_URL_SEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
_URL_FETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def _extrair_texto_xml(el: Optional[Any]) -> str:
    if el is None:
        return ""
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def _autores_artigo(art: Any) -> List[str]:
    autores: List[str] = []
    for aut in art.findall(".//Article/AuthorList/Author"):
        nome_col = _extrair_texto_xml(aut.find("CollectiveName"))
        if nome_col:
            autores.append(nome_col)
        else:
            completo = f"{_extrair_texto_xml(aut.find('ForeName'))} {_extrair_texto_xml(aut.find('LastName'))}".strip()
            if completo:
                autores.append(completo)
    return autores


def _mapear_artigo_xml(art: Any) -> RegistroBruto:
    pmid = _extrair_texto_xml(art.find(".//MedlineCitation/PMID"))
    resumo_partes = [_extrair_texto_xml(ab) for ab in art.findall(".//Article/Abstract/AbstractText")]
    return RegistroBruto(
        titulo=_extrair_texto_xml(art.find(".//Article/ArticleTitle")),
        resumo=" ".join(p for p in resumo_partes if p),
        autores="; ".join(_autores_artigo(art)),
        local=(
            _extrair_texto_xml(art.find(".//Article/Journal/Title"))
            or _extrair_texto_xml(art.find(".//Article/Journal/ISOAbbreviation"))
            or "PubMed / NCBI"
        ),
        ano=(
            _extrair_texto_xml(art.find(".//Article/Journal/JournalIssue/PubDate/Year"))
            or _extrair_texto_xml(art.find(".//Article/Journal/JournalIssue/PubDate/MedlineDate"))[:4]
        ),
        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "",
    )


def _mapear_resumo_json(pmid: str, item: Dict[str, Any]) -> RegistroBruto:
    autores = [a.get("name", "") for a in (item.get("authors") or []) if a.get("name")]
    return RegistroBruto(
        titulo=item.get("title") or "",
        resumo="",
        autores="; ".join(autores),
        local=item.get("source") or "PubMed / NCBI",
        ano=(item.get("pubdate") or "")[:4],
        url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
    )


def _detalhar_ids(consulta: ConsultaFonte, id_list: List[str]) -> None:
    """efetch dos PMIDs encontrados; aceita XML (padrão) ou JSON no formato do esummary."""
    params_fetch = {"db": "pubmed", "id": ",".join(id_list), "retmode": "xml"}
    if consulta.settings.academic_email:
        params_fetch["email"] = consulta.settings.academic_email
    resp_fetch = consulta.get(_URL_FETCH, params=params_fetch)
    if resp_fetch.status_code != 200:
        return
    texto_resp = getattr(resp_fetch, "text", None)
    if isinstance(texto_resp, str) and texto_resp.lstrip().startswith("<"):
        # efetch (retmode=xml): sem <PubmedArticle> (ex.: só livros) => zero artigos, sem erro
        for art in ler_xml(texto_resp).findall(".//PubmedArticle"):
            consulta.adicionar(_mapear_artigo_xml(art))
    else:
        result_dict = resp_fetch.json().get("result", {})
        for pmid in id_list:
            consulta.adicionar(_mapear_resumo_json(pmid, result_dict.get(pmid) or {}))


def consultar_pubmed(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    retmax: int = 15,
) -> List[Dict[str, Any]]:
    params_search: Dict[str, Any] = {
        "db": "pubmed",
        "term": limpar_query_para_busca_livre(query) or query,
        "retmode": "json",
        "retmax": retmax,
    }
    if settings.academic_email:
        params_search["email"] = settings.academic_email

    def corpo(consulta: ConsultaFonte) -> None:
        resp = consulta.get(_URL_SEARCH, params=params_search)
        if resp.status_code != 200:
            consulta.registrar_falha_http(resp, "AVISO")
            return
        id_list = resp.json().get("esearchresult", {}).get("idlist", [])
        if id_list:
            _detalhar_ids(consulta, id_list)
        consulta.registrar_sucesso(resp.status_code, f"PMIDs={len(id_list)}")

    return executar_consulta(
        NOME_API, query, settings, resilience, profile, termos_query, corpo, delay_key="pubmed", delay_padrao=0.4
    )
