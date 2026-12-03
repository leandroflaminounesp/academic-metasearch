from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
import json
import re


OPERADORES_BOOLEANOS = {"AND", "OR", "NOT"}

ARQUIVOS_MODELO_PROTEGIDOS = {
    "descritores_modelo.txt",
    "keywords.example.txt",
    "oai_endpoints.example.txt",
}

NOMES_PESQUISA_RESERVADOS = {
    "descritores_modelo",
    "keywords",
    "keywords.example",
    "oai_endpoints.example",
    "modelo",
    "template",
    "output",
    "pesquisas",
    "src",
    "tests",
    "data",
    "docs",
    "venv",
    ".venv",
}

TEMPLATE_KEYWORDS_TXT = """# ==============================================================================
# MODO AVANÇADO (.TXT) — ALTERE NO FINAL E SALVE (Ctrl + S)
# ==============================================================================
# Regras: linhas com '#' são ignoradas | Formato: NOME_DO_EIXO | expressão
# Operadores: "frase exata" | AND | OR | NOT | ( ... )
# ------------------------------------------------------------------------------
# TABELA DE LIMITES, SINTAXE E LINKS OFICIAIS DOS INDEXADORES
# ------------------------------------------------------------------------------
#  Indexador         | Limite Chars | Sintaxe              | Documentação Oficial
#  ------------------+--------------+----------------------+---------------------------------------------------
#  DOAJ              | ~120 chars   | Compacta (URL)       | https://doaj.org/api/v3/docs
#  PubMed / NCBI     | ~150 chars   | Texto livre          | https://www.ncbi.nlm.nih.gov/books/NBK25501/
#  arXiv             | ~150 chars   | Texto livre          | https://arxiv.org/help/api/user-manual
#  ERIC              | ~160 chars   | Texto livre          | https://eric.ed.gov/?api
#  Crossref          | ~180 chars   | Texto livre          | https://api.crossref.org/swagger-ui/index.html
#  Europe PMC        | ~180 chars   | Texto livre          | https://europepmc.org/RestfulWebService
#  DataCite          | ~180 chars   | Texto livre          | https://support.datacite.org/docs/api
#  Zenodo            | ~200 chars   | Sem ':' ou '/'       | https://developers.zenodo.org/
#  Harvard Dataverse | ~200 chars   | Booleana simples     | https://guides.dataverse.org/en/latest/api/
#  BDTD (IBICT)      | ~200 chars   | Booleana simples(PT) | https://bdtd.ibict.br/vufind/api/v1/search
#  Oasisbr (IBICT)   | ~200 chars   | Booleana simples(PT) | https://oasisbr.ibict.br/vufind/api/v1/search
#  LA Referencia     | ~200 chars   | Booleana (PT/ES)     | https://www.lareferencia.info/vufind/api/v1/search
#  OpenAIRE Graph    | ~180 chars   | Texto livre          | https://develop.openaire.eu/
#  OpenAlex          | ~250 chars   | Booleana completa    | https://docs.openalex.org/how-to-use-the-api/api-overview
#  SciELO (legado)   | ~180 chars   | Booleana simples     | https://search.scielo.org/ (--apis scielo)
#  BrCris (legado)   | ~200 chars   | Booleana simples     | https://brcris.ibict.br/ (--apis brcris)
#  HAL (legado)      | ~220 chars   | Booleana completa    | https://api.hal.science/ (--apis hal)
#  OAI-PMH Repos     | Lotes XML    | Colheita por lotes   | http://www.openarchives.org/OAI/openarchivesprotocol.html
# ==============================================================================
# >>> ALTERE AQUI EMBAIXO COM OS SEUS DESCRITORES E SALVE (Ctrl + S) <<<
# ==============================================================================

TEMA_2_TERMOS | "open science" AND "reproducibility"
TEMA_3_TERMOS | ("smart cities" OR "cidades inteligentes") AND "governance"
TEMA_4_TERMOS | ("industry 4.0" OR "indústria 4.0") AND "supply chain" AND "SMEs"
TEMA_5_TERMOS | ("higher education" OR "ensino superior") AND "AI" AND "ethics" NOT "games"
TEMA_6_TERMOS | ("energy transition" OR "energia solar") AND ("policy" OR "innovation") AND "brazil" NOT "oil"
TEMA_LIMITE_120 | ("defense industrial base" OR "indústria de defesa") AND ("technology transfer" OR "offset") AND "innovation"
# MODO AVANÇADO (.TXT) — ALTERE NO FINAL E SALVE (Ctrl + S)
# ==============================================================================
# Regras: linhas com '#' são ignoradas | Formato: NOME_DO_EIXO | expressão
# Operadores: "frase exata" | AND | OR | NOT | ( ... )
# ------------------------------------------------------------------------------
# TABELA DE LIMITES DOS INDEXADORES (referência rápida)
# ------------------------------------------------------------------------------
#  Indexador         | Máx. Caracteres | Máx. Blocos | Sintaxe
#  ------------------+-----------------+-------------+--------------------------
#  DOAJ              | ~120 chars      | 4 blocos    | Booleana compacta (URL)
#  PubMed / arXiv    | ~150 chars      | 2 a 3       | Texto livre
#  ERIC              | ~160 chars      | 2 a 3       | Texto livre
#  Crossref/OpenAIRE | ~180 chars      | 2 a 4       | Texto livre
#  EuropePMC/DataCt  | ~180 chars      | 2 a 4       | Texto livre
#  SciELO (legado)   | ~180 chars      | 2 a 4       | Booleana simples (--apis)
#  Zenodo/Dataverse  | ~200 chars      | 2 a 5       | Booleana (sem ':' ou '/')
#  BDTD / Oasisbr    | ~200 chars      | 2 a 4       | Booleana simples (PT)
#  BrCris (legado)   | ~200 chars      | 2 a 4       | Booleana simples (--apis)
#  LA Referencia     | ~200 chars      | 2 a 4       | Booleana simples (PT/ES)
#  OpenAlex          | ~250 chars      | 2 a 6       | Booleana completa
#  HAL (legado)      | ~220 chars      | 2 a 6       | Booleana completa (--apis)
# ==============================================================================
# >>> ALTERE AQUI EMBAIXO COM OS SEUS DESCRITORES E SALVE (Ctrl + S) <<<
# ==============================================================================

TEMA_2_TERMOS | "open science" AND "reproducibility"
TEMA_3_TERMOS | ("smart cities" OR "cidades inteligentes") AND "governance"
TEMA_4_TERMOS | ("industry 4.0" OR "indústria 4.0") AND "supply chain" AND "SMEs"
TEMA_5_TERMOS | ("higher education" OR "ensino superior") AND "AI" AND "ethics" NOT "games"
TEMA_6_TERMOS | ("energy transition" OR "energia solar") AND ("policy" OR "innovation") AND "brazil" NOT "oil"
TEMA_LIMITE_120 | ("defense industrial base" OR "indústria de defesa") AND ("technology transfer" OR "offset") AND "innovation"
"""


