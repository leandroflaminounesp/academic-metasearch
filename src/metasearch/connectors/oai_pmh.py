from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List
import time
import xml.etree.ElementTree as ET

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, OaiEndpoint
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro


def _coletar_um_endpoint_oai(
    endpoint: OaiEndpoint,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_globais: List[str],
) -> List[Dict[str, Any]]:
    resultados: List[Dict[str, Any]] = []
    ns = {"oai": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}
    t0 = time.time()
    delay_oai = settings.delays.get("oai", 1.0)
    try:
        resp_id = requisicao_resiliente(
            endpoint.url,
            params={"verb": "Identify"},
            headers={"User-Agent": settings.user_agent},
            timeout=settings.timeout_oai,
        )
        if resp_id.status_code != 200 or ("<Identify" not in resp_id.text and "<OAI-PMH" not in resp_id.text):
            resilience.registrar_log("AVISO", endpoint.codigo, "OAI_PMH:Identify", resp_id.status_code, 0, "Identify falhou", time.time() - t0)
            return []

        if delay_oai > 0:
            time.sleep(min(delay_oai, 1.0))

        resp = requisicao_resiliente(
            endpoint.url,
            params={"verb": "ListRecords", "metadataPrefix": "oai_dc"},
            headers={"User-Agent": settings.user_agent},
            timeout=settings.timeout_oai,
        )
        if resp.status_code == 200 and "<ListRecords" in resp.text:
            root = ET.fromstring(resp.text)
            records = root.findall(".//oai:record", ns)
            for rec in records:
                titulo = rec.findtext(".//dc:title", "", ns)
                resumo = rec.findtext(".//dc:description", "", ns)
                autores = [c.text for c in rec.findall(".//dc:creator", ns) if c.text]
                autores_str = "; ".join(autores)
                ano = (rec.findtext(".//dc:date", "", ns) or "")[:4]
                ids = [i.text for i in rec.findall(".//dc:identifier", ns) if i.text]
                link = next((i for i in ids if i.startswith("http")), endpoint.url)
                min_score_oai = max(settings.score_minimo, 0.5) if termos_globais else settings.score_minimo
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, endpoint.codigo, ano, link,
                        fonte_api=f"OAI:{endpoint.codigo}", termos_query=termos_globais,
                        profile=profile, score_minimo=min_score_oai,
                    )
                )
            resilience.registrar_log("SUCESSO", endpoint.codigo, "OAI_PMH:ListRecords", 200, len(resultados), f"XML={len(records)}", time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("AVISO", endpoint.codigo, "OAI_PMH:ListRecords", "TIMEOUT/ERR", 0, str(exc), time.time() - t0)
    return resultados


def coletar_lote_oai_pmh_paralelo(
    endpoints: List[OaiEndpoint],
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_globais: List[str],
) -> List[Dict[str, Any]]:
    if not endpoints:
        return []
    resultados_totais: List[Dict[str, Any]] = []
    workers = min(len(endpoints), settings.max_workers, 4)
    with ThreadPoolExecutor(max_workers=max(workers, 1)) as pool:
        futs = [
            pool.submit(_coletar_um_endpoint_oai, ep, settings, resilience, profile, termos_globais)
            for ep in endpoints
        ]
        for fut in as_completed(futs):
            res = fut.result()
            if res:
                resultados_totais.extend(res)
    return resultados_totais
