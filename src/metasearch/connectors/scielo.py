from typing import Any, Dict, List
import re

from metasearch.config import Settings
from metasearch.connectors.base import ConsultaFonte, RegistroBruto, executar_consulta, ler_xml, resposta_e_json
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, descrever_excecao

NOME_API = "19.SCIELO"
_URL_BUSCA = "https://search.scielo.org/"
_URL_OAI = "https://www.scielo.br/oai/scielo-oai.php"
_NS_OAI = {"oai": "http://www.openarchives.org/OAI/2.0/", "dc": "http://purl.org/dc/elements/1.1/"}


def _link_scielo(doc: Dict[str, Any]) -> str:
    ur_list = doc.get("ur") or []
    link_direto = (
        next((u for u in ur_list if isinstance(u, str) and u.startswith("http")), "")
        if isinstance(ur_list, list)
        else ""
    )
    pid_clean = re.sub(r"^art-", "", doc.get("id") or "").strip()
    pid_clean = re.sub(r"-[a-z]{2,3}$", "", pid_clean)
    if link_direto:
        return link_direto
    if pid_clean:
        return f"https://www.scielo.br/scielo.php?script=sci_arttext&pid={pid_clean}"
    if doc.get("doi"):
        return f"https://doi.org/{doc['doi']}"
    return ""


def _mapear_doc(doc: Dict[str, Any]) -> RegistroBruto:
    titulos = doc.get("ti") or []
    resumos = doc.get("ab") or []
    autores_lista = doc.get("au") or []
    revistas = doc.get("ta") or doc.get("fo") or ["SciELO"]
    local = revistas[0] if isinstance(revistas, list) and revistas else str(revistas)
    return RegistroBruto(
        titulo=titulos[0] if isinstance(titulos, list) and titulos else str(titulos or ""),
        resumo=" ".join(resumos) if isinstance(resumos, list) else str(resumos or ""),
        autores="; ".join(autores_lista) if isinstance(autores_lista, list) else str(autores_lista),
        local=f"SciELO - {local}",
        ano=(doc.get("da") or "")[:4],
        url=_link_scielo(doc),
    )


def _mapear_registro_oai(rec: Any) -> RegistroBruto:
    ids = [i.text for i in rec.findall(".//dc:identifier", _NS_OAI) if i.text]
    return RegistroBruto(
        titulo=rec.findtext(".//dc:title", "", _NS_OAI),
        resumo=rec.findtext(".//dc:description", "", _NS_OAI),
        autores="; ".join(c.text for c in rec.findall(".//dc:creator", _NS_OAI) if c.text),
        local="SciELO (OAI-PMH)",
        ano=(rec.findtext(".//dc:date", "", _NS_OAI) or "")[:4],
        url=next((i for i in ids if i.startswith("http")), _URL_OAI),
    )


def _fallback_scielo_oai(consulta: ConsultaFonte) -> bool:
    """Coleta OAI-PMH do SciELO (uma vez por execução) quando a busca devolve HTML. True se aprovou registros."""
    resilience = consulta.resilience
    if resilience.scielo_oai_ja_coletado:
        return False
    resilience.scielo_oai_ja_coletado = True
    try:
        resp_oai = consulta.get(
            _URL_OAI, params={"verb": "ListRecords", "metadataPrefix": "oai_dc"}, timeout=consulta.settings.timeout_oai
        )
        if resp_oai.status_code == 200 and "<ListRecords" in resp_oai.text:
            records = ler_xml(resp_oai.text).findall(".//oai:record", _NS_OAI)
            settings = consulta.settings
            min_score = max(settings.score_minimo, 0.5) if consulta.termos_query else settings.score_minimo
            for rec in records:
                consulta.adicionar(_mapear_registro_oai(rec), score_minimo=min_score)
            consulta.registrar_sucesso(200, f"OAI_FALLBACK | XML={len(records)}")
            return bool(consulta.resultados)
    except Exception as exc:  # noqa: BLE001 - fallback opcional: registra e devolve o controle ao fluxo principal
        consulta.registrar("AVISO", "OAI_FALLBACK", 0, descrever_excecao(exc))
    return False


def consultar_scielo(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    count: int = 15,
) -> List[Dict[str, Any]]:
    params = {"q": query, "lang": "pt", "count": count, "from": 1, "output": "json", "format": "summary"}

    def corpo(consulta: ConsultaFonte) -> None:
        resp = consulta.get(_URL_BUSCA, params=params, headers_extra={"Accept": "application/json"})
        if resp.status_code == 200 and resposta_e_json(resp):
            docs = resp.json().get("diaServerResponse", [{}])[0].get("response", {}).get("docs", [])
            for doc in docs:
                consulta.adicionar(_mapear_doc(doc))
            consulta.registrar_sucesso(resp.status_code, f"Brutos={len(docs)}")
        elif not _fallback_scielo_oai(consulta):
            consulta.registrar_falha_http(resp, "AVISO")

    return executar_consulta(
        NOME_API, query, settings, resilience, profile, termos_query, corpo, delay_key="scielo", delay_padrao=1.5
    )
