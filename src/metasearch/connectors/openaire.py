from typing import Any, Dict, List
import time

from metasearch.config import Settings
from metasearch.loaders import DomainProfile, limpar_query_para_busca_livre
from metasearch.resilience import ResilienceManager, requisicao_resiliente
from metasearch.scoring import avaliar_e_formatar_registro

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


def consultar_openaire(
    query: str,
    settings: Settings,
    resilience: ResilienceManager,
    profile: DomainProfile,
    termos_query: List[str],
    page_size: int = 15,
) -> List[Dict[str, Any]]:
    if not resilience.deve_executar_api(NOME_API):
        return []
    resilience.respeitar_rate_limit(NOME_API, settings.delays.get("openaire", 0.5))

    resultados: List[Dict[str, Any]] = []
    t0 = time.time()
    url = "https://api.openaire.eu/search/publications"
    query_livre = limpar_query_para_busca_livre(query) or query
    params = {"keywords": query_livre, "size": page_size, "format": "json"}
    headers = {"User-Agent": settings.user_agent, "Accept": "application/json"}

    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=settings.timeout_padrao)
        if resp.status_code == 200:
            payload = resp.json() or {}
            results_box = (payload.get("response") or {}).get("results") or {}
            results_list = results_box.get("result") or []
            if isinstance(results_list, dict):
                results_list = [results_list]

            for item in results_list:
                if not isinstance(item, dict):
                    continue
                entity = ((item.get("metadata") or {}).get("oaf:entity") or {}).get("oaf:result") or {}
                if not isinstance(entity, dict) or not entity:
                    continue

                tn = entity.get("title")
                if isinstance(tn, list) and tn:
                    titulo = _extrair_texto_oaf(tn[0])
                else:
                    titulo = _extrair_texto_oaf(tn)

                resumo = _extrair_texto_oaf(entity.get("description"))

                cn = entity.get("creator") or []
                if not isinstance(cn, list):
                    cn = [cn]
                autores_limpos = [_extrair_texto_oaf(c) for c in cn if c is not None]
                autores_str = "; ".join(a for a in autores_limpos if a)

                dt = entity.get("dateofacceptance") or {}
                if isinstance(dt, list):
                    dt = dt[0] if dt else {}
                ano = _extrair_texto_oaf(dt)[:4]

                children = (entity.get("children") or {}).get("instance") or []
                if isinstance(children, dict):
                    children = [children]
                link = ""
                for inst in children:
                    if not isinstance(inst, dict):
                        continue
                    webres = inst.get("webresource") or []
                    if isinstance(webres, dict):
                        webres = [webres]
                    for w in webres:
                        u = _extrair_texto_oaf(w.get("url")) if isinstance(w, dict) else ""
                        if u:
                            link = u
                            break
                    if link:
                        break

                resultados.extend(
                    avaliar_e_formatar_registro(
                        titulo, resumo, autores_str, "OpenAIRE Graph", ano, link,
                        fonte_api=NOME_API, termos_query=termos_query,
                        profile=profile, score_minimo=settings.score_minimo,
                    )
                )
            resilience.registrar_log("SUCESSO", NOME_API, query, resp.status_code, len(resultados), f"Brutos={len(results_list)}", time.time() - t0)
        else:
            resilience.registrar_log("AVISO", NOME_API, query, resp.status_code, 0, resp.text[:100], time.time() - t0)
    except Exception as exc:
        resilience.registrar_log("ERRO", NOME_API, query, "EXCECAO", 0, str(exc), time.time() - t0)
    return resultados
