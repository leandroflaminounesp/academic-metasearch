from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
import json
import re


OPERADORES_BOOLEANOS = {"AND", "OR", "NOT"}

TEMPLATE_KEYWORDS_TXT = """# ==============================================================================
# GUIA COMPLETO DO USUARIO + MODELO DE PALAVRAS-CHAVE (academic-metasearch)
# ==============================================================================
# Este arquivo funciona como MANUAL DO USUARIO e tambem como ENTRADA DE BUSCA.
# Tudo que comeca com '#' e ignorado pelo programa. As linhas SEM '#' no final
# (Parte 4) sao as consultas que o motor vai executar.
#
# ------------------------------------------------------------------------------
# PARTE 1: INSTALACAO INICIAL (FACA APENAS NA 1a VEZ QUE RECEBER O PROJETO)
# ------------------------------------------------------------------------------
# Pre-requisito: Ter Python 3.11+ instalado no computador.
# Nao e obrigatorio ter nenhuma chave de API nem cadastro: o bloco padrao e
# 100% gratuito e aberto!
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
# PARTE 2: COMO RODAR A BUSCA E ESCOLHER OS BLOCOS DE INDEXACAO
# ------------------------------------------------------------------------------
# Sempre que abrir o terminal para pesquisar:
#   1) Ative o ambiente (.venv) dentro da pasta do projeto:
#      - Windows:   .venv\\Scripts\\activate
#      - Linux/Mac: source .venv/bin/activate
#
#   2) Para testar rapido com este proprio arquivo:
#        python main.py
#
#   3) Para criar uma NOVA pesquisa sem misturar temas nem resultados:
#        python main.py --gerar-txt minha_pesquisa.txt
#      Edite as linhas finais de 'minha_pesquisa.txt' e rode em uma pasta nova:
#        python main.py --keywords minha_pesquisa.txt --output-dir saida_pesquisa
#
#   4) Escolha de BLOCOS gratuitos (--bloco) conforme sua area:
#      - Padrao (--bloco geral): OpenAlex, Crossref, DOAJ, OpenAIRE, Oasisbr,
#        BDTD e LA Referencia + repositorios OAI-PMH configurados.
#      - Area da Saude:     python main.py --keywords saude.txt --bloco saude --output-dir out_saude
#      - Area da Educacao:  python main.py --keywords edu.txt --bloco educacao --output-dir out_edu
#      - Preprints (STEM):  python main.py --keywords stem.txt --bloco preprints --output-dir out_pre
#      - Datasets / DOIs:   python main.py --keywords dados.txt --bloco dados --output-dir out_dados
#      - So Brasil/LatAm:   python main.py --keywords br.txt --bloco brasil --output-dir out_br
#      - Modo super rapido (pula repositorios OAI-PMH): adicione --no-oai ao final.
#
#   5) Resultados gerados dentro da pasta de saida (padrao: output/):
#      - resultados_busca.xlsx  -> Planilha Excel pronta (10 colunas limpas)
#      - resultados_busca.csv   -> Tabela aberta (UTF-8) para Excel/R/Python
#      - auditoria_apis.log     -> Relatorio de cada base + Resumo Final de Totais
#      - checkpoint_busca.db    -> Banco SQLite (se cair a net, rode o mesmo comando
#                                  de novo que ele retoma de onde parou!)
#
# ------------------------------------------------------------------------------
# PARTE 3: COMO MONTAR BOAS BUSCAS (LIMITES DAS BASES, SINTAXE E DORKS)
# ------------------------------------------------------------------------------
# Formato de cada linha de busca na Parte 4:
#   NOME_DO_EIXO | expressao de busca
#   (O prefixo 'NOME_DO_EIXO |' e opcional, mas organiza a coluna Query_Origem!)
#
# [A] LIMITES IMPORTANTES DE TAMANHO E PALAVRAS (LEIA ANTES DE ESCREVER!)
#   - Tamanho ideal por linha: 2 a 5 termos/frases (ate ~180 caracteres).
#   - NAO crie linhas gigantes com 15 ou 20 sinonimos com OR! Linhas enormes
#     estouram o limite de URL das APIs ou derrubam a qualidade dos resultados.
#   - Em vez de 1 linha gigante, divida em 3 ou 4 linhas curtas por subtema!
#   - Como o motor adapta automaticamente cada linha para as diferentes bases:
#       * DOAJ: envia a busca dentro do endereco URL; o motor resume para ate
#         4 termos principais e remove barras '/' e dois-pontos ':' para evitar erro.
#       * Crossref, Europe PMC, ERIC, arXiv e OpenAIRE: funcionam melhor com
#         termos positivos objetivos; o motor remove clausulas 'NOT ...' antes de
#         enviar para que palavras excluidas nao contaminem a busca livre.
#
# [B] OPERADORES QUE FUNCIONAM BEM NAS BASES ACADEMICAS
#   1) ASPAS DUPLAS ("...") -> Exige a frase exata (palavras juntas):
#      "ciencia aberta"
#   2) AND -> Obriga os dois conceitos a aparecerem (afunila e reduz ruido):
#      "inteligencia artificial" AND "ensino superior"
#   3) OR -> Aceita qualquer sinonimo (use 2 a 4 por grupo):
#      "evasao escolar" OR "abandono universitario"
#   4) PARENTESES SIMPLES (...) -> Agrupa sinonimos antes de cruzar com AND:
#      ("mudanca climatica" OR "climate change") AND "agricultura"
#   5) NOT -> Remove termos indesejados da pontuacao e de bases booleanas:
#      "smart city" AND governance NOT "video game"
#   6) BUSCA BILINGUE (PT + EN) -> Bases globais (OpenAlex, Crossref, DOAJ,
#      OpenAIRE) tem muito mais artigos em ingles; bases nacionais (Oasisbr,
#      BDTD, LA Referencia) tem muito em portugues. Crie linhas em ambos os idiomas!
#
# [C] O QUE NAO USAR ("DORKS" PROIBIDOS NAS APIS ACADEMICAS)
#   - NAO use dorks de buscador web (Google): 'site:.edu.br', 'filetype:pdf',
#     'inurl:', 'intitle:', 'ext:'. As APIs academicas NAO entendem esses
#     comandos e vao retornar zero resultados!
#   - NAO use caracteres especiais como '/', '\\', ':', ';' ou excesso de '*'.
#
# ==============================================================================
# PARTE 4: EXEMPLOS PRATICOS PRONTOS (EDITE OU SUBSTITUA ESTAS 4 LINHAS ABAIXO)
# ==============================================================================

EXEMPLO_FRASE_EXATA | "open science" AND "reproducibility"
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


def simplificar_query_doaj(query: str, max_termos: int = 4) -> str:
    """Prepara query segura para o path parameter da API do DOAJ sem quebrar o gateway."""
    termos = extrair_termos_de_query(query)[:max_termos]
    if not termos:
        return re.sub(r"[:/\\]+", " ", query).strip()
    q_simples = " OR ".join(f'"{t}"' if " " in t else t for t in termos)
    return re.sub(r"[:/\\]+", " ", q_simples).strip()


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
