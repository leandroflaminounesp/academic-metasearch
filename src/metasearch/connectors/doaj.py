from typing import Any, Dict, List
import urllib.parse

from metasearch.config import Settings
from metasearch.connectors.base import ConsultaFonte, RegistroBruto, executar_consulta, resposta_e_json
from metasearch.loaders import DomainProfile, simplificar_query_doaj
from metasearch.resilience import ResilienceManager

NOME_API = "14.DOAJ"
# A API do DOAJ muda de versão com frequência: tenta da mais nova para a mais antiga
_ROTAS = (
    "https://doaj.org/api/v3/search/articles/{q}",
    "https://doaj.org/api/v2/search/articles/{q}",
    "https://doaj.org/api/search/articles/{q}",
)


def _mapear_item(item: Dict[str, Any]) -> RegistroBruto:
    bib = item.get("bibjson", {})
    links = bib.get("link") or []
    return RegistroBruto(
        titulo=bib.get("title") or "",
        resumo=bib.get("abstract") or "",
        autores="; ".join(a.get("name", "") for a in (bib.get("author") or []) if a.get("name")),
        local=(bib.get("journal") or {}).get("title") or "DOAJ",
        ano=bib.get("year") or "",
        url=links[0].get("url", "") if links and isinstance(links[0], dict) else "",
    )


def consultar_doaj(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    page_size: int = 15,
) -> List[Dict[str, Any]]:
    q_sanitizada = simplificar_query_doaj(query, max_termos=4)
    q_encoded = urllib.parse.quote(q_sanitizada, safe="")

    def corpo(consulta: ConsultaFonte) -> None:
        ultimo_status: Any = "ERR"
        ultimo_texto = ""
        for rota in _ROTAS:
            resp = consulta.get(rota.format(q=q_encoded), params={"pageSize": page_size}, headers_extra={"Accept": "application/json"})
            ultimo_status = resp.status_code
            ultimo_texto = resp.text[:100]
            if resp.status_code == 200 and resposta_e_json(resp):
                items = resp.json().get("results", [])
                for item in items:
                    consulta.adicionar(_mapear_item(item))
                consulta.registrar_sucesso(resp.status_code, f"Brutos={len(items)}")
                return
        consulta.registrar("AVISO", ultimo_status, 0, ultimo_texto)

    return executar_consulta(
        NOME_API, query, settings, resilience, profile, termos_query, corpo,
        delay_key="doaj", delay_padrao=0.8, query_log=q_sanitizada,
    )