@dataclass(frozen=True)
class QueryItem:
    eixo: str
    query_canonica: str
    termos_chave: List[str]
    termos_not: List[str] = field(default_factory=list)
    queries_por_api: Dict[str, str] = field(default_factory=dict)
    apis_alvo: Optional[List[str]] = None


@dataclass(frozen=True)
class OaiEndpoint:
    codigo: str
    url: str
    categoria: str = "geral"
    esfera: str = ""
    uf: str = ""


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
    termos_exclusao_query: List[str] = field(default_factory=list)


def gerar_modelo_keywords_txt(destino: Path, sobrescrever: bool = False) -> Path:
    """Cria um arquivo .txt autoexplicativo protegendo os modelos raiz contra sobrescrita."""
    if destino.name.lower() in ARQUIVOS_MODELO_PROTEGIDOS and destino.exists():
        raise ValueError(
            f"O arquivo '{destino.name}' é o modelo raiz e não pode ser sobrescrito."
        )
    if destino.exists() and not sobrescrever:
        raise FileExistsError(
            f"O arquivo '{destino}' já existe. Escolha outro nome para não sobrescrever suas buscas."
        )
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(TEMPLATE_KEYWORDS_TXT, encoding="utf-8")
    return destino


def normalizar_nome_pesquisa(nome_raw: str) -> str:
    """Valida e normaliza o nome da pesquisa, bloqueando nomes reservados do projeto."""
    nome = (nome_raw or "").strip()
    if nome.lower().endswith(".txt"):
        nome = nome[:-4].strip()
    nome = re.sub(r"[^\w\-]+", "_", nome, flags=re.UNICODE).strip("._-")
    if not nome:
        raise ValueError("Informe um nome válido para a sua pesquisa.")
    if nome.lower() in NOMES_PESQUISA_RESERVADOS:
        raise ValueError(
            f"Escolha um nome específico para a sua pesquisa (ex: pesquisa_01) em vez de '{nome}'."
        )
    return nome


