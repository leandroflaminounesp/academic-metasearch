from typing import Any, Dict, Optional
import requests

from metasearch.config import Settings
from metasearch.resilience import requisicao_resiliente


def resolver_acesso_aberto_unpaywall(doi: str, settings: Settings) -> Optional[Dict[str, Any]]:
    """Consulta Unpaywall com o e-mail acadêmico para obter link legal de PDF aberto."""
    if not doi or not settings.academic_email:
        return None
    doi_limpo = doi.replace("https://doi.org/", "").strip()
    url = f"https://api.unpaywall.org/v2/{doi_limpo}"
    params = {"email": settings.academic_email}
    headers = {"User-Agent": settings.user_agent}
    try:
        resp = requisicao_resiliente(url, params=params, headers=headers, timeout=(3, 6))
        if resp.status_code == 200:
            data = resp.json() or {}
            best_oa = data.get("best_oa_location") or {}
            return {
                "is_oa": data.get("is_oa", False),
                "oa_url": best_oa.get("url") or best_oa.get("url_for_pdf"),
                "oa_version": best_oa.get("version"),
                "host_type": best_oa.get("host_type"),
            }
    except Exception:
        pass
    return None
