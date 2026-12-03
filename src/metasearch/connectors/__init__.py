from typing import Any, Callable, Dict, List, Optional, Tuple
import re

from metasearch.connectors.arxiv import consultar_arxiv
from metasearch.connectors.bdtd import consultar_bdtd_ibict
from metasearch.connectors.crossref import consultar_crossref
from metasearch.connectors.datacite import consultar_datacite
from metasearch.connectors.dataverse import consultar_dataverse
from metasearch.connectors.doaj import consultar_doaj
from metasearch.connectors.eric import consultar_eric
from metasearch.connectors.europe_pmc import consultar_europe_pmc
from metasearch.connectors.la_referencia import consultar_la_referencia
from metasearch.connectors.oasisbr import consultar_oasisbr_ibict
from metasearch.connectors.openaire import consultar_openaire
from metasearch.connectors.openalex import consultar_openalex
from metasearch.connectors.pubmed import consultar_pubmed
from metasearch.connectors.zenodo import consultar_zenodo

# Módulos legados mantidos para importação/testes específicos
from metasearch.connectors.brcris import consultar_brcris_ibict
from metasearch.connectors.hal import consultar_hal_ccsd
from metasearch.connectors.scielo import consultar_scielo

# 14 Bases REST 100% Ativas e Verificadas em Produção (Zero Chaves de API)
CONECTORES_DISPONIVEIS: Dict[str, Callable] = {
    "openalex": consultar_openalex,
    "crossref": consultar_crossref,
    "doaj": consultar_doaj,
    "openaire": consultar_openaire,
    "zenodo": consultar_zenodo,
    "dataverse": consultar_dataverse,
    "oasisbr": consultar_oasisbr_ibict,
    "bdtd": consultar_bdtd_ibict,
    "la_referencia": consultar_la_referencia,
    "pubmed": consultar_pubmed,
    "europe_pmc": consultar_europe_pmc,
    "eric": consultar_eric,
    "arxiv": consultar_arxiv,
    "datacite": consultar_datacite,
    # Legadas (preservadas no catálogo caso invocadas diretamente por nome)
    "scielo": consultar_scielo,
    "brcris": consultar_brcris_ibict,
    "hal": consultar_hal_ccsd,
}

# Lista padrão ativa (14 bases ativas)
BASES_ATIVAS_PADRAO: List[str] = [
    "openalex", "crossref", "doaj", "openaire", "zenodo", "dataverse",
    "la_referencia", "bdtd", "oasisbr", "pubmed", "europe_pmc", "eric",
    "arxiv", "datacite",
]

BLOCOS_CONECTORES: Dict[str, List[str]] = {
    "geral": [
        "openalex", "crossref", "doaj", "openaire", "zenodo", "dataverse",
        "la_referencia", "bdtd", "oasisbr",
    ],
    "brasil": [
        "bdtd", "oasisbr", "la_referencia",
    ],
    "saude": [
        "pubmed", "europe_pmc", "openalex", "doaj",
    ],
    "educacao": [
        "eric", "openalex", "doaj", "bdtd", "oasisbr",
    ],
    "exatas": [
        "arxiv", "datacite", "openalex",
    ],
    "todos": list(BASES_ATIVAS_PADRAO),
}

SUBGRUPOS_CONECTORES: Dict[str, Dict[str, Any]] = {
    "1a": {
        "grupo": "geral",
        "nome": "Globais Abertas",
        "apis": ["openalex", "crossref", "doaj", "openaire", "zenodo", "dataverse"],
        "inclui_oai": False,
    },
    "1b": {
        "grupo": "geral",
        "nome": "Brasil & LatAm (Geral)",
        "apis": ["la_referencia", "bdtd", "oasisbr"],
        "inclui_oai": False,
    },
    "2a": {
        "grupo": "brasil",
        "nome": "Portais Nacionais/LatAm (Ativos)",
        "apis": ["bdtd", "oasisbr", "la_referencia"],
        "inclui_oai": False,
    },
    "2b": {
        "grupo": "brasil",
        "nome": "Repositórios Universitários (OAI-PMH)",
        "apis": [],
        "inclui_oai": True,
    },
    "3a": {
        "grupo": "saude",
        "nome": "Saúde & Biomedicina",
        "apis": ["pubmed", "europe_pmc"],
        "inclui_oai": False,
    },
    "3b": {
        "grupo": "saude",
        "nome": "Apoio Multidisciplinar (Saúde)",
        "apis": ["openalex", "doaj"],
        "inclui_oai": False,
    },
    "4a": {
        "grupo": "educacao",
        "nome": "Educação Especializada (ERIC)",
        "apis": ["eric"],
        "inclui_oai": False,
    },
    "4b": {
        "grupo": "educacao",
        "nome": "Apoio Aberto (Educação)",
        "apis": ["openalex", "doaj", "bdtd", "oasisbr"],
        "inclui_oai": False,
    },
    "5a": {
        "grupo": "exatas",
        "nome": "Preprints & Datasets",
        "apis": ["arxiv", "datacite"],
        "inclui_oai": False,
    },
    "5b": {
        "grupo": "exatas",
        "nome": "Apoio Multidisciplinar (Exatas)",
        "apis": ["openalex"],
        "inclui_oai": False,
    },
}

