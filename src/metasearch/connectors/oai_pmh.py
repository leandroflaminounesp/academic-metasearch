from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.connectors.base import ConsultaFonte, RegistroBruto, ler_xml
from metasearch.loaders import DomainProfile, OaiEndpoint
from metasearch.resilience import ResilienceManager, descrever_excecao

_NS = {"oai": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}


def _mapear_registro(rec: Any, endpoint: OaiEndpoint) -> RegistroBruto:
    ids = [i.text for i in rec.findall(".//dc:identifier", _NS) if i.text]
    return RegistroBruto(
        titulo=rec.findtext(".//dc:title", "", _NS),
        resumo=rec.findtext(".//dc:description", "", _NS),
        autores="; ".join(c.text for c in rec.findall(".//dc:creator", _NS) if c.text),
        local=endpoint.codigo,
        ano=(rec.findtext(".//dc:date", "", _NS) or "")[:4],
        url=next((i for i in ids if i.startswith("http")), endpoint.url),
    )


def _coletar_um_endpoint_oai(
    endpoint: OaiEndpoint,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_globais: List[str],
) -> List[Dict[str, Any]]:
    """Colheita de um repositório: Identify (aborta cedo se falhar, E06) e ListRecords.

    Diferente das buscas por query, cada repositório é colhido uma única vez por execução; por isso não
    passa pelo Circuit Breaker nem pelo rate limit por API, apenas por uma pausa entre as duas etapas.
    """
    consulta = ConsultaFonte(
        nome_api=endpoint.codigo,
        query="OAI_PMH:ListRecords",
        settings=settings,
        resilience=resilience,
        profile=profile,
        termos_query=termos_globais,
    )
    delay_oai = settings.delays.get("oai", 1.0)
    try:
        resp_id = consulta.get(endpoint.url, params={"verb": "Identify"}, timeout=settings.timeout_oai)
        if resp_id.status_code != 200 or ("<Identify" not in resp_id.text and "<OAI-PMH" not in resp_id.text):
            consulta.registrar("AVISO", resp_id.status_code, 0, "Identify falhou", query="OAI_PMH:Identify")
            return []

        if delay_oai > 0:
            time.sleep(min(delay_oai, 1.0))

        resp = consulta.get(endpoint.url, params={"verb": "ListRecords", "metadataPrefix": "oai_dc"}, timeout=settings.timeout_oai)
        if resp.status_code == 200 and "<ListRecords" in resp.text:
            records = ler_xml(resp.text).findall(".//oai:record", _NS)
            min_score_oai = max(settings.score_minimo, 0.5) if termos_globais else settings.score_minimo
            for rec in records:
                consulta.adicionar(_mapear_registro(rec, endpoint), score_minimo=min_score_oai, fonte_api=f"OAI:{endpoint.codigo}")
            consulta.registrar_sucesso(200, f"XML={len(records)}")
    except Exception as exc:  # noqa: BLE001 - isola o repositório com falha; os demais seguem em paralelo
        consulta.registrar("AVISO", "TIMEOUT/ERR", 0, descrever_excecao(exc))
    return consulta.resultados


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
