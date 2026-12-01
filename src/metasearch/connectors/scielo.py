from typing import Any, Dict, List
import re
import time
import xml.etree.ElementTree as ET

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "19.SCIELO"


def _fallback_scielo_oai(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    t0: float,
) -> List[Dict[str, Any]]:
    if resilience.scielo_oai_ja_coletado:
        return []
    resilience.scielo_oai_ja_coletado = True
    url_oai = "https://www.scielo.br/oai/scielo-oai.php"
    try:
        resp_oai = requisicao_resiliente(
            url_oai,
            params={"verb": "ListRecords", "metadataPrefix": "oai_dc"},
            headers={"User-Agent": settings.user_agent},
            timeout=settings.timeout_oai,
        )
        if resp_oai.status_code == 200 and "<ListRecords" in resp_oai.text:
            ns = {"oai": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}
            root = ET.fromstring(resp_oai.text)
            records = root.findall(".//oai:record", ns)
            resultados: List[Dict[str, Any]] = []
            min_score = max(settings.score_minimo, 0.5) if termos_query else settings.score_minimo
            for rec in records:
                titulo = rec.findtext(".//dc:title", "", ns)
                resumo = rec.findtext(".//dc:description", "", ns)
                autores = [c.text for c in rec.findall(".//dc:creator", ns) if c.text]
                ano = (rec.findtext(".//dc:date", "", ns) or "")[:4]
                ids = [i.text for i in rec.findall(".//dc:identifier", ns) if i.text]
                link = next((i for i in ids if i.startswith("http")), url_oai)
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, "; ".join(autores), "SciELO (OAI-PMH)", ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=min_score,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, 200, len(resultados), f"OAI_FALLBACK | XML={len(records)}", time.time() - t0)
            return resultados
    except Exception:
        pass
    return []


def consultar_scielo(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    count: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("scielo", 1.5))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://search.scielo.org/"
    params = {"q": query, "lang": "pt", "count": count, "from": 1, "output": "json", "format": "summary"}
    headers = {"User-Agent": settings.user_agent, "Accept": "application/json"}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200 and "application/json" in resp.headers.get("Content-Type", "").lower():
            docs = resp.json().get("diaServerResponse", [{}])[0].get("response", {}).get("docs", [])
            for doc in docs:
                titulos = doc.get("ti") or []
                titulo = titulos[0] if isinstance(titulos, list) and titulos else str(titulos or "")
                resumos = doc.get("ab") or []
                resumo = " ".join(resumos) if isinstance(resumos, list) else str(resumos or "")
                autores_lista = doc.get("au") or []
                autores_str = "; ".join(autores_lista) if isinstance(autores_lista, list) else str(autores_lista)
                revistas = doc.get("ta") or doc.get("fo") or ["SciELO"]
                local = revistas[0] if isinstance(revistas, list) and revistas else str(revistas)
                ano = (doc.get("da") or "")[:4]
                ur_list = doc.get("ur") or []
                link_direto = (
                    next((u for u in ur_list if isinstance(u, str) and u.startswith("http")), "")
                    if isinstance(ur_list, list)
                    else ""
                )
                pid = doc.get("id") or ""
                pid_clean = re.sub(r"^art-", "", pid).strip()
                pid_clean = re.sub(r"-[a-z]{2,3}$", "", pid_clean)
                if link_direto:
                    link = link_direto
                elif pid_clean:
                    link = f"https://www.scielo.br/scielo.php?script=sci_arttext&pid={pid_clean}"
                elif doc.get("doi"):
                    link = f"https://doi.org/{doc['doi']}"
                else:
                    link = ""
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, f"SciELO - {local}", ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(docs)}", time.time() - t0)
        else:
            res_oai = _fallback_scielo_oai(query, settings, resilience, profile, termos_query, t0)
            if res_oai:
                return res_oai
            resilience.registrar_log("AVISO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
