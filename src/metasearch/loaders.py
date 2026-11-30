from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
import json
import re


OPERADORES_BOOLEANOS = {"AND", "OR", "NOT"}

TEMPLATE_KEYWORDS_TXT = """# ==============================================================================
# GUIA COMPLETO DO USUARIO + MODELO DE PALAVRAS-CHAVE (academic-metasearch)
# ==============================================================================
# Este arquivo serve como MANUAL DE REFERENCIA e tambem pode ser executado
# diretamente no motor de busca! Todas as linhas com '#' sao ignoradas pelo
# programa. As linhas SEM '#' (no final deste arquivo) sao as buscas reais.
#
# ------------------------------------------------------------------------------
# PARTE 1: INSTALACAO (FACA ISSO APENAS NA PRIMEIRA VEZ QUE RECEBER O PROJETO)
# ------------------------------------------------------------------------------
# Pre-requisito: Ter Python 3.11+ instalado no computador.
#
# [No Windows - CMD ou PowerShell, dentro da pasta do projeto]
#   1) Criar ambiente isolado:    python -m venv .venv
#   2) Ativar o ambiente:         .venv\\Scripts\\activate
#   3) Instalar bibliotecas:      pip install -r requirements.txt
#
# [No Linux / Mac / WSL Ubuntu, dentro da pasta do projeto]
#   1) Criar ambiente isolado:    python3 -m venv .venv
#   2) Ativar o ambiente:         source .venv/bin/activate
#   3) Instalar bibliotecas:      pip install -r requirements.txt
#
# ------------------------------------------------------------------------------
# PARTE 2: COMO RODAR A BUSCA (AGORA E EM OUTRAS OPORTUNIDADES)
# ------------------------------------------------------------------------------
# Toda vez que abrir o terminal para fazer uma pesquisa:
#   1) Entre na pasta do projeto e ative o ambiente (.venv):
#      - Windows:   .venv\\Scripts\\activate
#      - Linux/Mac: source .venv/bin/activate
#
#   2) Na primeira vez, edite as linhas finais deste arquivo e rode direto:
#        python main.py
#
#   3) Em NOVAS pesquisas futuras (para nao misturar temas nem resultados):
#      Gere um arquivo novo limpo com o proprio programa:
#        python main.py --gerar-txt pesquisa_saude.txt
#      Edite 'pesquisa_saude.txt' e rode apontando para uma pasta de saida nova:
#        python main.py --keywords pesquisa_saude.txt --output-dir saida_saude
#
#      (Opcional - busca rapida escolhendo bases, sem OAI-PMH):
#        python main.py --keywords pesquisa_saude.txt --apis crossref openalex scielo oasisbr --no-oai --output-dir saida_saude
#
#      (Se a internet cair no meio, rode o MESMO comando de novo:
#       o banco SQLite salva o progresso e retoma de onde parou!)
#
#   4) Abra os resultados dentro da pasta de saida (padrao: output/):
#      - resultados_busca.xlsx  -> Planilha pronta para abrir no Excel
#      - resultados_busca.csv   -> Arquivo aberto para Excel/R/Python
#      - auditoria_apis.log     -> Relatorio tecnico do que cada base retornou
#
# ------------------------------------------------------------------------------
# PARTE 3: GUIA DE SINTAXE BOOLEANA E "DORKS" ACADEMICOS PARA ESTE .TXT
# ------------------------------------------------------------------------------
# Formato da linha:
#   NOME_DO_EIXO | expressao de busca
#   (O NOME_DO_EIXO antes do '|' e opcional, mas ajuda a organizar sua planilha!)
#
# Operadores e estrategias que FUNCIONAM bem nas APIs academicas:
#
#   1) ASPAS DUPLAS ("...") -> Busca pela expressao exata, palavras juntas:
#      "ciencia aberta"
#      Evita trazer artigos que tenham "ciencia" no resumo e "aberta" solta longe.
#
#   2) AND -> Obriga os DOIS termos a aparecerem (afunila e reduz ruido):
#      "inteligencia artificial" AND "ensino superior"
#
#   3) OR -> Aceita QUALQUER um dos sinonimos (amplia o alcance):
#      "evasao escolar" OR "abandono universitario" OR "dropout"
#
#   4) PARENTESES (...) -> Agrupa sinonimos antes de cruzar com AND (MUITO UTIL!):
#      ("mudanca climatica" OR "climate change") AND ("agricultura" OR "agriculture")
#
#   5) NOT -> Exclui um termo indesejado que gera falso positivo:
#      "python" AND "analise de dados" NOT "serpente"
#
#   6) BUSCA BILINGUE (PT + EN) -> Bases como OpenAlex e Crossref tem muito mais
#      conteudo em ingles; SciELO e Oasisbr tem muito em portugues. Combine:
#      ("politicas publicas" OR "public policy") AND ("saneamento" OR "sanitation")
#
#   7) COMBINACAO AUTOR + TEMA (Dica para prosopografia / rastrear pesquisadores):
#      ("Nome Completo do Autor" OR "Sobrenome") AND "Tema da Pesquisa"
#
#   ATENCAO - O QUE EVITAR:
#      - NAO use dorks de web do Google como "site:.edu.br" ou "filetype:pdf",
#        pois APIs academicas (Crossref, Oasisbr, SciELO) nao entendem esses
#        comandos de URL/arquivo e podem retornar zero resultados.
#      - NAO coloque linhas gigantes com 30 termos OR; prefira dividir em
#        varias linhas organizadas por NOME_DO_EIXO | ...
#
# ==============================================================================
# PARTE 4: EXEMPLOS PRATICOS PRONTOS (EDITE OU SUBSTITUA ESTAS LINHAS ABAIXO)
# ==============================================================================

EXEMPLO_FRASE_EXATA | "open science" AND "research data"
EXEMPLO_SINONIMOS_OR | ("artificial intelligence" OR "machine learning") AND "higher education"
EXEMPLO_BILINGUE_PT_EN | ("repositorio institucional" OR "institutional repository") AND "acesso aberto"
EXEMPLO_EXCLUSAO_NOT | ("smart city" OR "cidades inteligentes") AND governance NOT "video game"
"""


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


