from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import re

from metasearch.loaders import (
    QueryItem,
    _remover_clausulas_not,
    extrair_termos_de_query,
    limpar_query_para_busca_livre,
    simplificar_query_doaj,
)


@dataclass(frozen=True)
class IndexerSpec:
    codigo: str
    max_chars: int
    max_blocos: int
    tipo: str          # 'booleana_completa' | 'booleana_sem_simbolos' | 'compacta_url' | 'booleana_simples' | 'livre'
    escopo_idioma: str  # 'multi' | 'en' | 'pt_latam'


INDEXER_SPECS: Dict[str, IndexerSpec] = {
    "doaj": IndexerSpec("doaj", 120, 4, "compacta_url", "en"),
    "pubmed": IndexerSpec("pubmed", 150, 3, "livre", "en"),
    "arxiv": IndexerSpec("arxiv", 150, 3, "livre", "en"),
    "eric": IndexerSpec("eric", 160, 3, "livre", "en"),
    "crossref": IndexerSpec("crossref", 180, 4, "livre", "en"),
    "openaire": IndexerSpec("openaire", 180, 4, "livre", "multi"),
    "europe_pmc": IndexerSpec("europe_pmc", 180, 4, "livre", "en"),
    "datacite": IndexerSpec("datacite", 180, 4, "livre", "en"),
    "scielo": IndexerSpec("scielo", 180, 4, "booleana_simples", "pt_latam"),
    "zenodo": IndexerSpec("zenodo", 200, 5, "booleana_sem_simbolos", "multi"),
    "dataverse": IndexerSpec("dataverse", 200, 4, "booleana_simples", "en"),
    "bdtd": IndexerSpec("bdtd", 200, 4, "booleana_simples", "pt_latam"),
    "oasisbr": IndexerSpec("oasisbr", 200, 4, "booleana_simples", "pt_latam"),
    "brcris": IndexerSpec("brcris", 200, 4, "booleana_simples", "pt_latam"),
    "la_referencia": IndexerSpec("la_referencia", 200, 4, "booleana_simples", "pt_latam"),
    "hal": IndexerSpec("hal", 220, 6, "booleana_completa", "multi"),
    "openalex": IndexerSpec("openalex", 250, 6, "booleana_completa", "multi"),
}


def _reduzir_grupos_and(query_pos: str, max_blocos: int, max_termos_por_grupo: int = 1) -> str:
    grupos = [g.strip() for g in re.split(r"\bAND\b", query_pos) if g.strip()][:max_blocos]
    partes: List[str] = []
    for g in grupos:
        termos_g = extrair_termos_de_query(g)[:max_termos_por_grupo]
        for t in termos_g:
            partes.append(f'"{t}"' if " " in t else t)
    return " ".join(partes).strip()


