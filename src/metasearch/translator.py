from typing import Dict, List, Tuple
import urllib.parse
import requests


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
                return trad, nome
        except Exception:
            continue
    return limpo, "manual"


def traduzir_lista_termos(termos: List[str], timeout: float = 4.0) -> List[Tuple[str, str, str]]:
    """Traduz uma lista de termos retornando [(original, traduzido, provedor), ...]."""
    resultado: List[Tuple[str, str, str]] = []
    for termo in termos:
        trad, prov = traduzir_pt_para_en(termo, timeout=timeout)
        resultado.append((termo, trad, prov))
    return resultado


def verificar_ortografia_termos(
    termos: List[str], timeout: float = 4.5
) -> Dict[int, str]:
    """
    Verifica ortografia e acentuação em Português (via API pública gratuita LanguageTool)
    protegendo siglas em maiúsculas (ex: ETEC, BNDES, UFSM) contra substituições falsas.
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
            data={"text": bloco, "language": "pt-BR"},
            timeout=timeout,
        )
        if resp.status_code != 200:
            return {}
        matches = (resp.json() or {}).get("matches") or []
    except Exception:
        return {}

    por_linha: Dict[int, List[Tuple[int, int, str]]] = {}
    for m in matches:
        off = m.get("offset")
        comp = m.get("length")
        repls = m.get("replacements") or []
        if off is None or comp is None or not repls:
            continue
        sug = (repls[0].get("value") or "").strip()
        if not sug:
            continue
        for idx, (ini, fim) in enumerate(limites):
            if ini <= off and (off + comp) <= fim:
                trecho_orig = termos[idx][off - ini : off - ini + comp]
                if len(trecho_orig) >= 2 and trecho_orig.isupper():
                    break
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