def criar_workspace_pesquisa(
    nome_pesquisa: str,
    base_dir: Path = Path("."),
    recriar_txt: bool = False,
) -> Tuple[Path, Path]:
    """Cria pasta exclusiva <base_dir>/<nome>/ e arquivo <nome>.txt editável."""
    nome_limpo = normalizar_nome_pesquisa(nome_pesquisa)
    pasta = base_dir / nome_limpo
    pasta.mkdir(parents=True, exist_ok=True)
    txt_path = pasta / f"{nome_limpo}.txt"
    if recriar_txt or not txt_path.exists():
        txt_path.write_text(TEMPLATE_KEYWORDS_TXT, encoding="utf-8")
    return pasta, txt_path


def _remover_clausulas_not(query: str) -> str:
    """Remove termos precedidos pelo operador booleano NOT."""
    return re.sub(r'\bNOT\s+(?:"[^"]+"|\([^)]+\)|[\w\-]+)', " ", query, flags=re.IGNORECASE)


def limpar_query_para_busca_livre(query: str) -> str:
    """Adapta queries booleanas para APIs de texto livre (ex.: Crossref, PubMed)."""
    sem_not = _remover_clausulas_not(query)
    sem_ops = re.sub(r"\b(?:AND|OR)\b", " ", sem_not)
    sem_parens = re.sub(r"[()]+", " ", sem_ops)
    return re.sub(r"\s+", " ", sem_parens).strip()


def extrair_termos_de_query(query: str) -> List[str]:
    """Extrai frases entre aspas e palavras positivas relevantes removendo operadores e NOT."""
    termos: List[str] = []
    vistos: Set[str] = set()
    query_positiva = _remover_clausulas_not(query)

    for frase in re.findall(r'"([^"]+)"', query_positiva):
        limpa = frase.strip()
        if limpa and limpa.lower() not in vistos:
            vistos.add(limpa.lower())
            termos.append(limpa)

    sem_aspas = re.sub(r'"[^"]+"', " ", query_positiva)
    for token in re.findall(r"[\w\-]{2,}", sem_aspas):
        if token.upper() in OPERADORES_BOOLEANOS:
            continue
        if token.lower() not in vistos:
            vistos.add(token.lower())
            termos.append(token)

    return termos


def extrair_termos_not(query: str) -> List[str]:
    """Extrai frases e termos negativos após o operador booleano NOT."""
    termos: List[str] = []
    vistos: Set[str] = set()
    blocos_not = re.findall(r'\bNOT\s+("[^"]+"|\([^)]+\)|[\w\-]+)', query, flags=re.IGNORECASE)
    for bloco in blocos_not:
        for frase in re.findall(r'"([^"]+)"', bloco):
            limpa = frase.strip()
            if limpa and limpa.lower() not in vistos:
                vistos.add(limpa.lower())
                termos.append(limpa)
        sem_aspas = re.sub(r'"[^"]+"', " ", bloco)
        for token in re.findall(r"[\w\-]{2,}", sem_aspas):
            if token.upper() in OPERADORES_BOOLEANOS:
                continue
            if token.lower() not in vistos:
                vistos.add(token.lower())
                termos.append(token)
    return termos


def simplificar_query_doaj(query: str, max_termos: int = 4) -> str:
    """Prepara query segura para o path parameter da API do DOAJ preservando grupos AND."""
    q_pos = _remover_clausulas_not(query)
    q_pos = re.sub(r"[:/\\]+", " ", q_pos)
    q_pos = re.sub(r"\s+", " ", q_pos).strip()
    if not q_pos:
        return re.sub(r"[:/\\]+", " ", query).strip()

    def _fmt(t: str) -> str:
        return f'"{t}"' if " " in t else t

    if re.search(r"\bAND\b", q_pos):
        grupos = [g.strip() for g in re.split(r"\bAND\b", q_pos) if g.strip()][:max_termos]
        partes: List[str] = []
        for g in grupos:
            termos_g = extrair_termos_de_query(g)[:2]
            if len(termos_g) == 1:
                partes.append(_fmt(termos_g[0]))
            elif len(termos_g) >= 2:
                partes.append("(" + " OR ".join(_fmt(t) for t in termos_g) + ")")
        if partes:
            return " AND ".join(partes)

    termos = extrair_termos_de_query(q_pos)[:max_termos]
    if not termos:
        return q_pos
    return " OR ".join(_fmt(t) for t in termos)


