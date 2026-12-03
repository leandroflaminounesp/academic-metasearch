from difflib import SequenceMatcher
from typing import Dict, List, Tuple
import re
import urllib.parse
import requests


def _preservar_siglas_na_traducao(original: str, traduzido: str) -> str:
    """Garante que siglas em MAIÚSCULAS do termo original (ex: ETEC, BNDES) não se percam."""
    if not original or not traduzido:
        return traduzido
    siglas = [tok for tok in re.findall(r"\b[A-Z]{2,}\b", original)]
    resultado = traduzido.strip()
    for sig in siglas:
        if sig not in resultado:
            if re.search(rf"\b{re.escape(sig)}\b", resultado, flags=re.IGNORECASE):
                resultado = re.sub(rf"\b{re.escape(sig)}\b", sig, resultado, flags=re.IGNORECASE)
            elif f"({sig})" in original and f"({sig})" not in resultado:
                resultado = f"{resultado} ({sig})"
    return re.sub(r"\s+", " ", resultado).strip()


def _consultar_wikipedia_conceito(texto: str, timeout: float = 4.0) -> str:
    """
    Busca correspondência conceitual exata (PT -> EN) via Wikipédia interwiki (100% aberta e gratuita),
    retornando termos científicos consolidados em inglês quando há fidelidade de título.
    """
    limpo = (texto or "").strip()
    if not limpo:
        return ""
    limpo_sem_sigla = re.sub(r"\s*\([A-Z]{2,}\)\s*$", "", limpo).strip() or limpo
    url = "https://pt.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": limpo_sem_sigla,
        "gsrlimit": 1,
        "prop": "langlinks",
        "lllang": "en",
        "format": "json",
    }
    headers = {"User-Agent": "AcademicMetasearch/1.4"}
    resp = requests.get(url, params=params, headers=headers, timeout=timeout)
    if resp.status_code != 200:
        return ""
    pages = ((resp.json() or {}).get("query") or {}).get("pages") or {}
    for page in pages.values():
        pt_title = (page.get("title") or "").strip()
        langlinks = page.get("langlinks") or []
        if not pt_title or not langlinks:
            continue
        pt_norm = re.sub(r"[^\w\s]+", "", pt_title.lower()).strip()
        orig_norm = re.sub(r"[^\w\s]+", "", limpo_sem_sigla.lower()).strip()
        if pt_norm == orig_norm or SequenceMatcher(None, pt_norm, orig_norm).ratio() >= 0.72:
            en_title = (langlinks[0].get("*") or langlinks[0].get("title") or "").strip()
            en_title = re.sub(r"\s*\([^)]*\)$", "", en_title).strip()
            if en_title:
                return en_title
    return ""


def _traduzir_mymemory(texto: str, timeout: float = 4.0) -> str:
    url = "https://api.mymemory.translated.net/get"
    resp = requests.get(url, params={"q": texto, "langpair": "pt|en"}, timeout=timeout)
    if resp.status_code == 200:
        trad = ((resp.json() or {}).get("responseData") or {}).get("translatedText") or ""
        trad = trad.strip()
        if trad and "MYMEMORY WARNING" not in trad.upper():
            return trad
    return ""


def _traduzir_google_publico(texto: str, timeout: float = 4.0) -> str:
    url = "https://translate.googleapis.com/translate_a/single"
    params = {"client": "gtx", "sl": "pt", "tl": "en", "dt": "t", "q": texto}
    resp = requests.get(url, params=params, timeout=timeout)
    if resp.status_code == 200:
        dados = resp.json()
        if isinstance(dados, list) and dados and isinstance(dados[0], list):
            partes = [seg[0] for seg in dados[0] if isinstance(seg, list) and seg and seg[0]]
            trad = "".join(partes).strip()
            if trad:
                return trad
    return ""


def _traduzir_lingva(texto: str, timeout: float = 4.0) -> str:
    encoded = urllib.parse.quote(texto, safe="")
    url = f"https://lingva.ml/api/v1/pt/en/{encoded}"
    resp = requests.get(url, timeout=timeout)
    if resp.status_code == 200:
        trad = ((resp.json() or {}).get("translation") or "").strip()
        if trad:
            return trad
    return ""


def traduzir_pt_para_en(texto: str, timeout: float = 4.0) -> Tuple[str, str]:
    """
    Traduz um termo do português para o inglês usando APIs públicas gratuitas em cascata.
    Retorna (texto_traduzido, nome_provedor). Se todas falharem, retorna (texto, 'manual').
    """
    limpo = (texto or "").strip()
    if not limpo:
        return "", "vazio"

    provedores = (
        ("MyMemory", _traduzir_mymemory),
        ("GoogleTranslate", _traduzir_google_publico),
        ("Lingva", _traduzir_lingva),
    )
    for nome, fn in provedores:
        try:
            trad = fn(limpo, timeout=timeout)
            if trad:
                return _preservar_siglas_na_traducao(limpo, trad), nome
        except Exception:
            continue
    return limpo, "manual"


