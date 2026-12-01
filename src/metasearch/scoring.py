from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple
import hashlib
import re
import unicodedata

from metasearch.loaders import DomainProfile

_CACHE_REGEX_TOKENS: Dict[str, re.Pattern] = {}


def _remover_acentos(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto or "")
        if not unicodedata.combining(c)
    )


def get_token_regex(token: str) -> re.Pattern:
    tok = _remover_acentos(token.strip())
    if tok not in _CACHE_REGEX_TOKENS:
        if len(tok) <= 4 or " " not in tok:
            pat = r"(?:\b|_)" + re.escape(tok) + r"(?:\b|_)"
        else:
            pat = r"(?:\b)" + re.escape(tok) + r"(?:\b)"
        _CACHE_REGEX_TOKENS[tok] = re.compile(pat, re.IGNORECASE)
    return _CACHE_REGEX_TOKENS[tok]


def validar_texto_contra_ruido(texto: str, profile: DomainProfile, janela: int = 40) -> bool:
    """Aplica bloqueios, exclusões NOT da query e desambiguação no texto (ignorando acentos)."""
    if not profile.bloqueios_ruido and not profile.regras_desambiguacao and not profile.termos_exclusao_query:
        return True

    texto_norm = _remover_acentos(texto)
    texto_low = texto_norm.lower()

    for termo_not in profile.termos_exclusao_query:
        if termo_not and get_token_regex(termo_not).search(texto_norm):
            return False

    for termo_bloqueio in profile.bloqueios_ruido:
        if _remover_acentos(termo_bloqueio).lower() in texto_low:
            return False

    if profile.regras_desambiguacao:
        palavras = re.findall(r"\b[\w\-]+\b", texto_low)
        n = len(palavras)
        for idx, palavra in enumerate(palavras):
            if palavra in profile.regras_desambiguacao:
                regras = profile.regras_desambiguacao[palavra]
                trecho = " ".join(palavras[max(0, idx - janela):min(n, idx + janela + 1)])
                tem_stop = any(_remover_acentos(s).lower() in trecho for s in regras.get("stop", []))
                tem_pos = any(_remover_acentos(p).lower() in trecho for p in regras.get("positivas", []))
                if tem_stop and not tem_pos:
                    return False
    return True


def _detectar_autores_profile(
    autores_str: str, texto_bruto: str, profile: DomainProfile
) -> Tuple[List[str], Set[str], Set[str]]:
    """Detecta autores prosopográficos caso um DomainProfile externo tenha sido carregado."""
    if not profile.autores_rede:
        return [], set(), set()

    achados: List[str] = []
    clusters: Set[str] = set()
    projetos: Set[str] = set()
    campo = _remover_acentos(f"{autores_str or ''} | {texto_bruto or ''}")
    campo_low = campo.lower()

    for nome_canon, meta in profile.autores_rede.items():
        aliases = meta.get("aliases") or [nome_canon]
        for alias in aliases:
            alias_norm = _remover_acentos(alias)
            if alias_norm.lower() in campo_low and get_token_regex(alias_norm).search(campo):
                achados.append(nome_canon)
                if meta.get("cluster"):
                    clusters.add(meta["cluster"])
                projetos.update(meta.get("projetos", []))
                break
    return achados, clusters, projetos


