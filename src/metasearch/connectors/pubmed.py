from typing import Any, Dict, List, Optional
import re
import time
import xml.etree.ElementTree as ET

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "32.PUBMED_NCBI"


def _extrair_texto_xml(el: Optional[ET.Element]) -> str:
    if el is None:
        return ""
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def consultar_pubmed(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    retmax: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("pubmed", 0.4))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url_search = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    url_fetch = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
    q_livre = limpar_query_para_busca_livre(query) or query
    params_search = {
        "db": "pubmed",
        "term": q_livre,
        "retmode": "json",
        "retmax": retmax,
    }
    if settings.academic_email:
        params_search["email"] = settings.academic_email

    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url_search, params=params_search, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            id_list = resp.json().get("esearchresult", {}).get("idlist", [])
            if id_list:
                params_fetch = {
                    "db": "pubmed",
                    "id": ",".join(id_list),
                    "retmode": "xml",
                }
                if settings.academic_email:
                    params_fetch["email"] = settings.academic_email
                resp_fetch = requisicao_resiliente(url_fetch, params=params_fetch, headers=headers, timeout=settings.timeout_padrao)
                if resp_fetch.status_code == 200:
                    texto_resp = getattr(resp_fetch, "text", None)
                    if isinstance(texto_resp, str) and "<PubmedArticle" in texto_resp:
                        root = ET.fromstring(texto_resp)
                        for art in root.findall(".//PubmedArticle"):
                            pmid = _extrair_texto_xml(art.find(".//MedlineCitation/PMID"))
                            titulo = _extrair_texto_xml(art.find(".//Article/ArticleTitle"))
                            resumo_partes = [
                                _extrair_texto_xml(ab)
                                for ab in art.findall(".//Article/Abstract/AbstractText")
                            ]
                            resumo = " ".join(p for p in resumo_partes if p)
                            autores: List[str] = []
                            for aut in art.findall(".//Article/AuthorList/Author"):
                                nome_col = _extrair_texto_xml(aut.find("CollectiveName"))
                                if nome_col:
                                    autores.append(nome_col)
                                else:
                                    fore = _extrair_texto_xml(aut.find("ForeName"))
                                    last = _extrair_texto_xml(aut.find("LastName"))
                                    completo = f"{fore} {last}".strip()
                                    if completo:
                                        autores.append(completo)
                            local = (
                                _extrair_texto_xml(art.find(".//Article/Journal/Title"))
                                or _extrair_texto_xml(art.find(".//Article/Journal/ISOAbbreviation"))
                                or "PubMed / NCBI"
                            )
                            ano = (
                                _extrair_texto_xml(art.find(".//Article/Journal/JournalIssue/PubDate/Year"))
                                or _extrair_texto_xml(art.find(".//Article/Journal/JournalIssue/PubDate/MedlineDate"))[:4]
                            )
                            link = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else ""
                            resultados.extend(
                                avaliar_e_formatar_registro(
                                    titulo, resumo, "; ".join(autores), local, ano, link,
                                    fonte_api=NOME_API, termos_query=termos_query,
                                    profile=profile, score_minimo=settings.score_minimo,
                                )
                            )
                    else:
                        result_dict = resp_fetch.json().get("result", {})
                        for pmid in id_list:
                            item = result_dict.get(pmid) or {}
                            titulo = item.get("title") or ""
                            autores = [a.get("name", "") for a in (item.get("authors") or []) if a.get("name")]
                            ano = (item.get("pubdate") or "")[:4]
                            local = item.get("source") or "PubMed / NCBI"
                            link = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
                            resultados.extend(
                                avaliar_e_formatar_registro(
                                    titulo, "", "; ".join(autores), local, ano, link,
                                    fonte_api=NOME_API, termos_query=termos_query,
                                    profile=profile, score_minimo=settings.score_minimo,
                                )
                            )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"PMIDs={len(id_list)}", time.time() - t0)
        else:
            resilience.registrar_log("AVISO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
