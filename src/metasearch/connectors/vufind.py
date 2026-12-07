from typing import Any, Dict, List

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager

_CAMPOS = ["id", "title", "authors", "publicationDates", "urls", "summary", "institutions"]


def _autores_vufind(authors_dict: Any) -> str:
    autores_lista: List[str] = []
    if isinstance(authors_dict, dict):
        for role in ("primary", "secondary", "corporate"):
            role_data = authors_dict.get(role, {})
            if isinstance(role_data, dict):
                autores_lista.extend(list(role_data.keys()))
    return "; ".join(autores_lista)


def _link_vufind(rec: Dict[str, Any], base_record_url: str) -> str:
    urls = rec.get("urls") or []
    link = (
        urls[0].get("url", "")
        if (urls and isinstance(urls[0], dict))
        else (urls[0] if urls and isinstance(urls[0], str) else "")
    )
    if not link and rec.get("id"):
        link = f"{base_record_url.rstrip('/')}/{rec['id']}"
    return link


def consultar_vufind(
    url: str,
    nome_api: str,
    nome_fonte: str,
    delay_key: str,
    base_record_url: str,
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    limit: int = 15,
) -> List[Dict[str, Any]]:
    """Consulta genérica à API REST do VuFind (BDTD, Oasisbr, LA Referencia e BrCris)."""

    def mapear(rec: Dict[str, Any]) -> RegistroBruto:
        resumos = rec.get("summary") or []
        datas = rec.get("publicationDates") or []
        insts = rec.get("institutions") or []
        return RegistroBruto(
            titulo=rec.get("title") or "",
            resumo=" ".join(resumos) if isinstance(resumos, list) else str(resumos),
            autores=_autores_vufind(rec.get("authors", {})),
            local=f"{nome_fonte} ({insts[0]})" if insts else nome_fonte,
            ano=datas[0] if datas else "",
            url=_link_vufind(rec, base_record_url),
        )

    fonte = FonteRest(
        nome_api=nome_api,
        url=url,
        delay_key=delay_key,
        delay_padrao=1.0,
        extrair_itens=lambda dados: dados.get("records", []),
        mapear_item=mapear,
        exigir_json=True,
        nivel_falha_http="AVISO",
    )
    params = {"lookfor": query, "type": "AllFields", "limit": limit, "field[]": _CAMPOS}
    return consultar_fonte_rest(fonte, query, settings, resilience, profile, termos_query, params)
