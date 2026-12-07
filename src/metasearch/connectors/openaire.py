from typing import Any, Dict, List, Optional

from metasearch.config import Settings
from metasearch.connectors.base import FonteRest, RegistroBruto, consultar_fonte_rest
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager

NOME_API = "07.OPENAIRE"


def _extrair_texto_oaf(campo: Any) -> str:
    if campo is None:
        return ""
    if isinstance(campo, list):
        partes = [_extrair_texto_oaf(x) for x in campo]
        return " ".join(p for p in partes if p)
    if isinstance(campo, dict):
        val = campo.get("$")
        return str(val).strip() if val is not None else ""
    return str(campo).strip()


def _como_lista(valor: Any) -> List[Any]:
    """O formato OAF devolve um objeto quando há um único elemento e uma lista quando há vários."""
    return [valor] if isinstance(valor, dict) else valor


def _extrair_resultados(payload: Any) -> List[Any]:
    results_box = ((payload or {}).get("response") or {}).get("results") or {}
    return _como_lista(results_box.get("result") or [])


def _primeiro_link(entity: Dict[str, Any]) -> str:
    for inst in _como_lista((entity.get("children") or {}).get("instance") or []):
        if not isinstance(inst, dict):
            continue
        for w in _como_lista(inst.get("webresource") or []):
            u = _extrair_texto_oaf(w.get("url")) if isinstance(w, dict) else ""
            if u:
                return u
    return ""


def _mapear_item(item: Any) -> Optional[RegistroBruto]:
    if not isinstance(item, dict):
        return None
    entity = ((item.get("metadata") or {}).get("oaf:entity") or {}).get("oaf:result") or {}
    if not isinstance(entity, dict) or not entity:
        return None

    tn = entity.get("title")
    titulo = _extrair_texto_oaf(tn[0]) if isinstance(tn, list) and tn else _extrair_texto_oaf(tn)

    cn = entity.get("creator") or []
    if not isinstance(cn, list):
        cn = [cn]
    autores_limpos = [_extrair_texto_oaf(c) for c in cn if c is not None]

    dt = entity.get("dateofacceptance") or {}
    if isinstance(dt, list):
        dt = dt[0] if dt else {}

    return RegistroBruto(
        titulo=titulo,
        resumo=_extrair_texto_oaf(entity.get("description")),
        autores="; ".join(a for a in autores_limpos if a),
        local="OpenAIRE Graph",
        ano=_extrair_texto_oaf(dt)[:4],
        url=_primeiro_link(entity),
    )


FONTE = FonteRest(
    nome_api=NOME_API,
    url="https://api.openaire.eu/search/publications",
    delay_key="openaire",
    delay_padrao=0.5,
    headers_extra={"Accept": "application/json"},
    extrair_itens=_extrair_resultados,
    mapear_item=_mapear_item,
    nivel_falha_http="AVISO",
)


def consultar_openaire(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    page_size: int = 15,
) -> List[Dict[str, Any]]:
    query_livre = limpar_query_para_busca_livre(query) or query
    params = {"keywords": query_livre, "size": page_size, "format": "json"}
    return consultar_fonte_rest(FONTE, query, settings, resilience, profile, termos_query, params)