def sugerir_traducoes_cientificas(texto: str, timeout: float = 4.0) -> List[Tuple[str, str]]:
    """
    Consulta múltiplos provedores públicos e ligação conceitual da Wikipédia em ordem de precisão científica:
    WikipediaConceito -> GoogleTranslate -> Lingva -> MyMemory (evita depender só de tradução literal).
    Retorna lista deduplicada [(sugestao, provedor), ...].
    """
    limpo = (texto or "").strip()
    if not limpo:
        return [("", "vazio")]

    provedores = (
        ("WikipediaConceito", _consultar_wikipedia_conceito),
        ("GoogleTranslate", _traduzir_google_publico),
        ("Lingva", _traduzir_lingva),
        ("MyMemory", _traduzir_mymemory),
    )
    opcoes: List[Tuple[str, str]] = []
    vistas: set[str] = set()
    for nome, fn in provedores:
        try:
            trad = fn(limpo, timeout=timeout)
            if trad:
                trad_fmt = _preservar_siglas_na_traducao(limpo, trad)
                chave = trad_fmt.lower()
                if chave and chave not in vistas:
                    vistas.add(chave)
                    opcoes.append((trad_fmt, nome))
        except Exception:
            continue

    return opcoes or [(limpo, "manual")]


def traduzir_lista_cientifica(
    termos: List[str], timeout: float = 4.0
) -> List[Tuple[str, str, str, List[Tuple[str, str]]]]:
    """Retorna [(original, melhor_trad, melhor_provedor, [(alt1, prov1), ...]), ...]."""
    resultado: List[Tuple[str, str, str, List[Tuple[str, str]]]] = []
    for termo in termos:
        opcoes = sugerir_traducoes_cientificas(termo, timeout=timeout)
        melhor_trad, melhor_prov = opcoes[0]
        resultado.append((termo, melhor_trad, melhor_prov, opcoes))
    return resultado


def traduzir_lista_termos(termos: List[str], timeout: float = 4.0) -> List[Tuple[str, str, str]]:
    """Traduz uma lista de termos priorizando correspondência científica/contextual."""
    return [
        (orig, melhor_trad, melhor_prov)
        for orig, melhor_trad, melhor_prov, _ in traduzir_lista_cientifica(termos, timeout=timeout)
    ]


def _sem_acentos_lt(texto: str) -> str:
    import unicodedata
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto or "")
        if not unicodedata.combining(c)
    )


def _escolher_sugestao_ortografica(trecho_orig: str, repls: List[Dict[str, str]]) -> str:
    """
    Seleciona a melhor correção de acentuação/digitação, descartando trocas
    puramente de maiúscula/minúscula e preservando a caixa inicial do usuário.
    """
    orig_sem_ac = _sem_acentos_lt(trecho_orig).lower()
    cands_validos: List[str] = []
    for r in repls:
        val = (r.get("value") or "").strip()
        if not val:
            continue
        if val.lower() == trecho_orig.lower():
            # Ignora sugestão que só altera maiúscula/minúscula sem acentuar nem corrigir grafia
            continue
        if trecho_orig[0].islower() and val[0].isupper():
            val = val[0].lower() + val[1:]
        if val != trecho_orig:
            cands_validos.append(val)

    if not cands_validos:
        return ""
    for cand in cands_validos:
        if _sem_acentos_lt(cand).lower() == orig_sem_ac:
            return cand
    return cands_validos[0]


def verificar_ortografia_termos(
    termos: List[str], timeout: float = 4.5
) -> Dict[int, str]:
    """
    Verifica ortografia e acentuação em Português (via API pública gratuita LanguageTool)
    desativando capitalização de início de frase, protegendo siglas (ETEC, BNDES, UFSM)
    e preservando minúsculas originais do pesquisador.
    """
    if not termos:
        return {}

    bloco = "\n".join(termos)
    limites: List[Tuple[int, int]] = []
    pos = 0
    for t in termos:
        limites.append((pos, pos + len(t)))
        pos += len(t) + 1

    try:
        resp = requests.post(
            "https://api.languagetool.org/v2/check",
            data={
                "text": bloco,
                "language": "pt-BR",
                "disabledRules": "UPPERCASE_SENTENCE_START,WHITESPACE_RULE",
            },
            timeout=timeout,
        )
        if resp.status_code != 200:
            return {}
        matches = (resp.json() or {}).get("matches") or []
    except Exception:
        return {}

    por_linha: Dict[int, List[Tuple[int, int, str]]] = {}
    for m in matches:
        regra_id = ((m.get("rule") or {}).get("id") or "").upper()
        if regra_id in ("UPPERCASE_SENTENCE_START", "WHITESPACE_RULE"):
            continue
        off = m.get("offset")
        comp = m.get("length")
        repls = m.get("replacements") or []
        if off is None or comp is None or not repls:
            continue
        for idx, (ini, fim) in enumerate(limites):
            if ini <= off and (off + comp) <= fim:
                trecho_orig = termos[idx][off - ini : off - ini + comp]
                if len(trecho_orig) >= 2 and trecho_orig.isupper():
                    break
                sug = _escolher_sugestao_ortografica(trecho_orig, repls)
                if sug:
                    por_linha.setdefault(idx, []).append((off - ini, comp, sug))
                break

    corrigidos: Dict[int, str] = {}
    for idx, edits in por_linha.items():
        texto_orig = termos[idx]
        novo = texto_orig
        for rel_off, comp, sug in sorted(edits, key=lambda x: x[0], reverse=True):
            novo = novo[:rel_off] + sug + novo[rel_off + comp:]
        if novo != texto_orig:
            corrigidos[idx] = novo
    return corrigidos