def classificar_registro(
    titulo: str,
    resumo: str = "",
    autores: str = "",
    ano: Any = "",
    url: str = "",
    termos_query: Optional[List[str]] = None,
    profile: Optional[DomainProfile] = None,
    termos_not: Optional[List[str]] = None,
) -> Tuple[float, float, Dict[str, Any]]:
    """
    Calcula pontuação BM25 com base nas palavras-chave do .txt do usuário
    (ignorando diferenças de acentuação) e aplica opcionalmente o DomainProfile.
    """
    prof = profile or DomainProfile()
    texto_bruto = f"{titulo or ''} {resumo or ''}".strip()
    if not texto_bruto:
        return 0.0, 0.0, {}

    if not validar_texto_contra_ruido(texto_bruto, prof):
        return 0.0, 0.0, {}

    texto_norm = _remover_acentos(texto_bruto)
    for t_not in (termos_not or []):
        if t_not and get_token_regex(t_not).search(texto_norm):
            return 0.0, 0.0, {}

    k1 = 1.5
    b = 0.75
    avgdl = 160.0
    doc_len = float(len(re.findall(r"\b[\w\-]+\b", texto_norm)))
    doc_len_ratio = (1.0 - b + b * (doc_len / avgdl)) if avgdl > 0 else 1.0

    bm25_total = 0.0
    tokens_capturados: List[str] = []

    for termo in (termos_query or []):
        if not termo:
            continue
        matches = len(get_token_regex(termo).findall(texto_norm))
        if matches > 0:
            tf = (matches * (k1 + 1.0)) / (matches + k1 * doc_len_ratio)
            bm25_total += 3.5 * tf
            tokens_capturados.append(f"KW:{termo}")

    autores_rede, clusters_rede, projetos_rede = _detectar_autores_profile(autores, texto_bruto, prof)
    if autores_rede:
        bm25_total += 6.0 * len(autores_rede)
        if len(autores_rede) >= 2:
            bm25_total += 5.0
            tokens_capturados.append(f"COAUTORIA_REDE:{len(autores_rede)}")
        for aut in autores_rede[:4]:
            tokens_capturados.append(f"PROSOP:{aut}")

    for termo_extra, peso in prof.termos_reforco.items():
        matches = len(get_token_regex(termo_extra).findall(texto_norm))
        if matches > 0:
            tf = (matches * (k1 + 1.0)) / (matches + k1 * doc_len_ratio)
            bm25_total += float(peso) * tf
            tokens_capturados.append(f"DOM:{termo_extra}")

    score_confianca = round(min(1.0, bm25_total / 15.0), 4)
    semente = (url.strip() if url else titulo.strip()).encode("utf-8", errors="ignore")
    hash_curto = hashlib.sha256(semente).hexdigest()[:8].upper()
    ano_val = str(ano)[:4] if (ano and str(ano)[:4].isdigit()) else datetime.now().strftime("%Y")

    colunas = {
        "ID_Registro": f"{ano_val}-{hash_curto}",
        "Perfil_Dominio": prof.nome,
        "Clusters_Detectados": "; ".join(sorted(clusters_rede)) if clusters_rede else "N/A",
        "Autores_Perfil": "; ".join(autores_rede) if autores_rede else "N/A",
        "Projetos_Perfil": "; ".join(sorted(projetos_rede)) if projetos_rede else "N/A",
        "Tokens_Capturados": " | ".join(tokens_capturados[:12]) if tokens_capturados else "Match_Indexador",
        "Score_Confianca": score_confianca,
    }
    return bm25_total, score_confianca, colunas


def reconstruir_resumo_openalex(inverted_index: Dict[str, List[int]]) -> str:
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    pos: Dict[int, str] = {}
    for palavra, indices in inverted_index.items():
        for idx in indices:
            pos[idx] = palavra
    return " ".join(pos[i] for i in sorted(pos.keys())) if pos else ""


def avaliar_e_formatar_registro(
    titulo: str,
    resumo: str,
    autores_str: str,
    local: str,
    ano: Any,
    url: str,
    fonte_api: str,
    termos_query: Optional[List[str]] = None,
    profile: Optional[DomainProfile] = None,
    score_minimo: float = 0.0,
    termos_not: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    if not titulo or not titulo.strip():
        return []

    score_bruto, score_confianca, cols = classificar_registro(
        titulo=titulo,
        resumo=resumo,
        autores=autores_str,
        ano=ano,
        url=url,
        termos_query=termos_query,
        profile=profile,
        termos_not=termos_not,
    )

    if not cols or score_bruto < score_minimo:
        return []

    return [{
        "ID_Registro": cols["ID_Registro"],
        "Fonte_API": fonte_api,
        "Perfil_Dominio": cols["Perfil_Dominio"],
        "Clusters_Detectados": cols["Clusters_Detectados"],
        "Autores_Perfil": cols["Autores_Perfil"],
        "Projetos_Perfil": cols["Projetos_Perfil"],
        "Tokens_Capturados": cols["Tokens_Capturados"],
        "Score_Confianca": score_confianca,
        "Titulo": re.sub(r"\s+", " ", titulo).strip(),
        "Autores": autores_str.strip() if autores_str else "Autor não informado",
        "Veiculo_Repositorio": local.strip() if local else "Fonte Acadêmica",
        "Ano": str(ano)[:4] if ano else "",
        "URL": url.strip() if url else "",
    }]