def adaptar_query_para_indexer(query: str, api_nome: str) -> Tuple[str, str, str]:
    """
    Adapta a query booleana para as regras e limites específicos de cada indexador.
    Retorna: (query_adaptada, status ['OK'|'ADAPTADA'|'ALERTA'], motivo_ou_sugestao).
    """
    spec = INDEXER_SPECS.get(api_nome)
    if spec is None:
        return query, "OK", "Sem restrição específica."

    q_limpa_esp = re.sub(r"\s+", " ", query).strip()
    q_pos = _remover_clausulas_not(q_limpa_esp).strip()
    tem_not = bool(re.search(r"\bNOT\b", q_limpa_esp, flags=re.IGNORECASE))
    grupos_and = [g.strip() for g in re.split(r"\bAND\b", q_pos) if g.strip()]
    qtd_grupos = len(grupos_and)

    if spec.tipo == "booleana_completa":
        if len(q_limpa_esp) > spec.max_chars or qtd_grupos > spec.max_blocos:
            return (
                q_limpa_esp,
                "ALERTA",
                f"Excede teto ({len(q_limpa_esp)}/{spec.max_chars} chars ou {qtd_grupos}/{spec.max_blocos} blocos); considere reduzir.",
            )
        return q_limpa_esp, "OK", "Query booleana completa compatível."

    if spec.tipo == "booleana_sem_simbolos":
        q_zen = re.sub(r"[:/\\]+", " ", q_limpa_esp)
        q_zen = re.sub(r"\s+", " ", q_zen).strip()
        if len(q_zen) > spec.max_chars or qtd_grupos > spec.max_blocos:
            return (
                q_zen,
                "ALERTA",
                f"Excede limite ({len(q_zen)}/{spec.max_chars} chars); recomenda-se encurtar ou remover sinônimos.",
            )
        if q_zen != q_limpa_esp:
            return q_zen, "ADAPTADA", "Símbolos ':' e '/' removidos para evitar erro na API."
        return q_zen, "OK", "Query booleana completa compatível."

    if spec.tipo == "compacta_url":
        q_doaj = simplificar_query_doaj(q_limpa_esp, max_termos=spec.max_blocos)
        if len(q_doaj) > spec.max_chars:
            # Reduz para 1 termo por grupo caso ainda passe de 120 chars
            partes_curtas: List[str] = []
            for g in grupos_and[: spec.max_blocos]:
                t_list = extrair_termos_de_query(g)
                if t_list:
                    t = t_list[0]
                    partes_curtas.append(f'"{t}"' if " " in t else t)
            if partes_curtas:
                q_doaj = " AND ".join(partes_curtas)
        if len(q_doaj) > spec.max_chars or qtd_grupos > spec.max_blocos:
            return (
                q_doaj[: spec.max_chars].strip(),
                "ALERTA",
                f"Compactada para caber no limite ({spec.max_chars} chars / {spec.max_blocos} blocos); ajuste se desejar.",
            )
        if q_doaj != q_limpa_esp:
            nota_not = " Exclusões (NOT) serão aplicadas na filtragem." if tem_not else ""
            return q_doaj, "ADAPTADA", f"Compactada para URL curta do DOAJ.{nota_not}"
        return q_doaj, "OK", "Compatível com DOAJ."

    if spec.tipo == "livre":
        q_livre = limpar_query_para_busca_livre(q_limpa_esp) or q_limpa_esp
        if qtd_grupos > spec.max_blocos or len(q_livre) > spec.max_chars:
            q_red = _reduzir_grupos_and(q_pos, max_blocos=spec.max_blocos, max_termos_por_grupo=1)
            if len(q_red) > spec.max_chars:
                q_red = q_red[: spec.max_chars].rsplit(" ", 1)[0].strip() or q_red[: spec.max_chars]
            return (
                q_red or q_livre,
                "ALERTA",
                f"Reduzida para os {spec.max_blocos} núcleos principais em texto livre (evita zerar no {api_nome}); filtro completo mantido localmente.",
            )
        if q_livre != q_limpa_esp:
            msg_l = (
                "Convertida para texto livre (base sem operadores booleanos; exclusões NOT filtradas nos resultados)."
                if tem_not
                else "Convertida para texto livre (esta base não utiliza operadores booleanos AND/OR)."
            )
            return q_livre, "ADAPTADA", msg_l
        return q_livre, "OK", "Compatível em texto livre."

    # booleana_simples (BDTD, Oasisbr, BrCris, LA Referencia, SciELO, Dataverse)
    q_simp = re.sub(r"[:/\\]+", " ", q_pos)
    q_simp = re.sub(r"\s+", " ", q_simp).strip()
    if qtd_grupos > spec.max_blocos or len(q_simp) > spec.max_chars:
        partes_s: List[str] = []
        for g in grupos_and[: spec.max_blocos]:
            ts = extrair_termos_de_query(g)[:2]
            if len(ts) == 1:
                t = ts[0]
                partes_s.append(f'"{t}"' if " " in t else t)
            elif len(ts) >= 2:
                fmt = [f'"{t}"' if " " in t else t for t in ts]
                partes_s.append("(" + " OR ".join(fmt) + ")")
        q_red = " AND ".join(partes_s)
        if len(q_red) > spec.max_chars:
            q_red = _reduzir_grupos_and(q_pos, max_blocos=min(3, spec.max_blocos), max_termos_por_grupo=1)
        return (
            q_red or q_simp,
            "ALERTA",
            f"Simplificada para evitar lentidão/erro ({spec.max_chars} chars / {spec.max_blocos} blocos).",
        )
    if tem_not or q_simp != q_limpa_esp:
        msg_s = (
            "Booleana simples (exclusões NOT filtradas nos resultados)."
            if tem_not
            else "Símbolos ':' e '/' removidos para compatibilidade com a base."
        )
        return q_simp, "ADAPTADA", msg_s
    return q_simp, "OK", "Compatível."


def filtrar_apis_por_idioma(apis: List[str], idioma_query: str) -> List[str]:
    """
    Seleciona as APIs mais indicadas para o idioma da query ('pt' ou 'en'),
    garantindo que nunca retorne vazio se o usuário escolheu só bases de um lado.
    """
    if idioma_query == "pt":
        preferidas = [
            a for a in apis
            if INDEXER_SPECS.get(a, IndexerSpec(a, 200, 4, "livre", "multi")).escopo_idioma in ("pt_latam", "multi")
        ]
        return preferidas or list(apis)

    if idioma_query == "en":
        preferidas = [
            a for a in apis
            if INDEXER_SPECS.get(a, IndexerSpec(a, 200, 4, "livre", "multi")).escopo_idioma in ("en", "multi")
        ]
        return preferidas or list(apis)

    return list(apis)


def construir_mapa_queries_por_api(query: str, apis: List[str]) -> Dict[str, Tuple[str, str, str]]:
    """Retorna {api_nome: (query_adaptada, status, nota)} para pré-visualização e injeção."""
    return {api: adaptar_query_para_indexer(query, api) for api in apis}