def analisar_qualidade_queries(queries: List[QueryItem], bloco: str = "geral") -> List[str]:
    """Gera avisos inteligentes e sugestões práticas antes de disparar buscas restritivas."""
    avisos: List[str] = []
    blocos_globais = {"geral", "saude", "educacao", "exatas", "todos"}
    re_dork = re.compile(r"\b(?:site|filetype|intitle|inurl|ext):", re.IGNORECASE)
    re_pt = re.compile(r"[áàâãéêíóôõúç]", re.IGNORECASE)

    for item in queries:
        q = item.query_canonica
        if re_dork.search(q):
            avisos.append(
                f"[{item.eixo}] Contém comando de buscador web (ex: 'site:' / 'filetype:'). "
                "APIs acadêmicas não entendem dorks do Google e tendem a retornar zero resultados."
            )
        qtd_and = len(re.findall(r"\bAND\b", q))
        if qtd_and >= 4:
            avisos.append(
                f"[{item.eixo}] Possui {qtd_and + 1} blocos cruzados com AND na mesma linha. "
                "Exigir tantos conceitos juntos reduz muito os resultados; tente dividir em 2 ou 3 linhas mais focadas."
            )
        if len(q) > 160:
            avisos.append(
                f"[{item.eixo}] A linha tem {len(q)} caracteres (acima do limite seguro universal de ~150). "
                "Bases mais restritivas como DOAJ/PubMed/arXiv podem truncar ou perder precisão."
            )
        q_pos = _remover_clausulas_not(q)
        if bloco in blocos_globais and re_pt.search(q_pos) and not re.search(r"\bOR\b", q_pos):
            avisos.append(
                f"[{item.eixo}] A busca parece estar apenas em português para o bloco '{bloco}'. "
                "Bases globais (OpenAlex, Crossref, DOAJ) indexam sobretudo em inglês; considere usar (\"termo PT\" OR \"term EN\")."
            )
    return avisos


def _ler_texto_seguro(caminho: Path) -> str:
    try:
        return caminho.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return caminho.read_text(encoding="cp1252")


def carregar_keywords_txt(caminho: Path) -> List[QueryItem]:
    """Carrega queries de um arquivo .txt externo, ignorando comentários e duplicatas."""
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo de palavras-chave não encontrado: {caminho}")

    bateria: List[QueryItem] = []
    queries_vistas: Set[str] = set()

    for idx, linha_raw in enumerate(_ler_texto_seguro(caminho).splitlines(), start=1):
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
        termos_not = extrair_termos_not(query)
        bateria.append(
            QueryItem(eixo=eixo, query_canonica=query, termos_chave=termos, termos_not=termos_not)
        )

    if not bateria:
        raise ValueError(f"Nenhuma palavra-chave válida encontrada em: {caminho}")

    return bateria


def carregar_oai_endpoints_txt(caminho: Optional[Path]) -> List[OaiEndpoint]:
    """Carrega endpoints OAI-PMH configuráveis a partir de um arquivo .txt."""
    if caminho is None or not caminho.exists():
        return []

    endpoints: List[OaiEndpoint] = []
    for linha_raw in _ler_texto_seguro(caminho).splitlines():
        linha = linha_raw.strip()
        if not linha or linha.startswith("#"):
            continue
        if "|" not in linha:
            continue
        partes = [p.strip() for p in linha.split("|")]
        codigo = partes[0] if len(partes) > 0 else ""
        url = partes[1] if len(partes) > 1 else ""
        categoria = partes[2] if len(partes) > 2 and partes[2] else "geral"
        esfera = partes[3] if len(partes) > 3 else ""
        uf = partes[4] if len(partes) > 4 else ""
        if codigo and url.startswith(("http://", "https://")):
            endpoints.append(
                OaiEndpoint(codigo=codigo, url=url, categoria=categoria, esfera=esfera, uf=uf)
            )
    return endpoints


def carregar_domain_profile(caminho: Optional[Path]) -> DomainProfile:
    """Carrega um perfil temático/prosopográfico externo (opcional) ou retorna o genérico."""
    if caminho is None:
        return DomainProfile()
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo de perfil de domínio não encontrado: {caminho}")

    dados = json.loads(_ler_texto_seguro(caminho))
    return DomainProfile(
        nome=dados.get("nome", caminho.stem),
        autores_rede=dados.get("autores_rede", {}),
        termos_reforco=dados.get("termos_reforco", {}),
        bloqueios_ruido=dados.get("bloqueios_ruido", []),
        regras_desambiguacao=dados.get("regras_desambiguacao", {}),
        score_minimo_recomendado=float(dados.get("score_minimo_recomendado", 0.0)),
    )
