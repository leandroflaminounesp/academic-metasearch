from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

NOME_API = "21.OASISBR_IBICT"


def consultar_oasisbr_ibict(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    limit: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays["oasisbr"])

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://oasisbr.ibict.br/vufind/api/v1/search"
    params = {
        "lookfor": query,
        "type": "AllFields",
        "limit": limit,
        "field[]": ["id", "title", "authors", "publicationDates", "urls", "summary"],
    }
    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200 and "application/json" in resp.headers.get("Content-Type", "").lower():
            records = resp.json().get("records", [])
            for rec in records:
                titulo = rec.get("title") or ""
                resumos = rec.get("summary") or []
                resumo = " ".join(resumos) if isinstance(resumos, list) else str(resumos)
                authors_dict = rec.get("authors", {})
                autores_lista: List[str] = []
                if isinstance(authors_dict, dict):
                    for role in ("primary", "secondary"):
                        role_data = authors_dict.get(role, {})
                        if isinstance(role_data, dict):
                            autores_lista.extend(list(role_data.keys()))
                autores_str = "; ".join(autores_lista)
                datas = rec.get("publicationDates") or []
                ano = datas[0] if datas else ""
                urls = rec.get("urls") or []
                link = (
                    urls[0].get("url", "")
                    if (urls and isinstance(urls[0], dict))
                    else (urls[0] if urls and isinstance(urls[0], str) else "")
                )
                if not link and rec.get("id"):
                    link = f"https://oasisbr.ibict.br/vufind/Record/{rec['id']}"
                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, "Oasisbr / IBICT", ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(records)}", time.time() - t0)
        else:
            resilience.registrar_log("AVISO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