ATALHOS_GRUPOS: Dict[str, Tuple[str, List[str]]] = {
    "1": ("geral", ["1a", "1b"]),
    "geral": ("geral", ["1a", "1b"]),
    "2": ("brasil", ["2a", "2b"]),
    "brasil": ("brasil", ["2a", "2b"]),
    "3": ("saude", ["3a", "3b"]),
    "saude": ("saude", ["3a", "3b"]),
    "4": ("educacao", ["4a", "4b"]),
    "educacao": ("educacao", ["4a", "4b"]),
    "5": ("exatas", ["5a", "5b"]),
    "exatas": ("exatas", ["5a", "5b"]),
}


def resolver_selecao_combinada(expressao: str) -> Tuple[List[str], bool, List[str]]:
    texto = (expressao or "").strip().lower() or "geral"
    tokens = [t for t in re.split(r"[,+;\s]+", texto) if t]

    selecionadas: List[str] = []
    exclusoes: List[str] = []
    usar_oai = False
    excluir_oai = False
    etiquetas: List[str] = []

    def _add_api(nome: str) -> None:
        if nome in CONECTORES_DISPONIVEIS and nome not in selecionadas:
            selecionadas.append(nome)

    for tok in tokens:
        negativo = tok.startswith("-")
        alvo = tok[1:] if negativo else tok
        if not alvo:
            raise ValueError(f"Token inválido: '{tok}'")

        if alvo in ("6", "todos"):
            if negativo:
                raise ValueError("Não é possível usar '-todos'.")
            for a in BLOCOS_CONECTORES["todos"]:
                _add_api(a)
            usar_oai = True
            if "todos" not in etiquetas:
                etiquetas.append("todos")
        elif alvo in ATALHOS_GRUPOS:
            nome_grp, subs = ATALHOS_GRUPOS[alvo]
            for s_cod in subs:
                sub = SUBGRUPOS_CONECTORES[s_cod]
                if negativo:
                    exclusoes.extend(sub["apis"])
                    if sub["inclui_oai"]:
                        excluir_oai = True
                else:
                    for a in sub["apis"]:
                        _add_api(a)
                    if sub["inclui_oai"]:
                        usar_oai = True
            if not negativo and nome_grp not in etiquetas:
                etiquetas.append(nome_grp)
        elif alvo in SUBGRUPOS_CONECTORES:
            sub = SUBGRUPOS_CONECTORES[alvo]
            if negativo:
                exclusoes.extend(sub["apis"])
                if sub["inclui_oai"]:
                    excluir_oai = True
            else:
                for a in sub["apis"]:
                    _add_api(a)
                if sub["inclui_oai"]:
                    usar_oai = True
                if alvo not in etiquetas:
                    etiquetas.append(alvo)
        elif alvo in CONECTORES_DISPONIVEIS:
            if negativo:
                exclusoes.append(alvo)
            else:
                _add_api(alvo)
                if alvo not in etiquetas:
                    etiquetas.append(alvo)
        elif alvo == "oai":
            if negativo:
                excluir_oai = True
            else:
                usar_oai = True
                if "2b" not in etiquetas:
                    etiquetas.append("2b")
        else:
            raise ValueError(
                f"Opção '{tok}' não reconhecida. Use códigos conforme a Etapa 1.1: grupos (1 a 6 ou nomes), subgrupos (1a..5b) ou nomes de bases."
            )

    finais = [a for a in selecionadas if a not in exclusoes]
    if excluir_oai:
        usar_oai = False
    if not finais and not usar_oai:
        raise ValueError("Nenhuma base restou após aplicar as exclusões.")
    return finais, usar_oai, (etiquetas or ["personalizado"])


def filtrar_itens_por_entrada(itens: List[str], expressao: str) -> List[str]:
    texto = (expressao or "").strip()
    if not texto:
        return list(itens)

    tokens = [t for t in re.split(r"[,;\s]+", texto) if t]
    mapa_lower = {item.lower(): item for item in itens}
    eh_exclusao = all(t.startswith("-") for t in tokens)
    eh_inclusao = all(not t.startswith("-") for t in tokens)
    if not (eh_exclusao or eh_inclusao):
        raise ValueError("Não misture inclusão e remoção ('-') no mesmo filtro. Escolha só manter ou só remover.")

    alvos: List[str] = []
    for tok in tokens:
        bruto = tok[1:] if tok.startswith("-") else tok
        if bruto.isdigit():
            idx = int(bruto)
            if idx < 1 or idx > len(itens):
                raise ValueError(f"Número fora da lista: {idx} (use 1 a {len(itens)}).")
            escolhido = itens[idx - 1]
        else:
            chave = bruto.lower()
            if chave not in mapa_lower:
                raise ValueError(f"Item '{bruto}' não está na lista atual.")
            escolhido = mapa_lower[chave]
        if escolhido not in alvos:
            alvos.append(escolhido)

    if eh_exclusao:
        restantes = [i for i in itens if i not in alvos]
        if not restantes:
            raise ValueError("Você removeu todos os itens da lista.")
        return restantes

    return alvos


def resolver_conectores(apis_selecionadas: Optional[List[str]] = None, bloco: str = "geral") -> List[str]:
    if apis_selecionadas is not None:
        return [a for a in apis_selecionadas if a in CONECTORES_DISPONIVEIS]
    if bloco in BLOCOS_CONECTORES:
        return list(BLOCOS_CONECTORES[bloco])
    apis, _, _ = resolver_selecao_combinada(bloco)
    return apis
