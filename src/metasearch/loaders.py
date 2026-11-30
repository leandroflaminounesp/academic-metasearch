from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
import json
import re


OPERADORES_BOOLEANOS = {"AND", "OR", "NOT"}


@dataclass(frozen=True)
class QueryItem:
    eixo: str
    query_canonica: str
    termos_chave: List[str]


@dataclass(frozen=True)
class OaiEndpoint:
    codigo: str
    url: str


@dataclass
class DomainProfile:
    """
    ESPAÇO RESERVADO PARA EXTENSÃO TEMÁTICA / PROSOPOGRAFIA EXTERNA.
    Por padrão, inicia vazio para operar como ferramenta genérica guiada apenas
    pelas palavras-chave do .txt do usuário. No futuro, pode receber listas de
    autores (prosopografia), pesos temáticos e termos de desambiguação via JSON.
    """

    nome: str = "generico"
    autores_rede: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    termos_reforco: Dict[str, float] = field(default_factory=dict)
    bloqueios_ruido: List[str] = field(default_factory=list)
    regras_desambiguacao: Dict[str, Dict[str, List[str]]] = field(default_factory=dict)
    score_minimo_recomendado: float = 0.0


def extrair_termos_de_query(query: str) -> List[str]:
    """Extrai frases entre aspas e palavras relevantes removendo operadores booleanos."""
    termos: List[str] = []
    vistos: Set[str] = set()

    for frase in re.findall(r'"([^"]+)"', query):
        limpa = frase.strip()
        if limpa and limpa.lower() not in vistos:
            vistos.add(limpa.lower())
            termos.append(limpa)

    sem_aspas = re.sub(r'"[^"]+"', " ", query)
    for token in re.findall(r"[\w\-]{2,}", sem_aspas):
        if token.upper() in OPERADORES_BOOLEANOS:
            continue
        if token.lower() not in vistos:
            vistos.add(token.lower())
            termos.append(token)

    return termos


def carregar_keywords_txt(caminho: Path) -> List[QueryItem]:
    """Carrega queries de um arquivo .txt externo, ignorando comentários e duplicatas."""
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo de palavras-chave não encontrado: {caminho}")

    bateria: List[QueryItem] = []
    queries_vistas: Set[str] = set()

    for idx, linha_raw in enumerate(caminho.read_text(encoding="utf-8").splitlines(), start=1):
        linha = linha_raw.strip()
        if not linha or linha.startswith("#"):
            continue

        if "|" in linha:
            eixo_raw, query_raw = linha.split("|", 1)
            eixo = eixo_raw.strip() or f"EIXO_{idx}"
            query = re.sub(r"\s+", " ", query_raw).strip()
        else:
            eixo = f"BUSCA_{idx:02d}"
            query = re.sub(r"\s+", " ", linha).strip()

        if not query or query in queries_vistas:
            continue

        queries_vistas.add(query)
        termos = extrair_termos_de_query(query)
        bateria.append(QueryItem(eixo=eixo, query_canonica=query, termos_chave=termos))

    if not bateria:
        raise ValueError(f"Nenhuma palavra-chave válida encontrada em: {caminho}")

    return bateria


def carregar_oai_endpoints_txt(caminho: Optional[Path]) -> List[OaiEndpoint]:
    """Carrega endpoints OAI-PMH configuráveis a partir de um arquivo .txt."""
    if caminho is None or not caminho.exists():
        return []

    endpoints: List[OaiEndpoint] = []
    for linha_raw in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha_raw.strip()
        if not linha or linha.startswith("#"):
            continue
        if "|" not in linha:
            continue
        codigo, url = (p.strip() for p in linha.split("|", 1))
        if codigo and url.startswith(("http://", "https://")):
            endpoints.append(OaiEndpoint(codigo=codigo, url=url))
    return endpoints


def carregar_domain_profile(caminho: Optional[Path]) -> DomainProfile:
    """Carrega um perfil temático/prosopográfico externo (opcional) ou retorna o genérico."""
    if caminho is None:
        return DomainProfile()
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo de perfil de domínio não encontrado: {caminho}")

    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return DomainProfile(
        nome=dados.get("nome", caminho.stem),
        autores_rede=dados.get("autores_rede", {}),
        termos_reforco=dados.get("termos_reforco", {}),
        bloqueios_ruido=dados.get("bloqueios_ruido", []),
        regras_desambiguacao=dados.get("regras_desambiguacao", {}),
        score_minimo_recomendado=float(dados.get("score_minimo_recomendado", 0.0)),
    )