def gerar_modelo_keywords_txt(destino: Path, sobrescrever: bool = False) -> Path:
    """Cria um arquivo .txt autoexplicativo com guia de busca booleana para o usuário."""
    if destino.exists() and not sobrescrever:
        raise FileExistsError(
            f"O arquivo '{destino}' já existe. Escolha outro nome para não sobrescrever suas buscas."
        )
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(TEMPLATE_KEYWORDS_TXT, encoding="utf-8")
    return destino


def _remover_clausulas_not(query: str) -> str:
    """Remove termos precedidos pelo operador booleano NOT."""
    return re.sub(r'\bNOT\s+(?:"[^"]+"|\([^)]+\)|[\w\-]+)', " ", query, flags=re.IGNORECASE)


def limpar_query_para_busca_livre(query: str) -> str:
    """Adapta queries booleanas para APIs de texto livre (ex.: Crossref, Semantic Scholar)."""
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
        bateria.append(QueryItem(eixo=eixo, query_canonica=query, termos_chave=termos))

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

    dados = json.loads(_ler_texto_seguro(caminho))
    return DomainProfile(
        nome=dados.get("nome", caminho.stem),
        autores_rede=dados.get("autores_rede", {}),
        termos_reforco=dados.get("termos_reforco", {}),
        bloqueios_ruido=dados.get("bloqueios_ruido", []),
        regras_desambiguacao=dados.get("regras_desambiguacao", {}),
        score_minimo_recomendado=float(dados.get("score_minimo_recomendado", 0.0)),
    )
