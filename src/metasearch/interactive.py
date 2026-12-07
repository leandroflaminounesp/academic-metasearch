from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
import os
import shutil
import subprocess
import sys

from metasearch.config import Settings
from metasearch.connectors import (
    BASES_ATIVAS_PADRAO,
    SUBGRUPOS_CONECTORES,
    filtrar_itens_por_entrada,
    resolver_selecao_combinada,
)
from metasearch.loaders import (
    OaiEndpoint,
    QueryItem,
    TEMPLATE_KEYWORDS_TXT,
    carregar_domain_profile,
    carregar_keywords_txt,
    carregar_oai_endpoints_txt,
    criar_workspace_pesquisa,
    extrair_termos_de_query,
    extrair_termos_not,
    normalizar_nome_pesquisa,
)
from metasearch.pipeline import BarraProgressoVisual, _ativar_cores_ansi_windows, executar_pipeline
from metasearch.query_adapter import (
    construir_mapa_queries_por_api,
    filtrar_apis_por_idioma,
)
from metasearch.query_builder import (
    LARGURA_QUADRO,
    desenhar_quadro,
    desenhar_quadro_multi,
    executar_construtor_guiado,
    exibir_erro_etapa,
    input_campo_setas,
    input_sn,
    transicao_etapa,
    vis_len,
)
from metasearch.resilience import verificar_conexao_internet
from metasearch.storage import limpar_resultados_pasta


def _eh_wsl() -> bool:
    proc = Path("/proc/version")
    if proc.exists():
        return "microsoft" in proc.read_text(encoding="utf-8", errors="ignore").lower()
    return False


def abrir_arquivo_editor(caminho: Path) -> bool:
    caminho_abs = caminho.resolve()
    try:
        if sys.platform == "win32":
            os.startfile(str(caminho_abs))
            return True
        if _eh_wsl():
            if shutil.which("wslpath") and shutil.which("notepad.exe"):
                win_path = subprocess.check_output(
                    ["wslpath", "-w", str(caminho_abs)], text=True
                ).strip()
                subprocess.Popen(["notepad.exe", win_path])
                return True
            if shutil.which("code"):
                subprocess.Popen(["code", str(caminho_abs)])
                return True
        if sys.platform == "darwin":
            if shutil.which("open"):
                subprocess.Popen(["open", "-a", "TextEdit", str(caminho_abs)])
                return True
        if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
            for cmd in ("xdg-open", "gedit", "kate", "mousepad"):
                if shutil.which(cmd):
                    subprocess.Popen([cmd, str(caminho_abs)])
                    return True
        if shutil.which("code"):
            subprocess.Popen(["code", str(caminho_abs)])
            return True
    except Exception:
        pass
    return False


def abrir_pasta_saida(pasta: Path) -> None:
    pasta_abs = pasta.resolve()
    try:
        if sys.platform == "win32":
            os.startfile(str(pasta_abs))
        elif _eh_wsl() and shutil.which("explorer.exe") and shutil.which("wslpath"):
            win_path = subprocess.check_output(
                ["wslpath", "-w", str(pasta_abs)], text=True
            ).strip()
            subprocess.Popen(["explorer.exe", win_path])
        elif sys.platform == "darwin" and shutil.which("open"):
            subprocess.Popen(["open", str(pasta_abs)])
        elif os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
            if shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", str(pasta_abs)])
    except Exception:
        pass


def _carregar_oai_padrao() -> List[OaiEndpoint]:
    oai_local = Path("data/oai_endpoints.example.txt")
    oai_repo = Path(__file__).resolve().parent.parent.parent / "data" / "oai_endpoints.example.txt"
    oai_file = oai_local if oai_local.exists() else oai_repo
    return carregar_oai_endpoints_txt(oai_file)


@dataclass
class _EstadoAssistente:
    apis_base_grupo: List[str] = field(default_factory=list)
    oai_base_grupo: List[OaiEndpoint] = field(default_factory=list)
    etiquetas: List[str] = field(default_factory=list)
    apis_sel: List[str] = field(default_factory=list)
    oai_sel: List[OaiEndpoint] = field(default_factory=list)
    bloco_label: str = "geral"
    passou_por_1_2b: bool = False
    etapa1_1_confirmada: bool = False
    etapa1_final_confirmada: bool = False

    nome_pesquisa: str = ""
    pasta_pesquisa: Path = Path("pesquisas")
    caminho_txt: Path = Path("DESCRITORES_MODELO.txt")
    etapa2_confirmada: bool = False

    academic_email: str = ""
    etapa3_confirmada: bool = False

    queries_com_idioma: Optional[List[Tuple[QueryItem, str]]] = None
    etapa4_1_confirmada: bool = False
    queries_finais: List[QueryItem] = field(default_factory=list)


_NOMES_ETAPAS = {
    "0": "Etapa 0 (Início)",
    "1.1": "Etapa 1.1 (Grupos e Bases)",
    "1.2a": "Etapa 1.2a (Fontes Ativas)",
    "1.2b": "Etapa 1.2b (Filtro Numérico)",
    "2": "Etapa 2 (Identificação da Pesquisa)",
    "3": "Etapa 3 (Identificação Acadêmica)",
    "4.1": "Etapa 4.1 (Definição das Buscas)",
    "4.2": "Etapa 4.2 (Pré-Visualização)",
}

_RANK_ETAPAS = {"0": 0, "1.1": 1, "1.2a": 2, "1.2b": 3, "2": 4, "3": 5, "4.1": 6, "4.2": 7}


def _checkpoints_afetados(est: _EstadoAssistente, alvo: str) -> List[str]:
    afetados: List[str] = []
    if alvo in ("0", "1.1") and est.etapa1_1_confirmada:
        afetados.append(_NOMES_ETAPAS["1.1"])
    if alvo in ("0", "1.1", "1.2a", "1.2b"):
        if est.passou_por_1_2b:
            afetados.append(_NOMES_ETAPAS["1.2b"])
        if est.etapa1_final_confirmada:
            afetados.append(_NOMES_ETAPAS["1.2a"])
    if alvo in ("0", "1.1", "1.2a", "1.2b", "2") and est.etapa2_confirmada:
        afetados.append(_NOMES_ETAPAS["2"])
    if alvo in ("0", "1.1", "1.2a", "1.2b", "2", "3") and est.etapa3_confirmada:
        afetados.append(_NOMES_ETAPAS["3"])
    if alvo in ("0", "1.1", "1.2a", "1.2b", "2", "3", "4.1") and est.etapa4_1_confirmada:
        afetados.append(_NOMES_ETAPAS["4.1"])
    if est.queries_finais:
        afetados.append(_NOMES_ETAPAS["4.2"])
    return afetados


def _zerar_estado_a_partir(est: _EstadoAssistente, alvo: str) -> None:
    if alvo in ("0", "1.1"):
        est.apis_base_grupo = []
        est.oai_base_grupo = []
        est.etiquetas = []
        est.apis_sel = []
        est.oai_sel = []
        est.bloco_label = "geral"
        est.passou_por_1_2b = False
        est.etapa1_1_confirmada = False
        est.etapa1_final_confirmada = False
    elif alvo in ("1.2a", "1.2b"):
        est.apis_sel = list(est.apis_base_grupo)
        est.oai_sel = list(est.oai_base_grupo)
        est.passou_por_1_2b = False
        est.etapa1_final_confirmada = False

    if alvo in ("0", "1.1", "1.2a", "1.2b", "2"):
        est.nome_pesquisa = ""
        est.pasta_pesquisa = Path("pesquisas")
        est.caminho_txt = Path("DESCRITORES_MODELO.txt")
        est.etapa2_confirmada = False

    if alvo in ("0", "1.1", "1.2a", "1.2b", "2", "3"):
        est.academic_email = ""
        est.etapa3_confirmada = False

    if alvo in ("0", "1.1", "1.2a", "1.2b", "2", "3", "4.1"):
        est.queries_com_idioma = None
        est.etapa4_1_confirmada = False
        est.queries_finais = []

    if alvo == "4.2":
        est.queries_finais = []


def _secao_navegacao_dupla(etapa_atual: str, passou_por_1_2b: bool) -> Tuple[List[str], Dict[str, str]]:
    """
    Constrói linhas limpas para o bloco separado de navegação regressiva:
    sem números 1)/2) que confundam com o menu, com atalhos destacados por cor.
    """
    A = BarraProgressoVisual.AMARELO
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    VERM = "\033[91m"

    mapa: Dict[str, str] = {}

    if etapa_atual == "1.1":
        mapa["v"] = "0"
        mapa["v0"] = "0"
        return [f"• Retorno imediato : {A}{N}[v]{R} ou {VERM}{N}[v0]{R} Voltar para o Início"], mapa

    imed_cfg = {
        "1.2a": ("1.1", f"{A}{N}[v]{R} Voltar para Etapa 1.1"),
        "1.2b": ("1.2a", f"{A}{N}[v]{R} Voltar para Etapa 1.2a"),
        "2": (
            ("1.2b", f"{A}{N}[v]{R} Voltar para Etapa 1.2b (Filtro Numérico usado antes)")
            if passou_por_1_2b
            else ("1.2a", f"{A}{N}[v]{R} Voltar para Etapa 1.2a")
        ),
        "3": ("2", f"{A}{N}[v]{R} Voltar para Etapa 2"),
        "4.1": ("3", f"{A}{N}[v]{R} Voltar para Etapa 3"),
        "4.2": ("4.1", f"{A}{N}[v]{R} Voltar para Etapa 4.1"),
    }
    alvo_imed, txt_imed = imed_cfg[etapa_atual]
    mapa["v"] = alvo_imed
    linhas: List[str] = [f"• Retorno imediato : {txt_imed}"]

    candidatos: List[Tuple[str, str, str]] = [
        ("v4", "4.1", "Etapa 4.1"),
        ("v3", "3", "Etapa 3"),
        ("v2", "2", "Etapa 2"),
    ]
    if passou_por_1_2b:
        candidatos.append(("v1b", "1.2b", "Etapa 1.2b"))
    candidatos.extend([
        ("v1a", "1.2a", "Etapa 1.2a"),
        ("v1", "1.1", "Etapa 1.1"),
        ("v0", "0", "Início (zera tudo)"),
    ])

    rank_atual = _RANK_ETAPAS[etapa_atual]
    rank_imed = _RANK_ETAPAS[alvo_imed]
    saltos_vis: List[str] = []

    for cod, dest, nome in candidatos:
        if _RANK_ETAPAS[dest] < rank_atual:
            mapa[cod] = dest
        if _RANK_ETAPAS[dest] < rank_imed:
            cor_cod = VERM if cod == "v0" else C
            saltos_vis.append(f"{cor_cod}{N}[{cod}]{R} {nome}")

    if saltos_vis:
        rotulo_s = "• Reiniciar tudo   : " if len(saltos_vis) == 1 and "v0" in saltos_vis[0] else "• Outras voltas    : "
        linhas.append(rotulo_s + "  |  ".join(saltos_vis[:3]))
        if len(saltos_vis) > 3:
            linhas.append("                     " + "  |  ".join(saltos_vis[3:]))

    return linhas, mapa


def _tentar_navegar(
    entrada: str,
    etapa_atual: str,
    est: _EstadoAssistente,
    mapa_nav: Dict[str, str],
) -> Optional[str]:
    A = BarraProgressoVisual.AMARELO
    R = BarraProgressoVisual.RESET
    cmd = entrada.strip().lower()
    if cmd in ("voltar", "<"):
        cmd = "v"
    if cmd not in mapa_nav:
        return None

    alvo = mapa_nav[cmd]
    afetados = _checkpoints_afetados(est, alvo)
    nome_alvo = _NOMES_ETAPAS.get(alvo, alvo)

    if afetados:
        print(f"\n  {A}[LIMPEZA DE CHECKPOINTS]{R} Voltar para {nome_alvo} vai zerar: {', '.join(afetados)}.")
        conf = input_sn(
            f"Confirmar retorno para {nome_alvo} (limpando as etapas listadas)?",
            etapa_nome=f"NAVEGAÇÃO ({_NOMES_ETAPAS[etapa_atual].upper()})",
        )
        if conf != "s":
            transicao_etapa(f"Retorno cancelado. Permanecendo em {_NOMES_ETAPAS[etapa_atual]}...", cor=A)
            return "__FICAR__"

    _zerar_estado_a_partir(est, alvo)
    msg_limp = f" (checkpoints limpos: {', '.join(afetados)})" if afetados else ""
    transicao_etapa(f"Retornando para {nome_alvo}{msg_limp}...", cor=A)
    return alvo


def exibir_boas_vindas(online: bool, status_rede: str) -> None:
    _ativar_cores_ansi_windows()
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    VERM = "\033[91m"

    oai_lista = _carregar_oai_padrao()
    oai_nomes = ", ".join(ep.codigo for ep in oai_lista) if oai_lista else "nenhum configurado"
    badge_rede = f"{V}[ONLINE]{R}" if online else f"{VERM}[OFFLINE]{R}"

    titulo_esq = f"{N}MOTOR FEDERADO DE BUSCA ACADÊMICA{R}"
    status_dir = f"Status: {badge_rede}"
    pad_cab = max((LARGURA_QUADRO - 4) - vis_len(titulo_esq) - vis_len(status_dir), 1)

    secao_cabecalho = [
        f"{titulo_esq}{' ' * pad_cab}{status_dir}",
        "Consulte diversas bases científicas gratuitas ao mesmo tempo e receba resultados organizados.",
        "Zero chaves de API  |  100% Fontes Abertas  |  Deduplicação Híbrida  |  Auditoria E01-E08",
    ]

    secao_grupos = [
        f"{N}GRUPOS DISPONÍVEIS E SUBGRUPOS{R}",
        "",
        f"{A}[1] geral{R} (9 bases) — Literatura mundial aberta e multidisciplinar:",
        f"    {C}• 1a Globais (6)  :{R} {', '.join(SUBGRUPOS_CONECTORES['1a']['apis'])}",
        f"    {C}• 1b LatAm/BR (3) :{R} {', '.join(SUBGRUPOS_CONECTORES['1b']['apis'])}",
        "",
        f"{A}[2] brasil{R} (2 subgrupos) — Teses, dissertações e produção nacional/latino-americana:",
        f"    {C}• 2a Portais (3)  :{R} {', '.join(SUBGRUPOS_CONECTORES['2a']['apis'])}",
        f"    {C}• 2b OAI-PMH (4)  :{R} {oai_nomes}",
        "",
        f"{A}[3] saude{R} (4 bases) — Medicina, saúde pública e ciências da vida:",
        f"    {C}• 3a Saúde (2)    :{R} {', '.join(SUBGRUPOS_CONECTORES['3a']['apis'])}  |  {C}3b Apoio (2):{R} {', '.join(SUBGRUPOS_CONECTORES['3b']['apis'])}",
        "",
        f"{A}[4] educacao{R} (5 bases) — Educação, ensino, pedagogia e políticas públicas:",
        f"    {C}• 4a Educação (1) :{R} {', '.join(SUBGRUPOS_CONECTORES['4a']['apis'])}  |  {C}4b Apoio (4):{R} {', '.join(SUBGRUPOS_CONECTORES['4b']['apis'])}",
        "",
        f"{A}[5] exatas (3 bases){R} — Computação, engenharias, física, preprints e dados:",
        f"    {C}• 5a Preprints (2):{R} {', '.join(SUBGRUPOS_CONECTORES['5a']['apis'])}  |  {C}5b Apoio (1):{R} {', '.join(SUBGRUPOS_CONECTORES['5b']['apis'])}",
        "",
        f"{A}[6] todos{R} (18 fontes ativas) — Varredura completa (14 bases diretas + 4 OAI-PMH).",
    ]

    secao_glossario = [
        f"{N}O QUE CADA BASE E REPOSITÓRIO COBRE (GUIA OBJETIVO){R}",
        f"{C}• openalex      :{R} Base aberta global (artigos, livros, teses e citações em todas as áreas)",
        f"{C}• crossref      :{R} Registro oficial de DOIs e artigos de revistas, livros e eventos",
        f"{C}• doaj          :{R} Diretório global de revistas gratuitas avaliadas por especialistas",
        f"{C}• openaire      :{R} Rede europeia de pesquisas financiadas, artigos e repositórios abertos",
        f"{C}• zenodo        :{R} Repositório multidisciplinar aberto para artigos, relatórios e dados",
        f"{C}• dataverse     :{R} Repositório de conjuntos de dados e materiais de pesquisa (Harvard)",
        f"{C}• bdtd          :{R} Biblioteca nacional de teses e dissertações brasileiras (IBICT)",
        f"{C}• oasisbr       :{R} Portal brasileiro de artigos, teses e dados científicos abertos",
        f"{C}• la_referencia :{R} Rede da América Latina com artigos e teses (Português e Espanhol)",
        f"{C}• pubmed / epmc :{R} Principais bases mundiais de Medicina, Saúde e Ciências da Vida",
        f"{C}• eric          :{R} Principal base internacional sobre Educação, ensino e escolas",
        f"{C}• arxiv         :{R} Repositório de artigos recentes (preprints) em Exatas e Computação",
        f"{C}• datacite      :{R} Índice internacional de DOIs para dados e códigos de pesquisa",
        f"{C}• OAI-PMH (4)   :{R} Colheita direta nos acervos da UNESP, IPEA, UNICAMP e DIALNET",
    ]

    desenhar_quadro_multi(
        [secao_cabecalho, secao_grupos, secao_glossario],
        cor_borda=A,
        largura=LARGURA_QUADRO,
    )


def _exibir_fontes_unificadas(
    apis_base: List[str],
    oai_base: List[OaiEndpoint],
    apis_ativas: List[str],
    oai_ativos: List[OaiEndpoint],
    mostrar_todas_marcadas: bool = False,
    selecao_label: str = "",
    secoes_extras: Optional[List[List[str]]] = None,
) -> List[Tuple[str, str]]:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    CINZA = BarraProgressoVisual.CINZA
    MAG = "\033[95m"

    oai_codigos_ativos = {ep.codigo for ep in oai_ativos}
    mapa_seq: List[Tuple[str, str]] = []

    rest_show = list(apis_base) if mostrar_todas_marcadas else list(apis_ativas)
    oai_show = [ep.codigo for ep in oai_base] if mostrar_todas_marcadas else [ep.codigo for ep in oai_ativos]

    total_ativas = len(apis_ativas) + len(oai_ativos)
    sel_txt = selecao_label or "personalizado"
    if mostrar_todas_marcadas:
        sub_titulo = f"{MAG}{N}[ETAPA 1.2b — FILTRO NUMÉRICO DAS FONTES]{R}  Seleção: {A}{sel_txt}{R} ({len(apis_base) + len(oai_base)} disp.)"
    else:
        sub_titulo = f"{V}{N}[ETAPA 1.2a — FONTES ATIVAS E RESUMO]{R}  Seleção: {A}{sel_txt}{R}"

    linha_contagem = f"Fontes ativas ({V}{total_ativas}{R} = {len(apis_ativas)} bases diretas + {len(oai_ativos)} repositórios OAI-PMH):"
    secao_topo = [sub_titulo, linha_contagem]
    linhas_corpo: List[str] = []

    num = 1
    tem_ambos = bool(rest_show and oai_show)
    if rest_show:
        if tem_ambos:
            linhas_corpo.append(f"{C}Bases de Busca Direta ({sel_txt}):{R}")
        rest_itens = []
        for nome in rest_show:
            ativo = nome in apis_ativas
            cor_num = V if ativo else CINZA
            rest_itens.append((f"{cor_num}{num:>2}.{R} {nome:<18}", ("rest", nome)))
            num += 1

        n_linhas = (len(rest_itens) + 2) // 3
        for r in range(n_linhas):
            cols_txt = []
            for col in range(3):
                idx = col * n_linhas + r
                if idx < len(rest_itens):
                    cols_txt.append(rest_itens[idx][0])
            linhas_corpo.append("  " + "   ".join(cols_txt))
        for _, par in rest_itens:
            mapa_seq.append(par)

    if oai_show:
        if linhas_corpo:
            linhas_corpo.append("")
        linhas_corpo.append(f"{A}Repositórios Universitários OAI-PMH (colheita de catálogo):{R}")
        oai_itens = []
        for cod in oai_show:
            ativo = cod in oai_codigos_ativos
            cor_num = A if ativo else CINZA
            oai_itens.append((f"{cor_num}{num:>2}.{R} {cod:<22}", ("oai", cod)))
            num += 1

        n_linhas_oai = (len(oai_itens) + 1) // 2
        for r in range(n_linhas_oai):
            cols_txt = []
            for col in range(2):
                idx = col * n_linhas_oai + r
                if idx < len(oai_itens):
                    cols_txt.append(oai_itens[idx][0])
            linhas_corpo.append("  " + "   ".join(cols_txt))
        for _, par in oai_itens:
            mapa_seq.append(par)

    secoes = [secao_topo, linhas_corpo]
    if mostrar_todas_marcadas and mapa_seq:
        primeiro = mapa_seq[0][1]
        linhas_ex = [
            f"{MAG}{N}O QUE DIGITAR AGORA (EXEMPLOS DE FILTRO — números de 1 a {len(mapa_seq)}):{R}",
            f"  • Manter apenas 1 base  : digite {C}{N}1{R} (mantém só '{primeiro}')",
        ]
        if len(mapa_seq) >= 3:
            nomes_3 = ", ".join(cd for _, cd in mapa_seq[:3])
            linhas_ex.append(f"  • Manter um conjunto    : digite {C}{N}1, 2, 3{R} (mantém: {nomes_3})")
        elif len(mapa_seq) == 2:
            nomes_2 = ", ".join(cd for _, cd in mapa_seq[:2])
            linhas_ex.append(f"  • Manter específicas    : digite {C}{N}1, 2{R} (mantém: {nomes_2})")
        if len(mapa_seq) >= 2:
            linhas_ex.append(f"  • Remover 1 indesejada  : digite {A}{N}-2{R} (tira '{mapa_seq[1][1]}' e mantém o resto)")
        if len(mapa_seq) >= 4:
            linhas_ex.append(f"  • Remover várias juntas : digite {A}{N}-2, -4{R} (tira '{mapa_seq[1][1]}' e '{mapa_seq[3][1]}')")
        secoes.append(linhas_ex)

    if secoes_extras:
        secoes.extend(secoes_extras)

    desenhar_quadro_multi(
        secoes,
        cor_borda=MAG if mostrar_todas_marcadas else V,
        largura=LARGURA_QUADRO,
    )
    return mapa_seq


def _salvar_queries_no_txt(caminho_txt: Path, queries_com_idioma: List[Tuple[QueryItem, str]]) -> None:
    cabecalho = TEMPLATE_KEYWORDS_TXT.split("# >>> ALTERE AQUI", 1)[0].rstrip()
    linhas = [
        cabecalho,
        "# ==============================================================================",
        "# >>> DESCRITORES APROVADOS PARA ESTA PESQUISA <<<",
        "# ==============================================================================",
        "",
    ]
    for qi, _ in queries_com_idioma:
        linhas.append(f"{qi.eixo} | {qi.query_canonica}")
    caminho_txt.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _previsualizar_e_personalizar_por_indexer(
    est: _EstadoAssistente,
) -> Tuple[str, List[QueryItem], List[Tuple[QueryItem, str]]]:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    CINZA = BarraProgressoVisual.CINZA
    VERM = "\033[91m"

    lista_q = list(est.queries_com_idioma or [])
    apis_sel = list(est.apis_sel)

    def _reconstruir_estado():
        est_map = []
        for qi, idioma in lista_q:
            apis_alvo = filtrar_apis_por_idioma(apis_sel, idioma) if apis_sel else []
            mapa = construir_mapa_queries_por_api(qi.query_canonica, apis_alvo)
            est_map.append((qi, idioma, apis_alvo, mapa))
        return est_map

    estado = _reconstruir_estado()

    while True:
        linhas_nav, mapa_nav = _secao_navegacao_dupla("4.2", est.passou_por_1_2b)
        desenhar_quadro_multi(
            [
                [f"{A}{N}[ETAPA 4.2 — PRÉ-VISUALIZAÇÃO COMPLETA POR INDEXADOR ({len(estado)} consulta(s))]{R}"],
                [
                    "Exibindo todas as consultas e o formato exato preparado para cada base científica.",
                ],
            ],
            cor_borda=A,
        )

        for idx_q, (qi, _, apis_alvo, mapa) in enumerate(estado, start=1):
            print()
            print(f"  {N}[{idx_q}] {qi.eixo}{R}: {qi.query_canonica}")
            if not apis_alvo:
                print(f"      {C}(Somente OAI-PMH / filtragem local com os termos acima){R}")
                continue
            for api in apis_alvo:
                q_adapt, st, nota = mapa[api]
                cor = V if st == "OK" else (C if st == "ADAPTADA" else VERM)
                print(f"      {cor}[{st:<8}]{R} {api:<14} -> {q_adapt}")
                if st != "OK":
                    print(f"                                   {CINZA}Motivo:{R} {nota}")

        desenhar_quadro(
            f"{A}{N}AÇÕES PRINCIPAIS — PRÉ-VISUALIZAÇÃO ({len(estado)} consulta(s)){R}",
            [
                f"  {V}{N}[1]{R} Aprovar pré-visualização e INICIAR BUSCA agora {CINZA}(ou pressione [Enter]){R}",
                f"  {C}{N}[2]{R} Editar ou EXCLUIR uma busca específica da lista",
                f"  {C}{N}[3]{R} Ajustar expressão apenas para um indexador específico",
            ],
            cor_borda=A,
        )

        escolha = input_campo_setas(
            "Sua escolha na Pré-Visualização (Etapa 4.2):",
            subtitulo="Pressione [Enter] ou digite '1' para iniciar, '2' para editar/excluir, '3' para ajustar indexador.",
            secao_nav=linhas_nav,
        ).strip().lower() or "1"

        destino_nav = _tentar_navegar(escolha, "4.2", est, mapa_nav)
        if destino_nav == "__FICAR__":
            continue
        if destino_nav is not None:
            return f"nav:{destino_nav}", [], lista_q

        if escolha == "2":
            transicao_etapa("Gerenciamento de buscas aberto...", cor=C)
            print()
            print(f"  {N}GERENCIAR BUSCAS GERADAS ({len(estado)}):{R}")
            for idx_q, (qi, _, _, _) in enumerate(estado, start=1):
                print(f"    {idx_q:>2}. {qi.eixo} | {qi.query_canonica}")
            alvo_raw = input_campo_setas(
                "Qual número editar/excluir (ou 'v' para voltar)?",
                subtitulo=f"Digite de 1 a {len(estado)} ou 'v'.",
            ).strip().lower()
            if not alvo_raw:
                exibir_erro_etapa("ETAPA 4.2 (GERENCIAR BUSCAS)", "Entrada vazia (Enter em branco não é permitido).", f"Digite de 1 a {len(estado)} ou 'v'.")
                continue
            if alvo_raw in ("v", "voltar"):
                continue
            if not alvo_raw.isdigit() or not (1 <= int(alvo_raw) <= len(lista_q)):
                exibir_erro_etapa("ETAPA 4.2 (GERENCIAR BUSCAS)", f"Número '{alvo_raw}' inválido.", f"Digite um número de 1 a {len(lista_q)}.")
                continue
            pos = int(alvo_raw) - 1
            qi_sel, idm_sel = lista_q[pos]
            acao_q = input_campo_setas(
                f"Busca {alvo_raw} ('{qi_sel.eixo}'): [E]ditar ou e[X]cluir?",
                subtitulo="Digite 'e' (editar), 'x' (excluir) ou 'v' (cancelar).",
            ).strip().lower()
            if acao_q == "x":
                if len(lista_q) <= 1:
                    exibir_erro_etapa("ETAPA 4.2 (GERENCIAR BUSCAS)", "Não é possível excluir a única busca da lista.", "Edite a expressão com 'e' em vez de excluir.")
                    continue
                if input_sn(f"Confirmar exclusão da busca '{qi_sel.eixo}'?", etapa_nome="ETAPA 4.2") == "s":
                    lista_q.pop(pos)
                    estado = _reconstruir_estado()
                    _salvar_queries_no_txt(est.caminho_txt, lista_q)
                    transicao_etapa(f"Busca '{qi_sel.eixo}' removida! Atualizando Pré-Visualização...", cor=V)
            elif acao_q == "e":
                nova_expr = input_campo_setas(
                    f"Nova expressão para '{qi_sel.eixo}':",
                    subtitulo=f"Atual: {qi_sel.query_canonica}",
                ).strip()
                if not nova_expr:
                    exibir_erro_etapa("ETAPA 4.2 (EDITAR BUSCA)", "Expressão vazia (Enter em branco não é permitido).", "Digite a nova expressão booleana.")
                    continue
                if input_sn(f"Confirmar alteração para '{nova_expr}'?", etapa_nome="ETAPA 4.2") == "s":
                    novo_qi = QueryItem(
                        eixo=qi_sel.eixo,
                        query_canonica=nova_expr,
                        termos_chave=extrair_termos_de_query(nova_expr),
                        termos_not=extrair_termos_not(nova_expr),
                    )
                    lista_q[pos] = (novo_qi, idm_sel)
                    estado = _reconstruir_estado()
                    _salvar_queries_no_txt(est.caminho_txt, lista_q)
                    transicao_etapa(f"Busca '{qi_sel.eixo}' atualizada! Atualizando Pré-Visualização...", cor=V)
            else:
                exibir_erro_etapa("ETAPA 4.2 (GERENCIAR BUSCAS)", f"Ação '{acao_q}' inválida.", "Digite 'e', 'x' ou 'v'.")
            continue

        if escolha == "3":
            if not any(apis for _, _, apis, _ in estado):
                exibir_erro_etapa("ETAPA 4.2 (AJUSTE POR INDEXADOR)", "Não há bases REST selecionadas nesta busca.", "Somente repositórios OAI-PMH estão ativos.")
                continue
            transicao_etapa("Ajuste fino por indexador...", cor=C)
            q_idx = 0
            if len(estado) > 1:
                num_q = input_campo_setas(
                    f"Ajustar qual busca (1 a {len(estado)})?",
                    subtitulo="Digite o número da busca ou 'v' para voltar.",
                ).strip()
                if num_q.lower() in ("v", "voltar"):
                    continue
                if not num_q.isdigit() or not (1 <= int(num_q) <= len(estado)):
                    exibir_erro_etapa("ETAPA 4.2 (AJUSTE POR INDEXADOR)", f"Número '{num_q}' inválido.", f"Digite um número entre 1 e {len(estado)}.")
                    continue
                q_idx = int(num_q) - 1
            _, _, apis_alvo, mapa_alvo = estado[q_idx]
            api_escolhida = input_campo_setas(
                "Qual indexador ajustar?",
                subtitulo=f"Disponíveis: {', '.join(apis_alvo)}",
            ).strip().lower()
            if api_escolhida not in mapa_alvo:
                exibir_erro_etapa("ETAPA 4.2 (AJUSTE POR INDEXADOR)", f"Indexador '{api_escolhida}' não está nesta busca.", f"Escolha entre: {', '.join(apis_alvo)}.")
                continue
            nova_str = input_campo_setas(
                f"Nova expressão para '{api_escolhida}':",
                subtitulo=f"Atual: {mapa_alvo[api_escolhida][0]}",
            ).strip()
            if not nova_str:
                exibir_erro_etapa("ETAPA 4.2 (AJUSTE POR INDEXADOR)", "Expressão vazia (Enter em branco não é permitido).", "Digite a nova expressão ou use 'v'.")
                continue
            if input_sn(f"Confirmar expressão personalizada para '{api_escolhida}'?", etapa_nome="ETAPA 4.2") == "s":
                mapa_alvo[api_escolhida] = (nova_str, "ADAPTADA", "Personalizada manualmente pelo pesquisador.")
                transicao_etapa(f"Expressão personalizada para '{api_escolhida}'! Atualizando...", cor=V)
            continue

        if escolha == "1":
            total_fontes = len(est.apis_sel) + len(est.oai_sel)
            email_info = est.academic_email or "EM BRANCO (sem identificação cortês)"
            print(f"\n  {N}RESUMO FINAL PARA DISPARO:{R}")
            print(f"    • Pesquisa : {A}{est.nome_pesquisa}{R} ({est.pasta_pesquisa})")
            print(f"    • Fontes   : {V}{total_fontes} selecionada(s){R} ({est.bloco_label})")
            print(f"    • E-mail   : {C}{email_info}{R}")
            print(f"    • Buscas   : {A}{len(estado)} expressão(ões){R}")
            conf_final = input_sn(
                "Tudo conferido! Iniciar a busca acadêmica agora?",
                etapa_nome="ETAPA 4.2 (DISPARO FINAL)",
            )
            if conf_final != "s":
                transicao_etapa("Disparo cancelado. Permanecendo na Pré-Visualização (Etapa 4.2)...", cor=A)
                continue

            itens_finais: List[QueryItem] = []
            for qi, _, apis_alvo, mapa in estado:
                q_por_api = {api: info[0] for api, info in mapa.items()}
                itens_finais.append(
                    replace(
                        qi,
                        queries_por_api=q_por_api,
                        apis_alvo=apis_alvo if apis_sel else None,
                    )
                )
            return "rodar", itens_finais, lista_q

        exibir_erro_etapa("ETAPA 4.2 (PRÉ-VISUALIZAÇÃO)", f"Opção '{escolha}' não reconhecida.", "Digite 1, 2, 3 ou comando de navegação.")
        transicao_etapa("Repetindo Etapa 4.2 (Pré-Visualização)...", cor=A)


_SAIR = "sair"  # etapa especial: encerra o assistente sem executar a busca
_EXECUTAR = "executar"  # etapa especial: todas as etapas concluídas, dispara a busca


def _resolver_conexao(online: bool, status_rede: str) -> bool:
    """Sem internet, pergunta se tenta de novo, segue offline ou sai. Devolve False para encerrar."""
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    R = BarraProgressoVisual.RESET
    VERM = "\033[91m"

    while not online:
        acao_net = input_campo_setas(
            f"{VERM}Sem internet no momento.{R} O que deseja fazer?",
            subtitulo="Digite 'r' (tentar reconectar), 's' (continuar offline) ou 'n' (sair).",
        ).strip().lower()
        if not acao_net:
            exibir_erro_etapa("CONEXÃO", "Nenhuma opção digitada (Enter em branco não é permitido).", "Digite 'r', 's' ou 'n'.")
            continue
        if acao_net == "r":
            online, status_rede = verificar_conexao_internet()
            print(f"  Status: {V}[ONLINE]{R}" if online else f"  Status: {VERM}[OFFLINE]{R} {status_rede}")
            continue
        if acao_net in ("s", "sim", "yes"):
            if input_sn("Confirmar prosseguir mesmo OFFLINE?", etapa_nome="CONEXÃO") == "s":
                return True
            continue
        if acao_net in ("n", "nao", "não", "no"):
            print()
            print(f"  {C}Tudo bem! Conecte-se à internet e execute novamente: python3 main.py{R}")
            print()
            return False
        exibir_erro_etapa("CONEXÃO", f"Opção '{acao_net}' inválida.", "Digite apenas 'r', 's' ou 'n'.")
    return True


def _etapa_0_inicio(est: _EstadoAssistente) -> str:
    C = BarraProgressoVisual.CIANO
    R = BarraProgressoVisual.RESET
    resp = input_sn("Deseja iniciar uma nova pesquisa?", etapa_nome="ETAPA 0 (INÍCIO)")
    if resp == "n":
        print()
        print(f"  {C}Tudo bem! Quando quiser pesquisar, execute: python3 main.py{R}")
        print()
        return _SAIR
    transicao_etapa("Início confirmado! Abrindo Etapa 1.1 (Seleção de Fontes)...", cor=C)
    return "1.1"


def _quadro_etapa_1_1() -> None:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    bases_p1 = ", ".join(BASES_ATIVAS_PADRAO[:8])
    bases_p2 = ", ".join(BASES_ATIVAS_PADRAO[8:])
    secao_tit = [
        f"{C}{N}[ETAPA 1.1 — SELEÇÃO DE GRUPOS, SUBGRUPOS OU BASES]{R}",
        "Escolha um grupo completo, um subgrupo temático ou combine códigos separados por vírgula.",
    ]
    secao_catalogo = [
        f"{N}OPÇÕES DISPONÍVEIS PARA SELEÇÃO:{R}",
        f"  {A}» 1 «{R} geral    (9 bases)  -> {C}1a{R} Globais (6)     | {C}1b{R} LatAm/BR (3)",
        f"  {A}» 2 «{R} brasil   (7 fontes) -> {C}2a{R} Portais BR (3)  | {C}2b{R} Repositórios OAI-PMH (4)",
        f"  {A}» 3 «{R} saude    (4 bases)  -> {C}3a{R} Saúde (2)       | {C}3b{R} Apoio Multidisc. (2)",
        f"  {A}» 4 «{R} educacao (5 bases)  -> {C}4a{R} Educação (1)    | {C}4b{R} Apoio Aberto (4)",
        f"  {A}» 5 «{R} exatas   (3 bases)  -> {C}5a{R} Preprints (2)   | {C}5b{R} Apoio Multidisc. (1)",
        f"  {A}» 6 «{R} todos    (18 fontes ativas — 14 bases diretas + 4 repositórios OAI-PMH)",
        "",
        f"  {V}Bases individuais (digite o nome exato):{R}",
        f"    {bases_p1},",
        f"    {bases_p2}",
    ]
    secao_exemplos = [
        f"{N}Exemplos de combinação:{R}",
        f"  • {A}» 1 «{R} (grupo geral)   • {A}» 2a «{R} (subgrupo 2a)   • {C}» oasisbr «{R} (1 base)",
        f"  • {C}» bdtd, oasisbr «{R} (2) • {C}» saude, bdtd «{R} (comb.) • {A}» 6 «{R} (todas 18)",
    ]
    desenhar_quadro_multi(
        [secao_tit, secao_catalogo, secao_exemplos],
        cor_borda=C,
        largura=LARGURA_QUADRO,
    )


def _etapa_1_1_selecao(est: _EstadoAssistente, oai_disponiveis: List[OaiEndpoint]) -> str:
    """ETAPA 1.1 — Seleção de grupos, subgrupos ou bases."""
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    R = BarraProgressoVisual.RESET
    linhas_nav, mapa_nav = _secao_navegacao_dupla("1.1", est.passou_por_1_2b)
    _quadro_etapa_1_1()
    escolha_raw = input_campo_setas(
        "Sua seleção de grupos ou bases (Etapa 1.1):",
        subtitulo="Exemplos: '1', '2a', 'oasisbr, bdtd' ou '6' para todas as 18 fontes.",
        secao_nav=linhas_nav,
    ).strip()

    if not escolha_raw:
        exibir_erro_etapa(
            "ETAPA 1.1 (SELEÇÃO DE FONTES)",
            "Nenhuma fonte ou grupo foi digitado (Enter em branco não é permitido).",
            "Digite um código válido (ex: 1, 2a, oasisbr) ou use 'v' para voltar ao Início.",
        )
        return "1.1"

    destino_nav = _tentar_navegar(escolha_raw, "1.1", est, mapa_nav)
    if destino_nav == "__FICAR__":
        return "1.1"
    if destino_nav is not None:
        return destino_nav

    try:
        apis_grp, usar_oai, etiquetas = resolver_selecao_combinada(escolha_raw)
    except ValueError as exc:
        exibir_erro_etapa(
            "ETAPA 1.1 (SELEÇÃO DE FONTES)",
            str(exc),
            "Digite códigos válidos listados acima: grupos (1 a 6), subgrupos (1a..5b) ou nomes das bases.",
        )
        transicao_etapa("Repetindo Etapa 1.1 (Seleção de Grupos/Bases)...", cor=A)
        return "1.1"

    oai_grp = list(oai_disponiveis) if usar_oai else []
    total_fontes = len(apis_grp) + len(oai_grp)
    resumo_str = f"{'+'.join(etiquetas)} ({total_fontes} fonte(s))"
    conf_bloco = input_sn(
        f"Confirmar seleção '{A}{resumo_str}{R}'?",
        etapa_nome="ETAPA 1.1 (SELEÇÃO DE FONTES)",
    )
    if conf_bloco != "s":
        transicao_etapa("Seleção não confirmada. Repetindo Etapa 1.1...", cor=A)
        return "1.1"

    est.apis_base_grupo = list(apis_grp)
    est.oai_base_grupo = list(oai_grp)
    est.etiquetas = list(etiquetas)
    est.apis_sel = list(apis_grp)
    est.oai_sel = list(oai_grp)
    est.bloco_label = "+".join(etiquetas)
    est.passou_por_1_2b = False
    est.etapa1_1_confirmada = True
    transicao_etapa(f"Etapa 1.1 concluída ({resumo_str})! Abrindo Etapa 1.2a (Fontes Ativas)...", cor=V)
    return "1.2a"


def _etapa_1_2a_fontes_ativas(est: _EstadoAssistente) -> str:
    """ETAPA 1.2a — Fontes ativas e resumo."""
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    rotulo_sel = "+".join(est.etiquetas)
    linhas_nav, mapa_nav = _secao_navegacao_dupla("1.2a", est.passou_por_1_2b)
    tot = len(est.apis_sel) + len(est.oai_sel)
    secao_acoes_1_2a = [
        f"{N}Ações principais (Etapa 1.2a):{R}",
        f"  {V}[1]{R} Aceitar estas {tot} fonte(s) ativas e avançar para Etapa 2",
        f"  {C}[2]{R} Filtrar pelos números (Etapa 1.2b — manter só algumas ou remover)",
    ]
    _exibir_fontes_unificadas(
        est.apis_base_grupo,
        est.oai_base_grupo,
        est.apis_sel,
        est.oai_sel,
        mostrar_todas_marcadas=False,
        selecao_label=rotulo_sel,
        secoes_extras=[secao_acoes_1_2a],
    )

    dec = input_campo_setas(
        "Sua escolha na Etapa 1.2a [1 ou 2]:",
        subtitulo="Digite '1' para aceitar e avançar ou '2' para filtrar pelos números.",
        secao_nav=linhas_nav,
    ).strip().lower()

    if not dec:
        exibir_erro_etapa(
            "ETAPA 1.2a (FONTES ATIVAS)",
            "Nenhuma opção foi digitada (Enter em branco não é permitido).",
            "Digite '1' (confirmar fontes), '2' (filtro numérico) ou use 'v' / 'v0'.",
        )
        return "1.2a"

    destino_nav = _tentar_navegar(dec, "1.2a", est, mapa_nav)
    if destino_nav == "__FICAR__":
        return "1.2a"
    if destino_nav is not None:
        return destino_nav

    if dec == "2":
        transicao_etapa("Abrindo Etapa 1.2b (Filtro Numérico das Fontes)...", cor="\033[95m")
        return "1.2b"

    if dec == "1":
        conf_final_1 = input_sn(
            f"Confirmar definitivamente estas {V}{tot} fonte(s){R} e seguir para Etapa 2?",
            etapa_nome="ETAPA 1.2a (FONTES ATIVAS)",
        )
        if conf_final_1 != "s":
            transicao_etapa("Confirmação recusada. Permanecendo na Etapa 1.2a...", cor=A)
            return "1.2a"
        est.etapa1_final_confirmada = True
        transicao_etapa("Etapa 1 concluída! Abrindo Etapa 2 (Identificação da Pesquisa)...", cor=A)
        return "2"

    exibir_erro_etapa(
        "ETAPA 1.2a (FONTES ATIVAS)",
        f"Opção '{dec}' não existe neste menu.",
        "Digite '1' (confirmar), '2' (Etapa 1.2b) ou 'v' / 'v0'.",
    )
    return "1.2a"


def _etapa_1_2b_filtro_numerico(est: _EstadoAssistente) -> str:
    """ETAPA 1.2b — Filtro numérico das fontes (manter ou remover pelos números)."""
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    R = BarraProgressoVisual.RESET
    rotulo_sel = "+".join(est.etiquetas)
    linhas_nav, mapa_nav = _secao_navegacao_dupla("1.2b", est.passou_por_1_2b)
    mapa_full = _exibir_fontes_unificadas(
        est.apis_base_grupo,
        est.oai_base_grupo,
        est.apis_sel,
        est.oai_sel,
        mostrar_todas_marcadas=True,
        selecao_label=rotulo_sel,
    )
    chaves_full = [f"{tp}:{cd}" for tp, cd in mapa_full]

    nums_raw = input_campo_setas(
        f"Seu filtro numérico (Etapa 1.2b — disponíveis de 1 a {len(chaves_full)}):",
        subtitulo="Digite os números desejados (ex: '1, 2, 3' para manter ou '-2, -4' para remover).",
        secao_nav=linhas_nav,
    ).strip()

    if not nums_raw:
        exibir_erro_etapa(
            "ETAPA 1.2b (FILTRO NUMÉRICO)",
            "Nenhum filtro digitado (Enter em branco não é permitido).",
            f"Digite números de 1 a {len(chaves_full)} (ex: 1, 2 ou -2), ou 'v' para voltar.",
        )
        return "1.2b"

    destino_nav = _tentar_navegar(nums_raw, "1.2b", est, mapa_nav)
    if destino_nav == "__FICAR__":
        return "1.2b"
    if destino_nav is not None:
        return destino_nav

    try:
        escolhidos = filtrar_itens_por_entrada(chaves_full, nums_raw)
    except ValueError as exc:
        exibir_erro_etapa(
            "ETAPA 1.2b (FILTRO NUMÉRICO)",
            str(exc),
            f"Use números válidos de 1 a {len(chaves_full)} (ex: 1, 2, 3) ou negativos (ex: -2, -4).",
        )
        return "1.2b"

    novas_apis = [e.split(":", 1)[1] for e in escolhidos if e.startswith("rest:")]
    cods_oai = {e.split(":", 1)[1] for e in escolhidos if e.startswith("oai:")}
    novos_oai = [ep for ep in est.oai_base_grupo if ep.codigo in cods_oai]
    nomes_preview = ", ".join(novas_apis + [ep.codigo for ep in novos_oai])
    print(f"\n  {C}Prévia do filtro ({len(novas_apis) + len(novos_oai)} fonte(s)):{R} {nomes_preview}")

    conf_filtro = input_sn(
        "Confirmar aplicação deste filtro numérico?",
        etapa_nome="ETAPA 1.2b (FILTRO NUMÉRICO)",
    )
    if conf_filtro != "s":
        transicao_etapa("Filtro não aplicado. Repetindo Etapa 1.2b...", cor=A)
        return "1.2b"

    est.apis_sel = novas_apis
    est.oai_sel = novos_oai
    est.passou_por_1_2b = True
    transicao_etapa("Filtro aplicado! Retornando para Etapa 1.2a (Resumo atualizado)...", cor=V)
    return "1.2a"


def _quadro_etapa_2(nome_pesquisa: str) -> None:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    CINZA = BarraProgressoVisual.CINZA
    R = BarraProgressoVisual.RESET
    pasta_preview = nome_pesquisa or "<nome_da_pesquisa>"
    linhas_corpo_2 = [
        f"{C}• Para que serve:{R}",
        "  Cria uma pasta exclusiva para organizar suas planilhas Excel (.xlsx), CSV,",
        "  descritores (.txt) e relatório de auditoria, isolados de outras pesquisas.",
        "",
        f"{V}• Como preencher:{R}",
        f"  Digite um nome curto sem espaços especiais (ex: {A}pesquisa_01{R}, {A}estudo_2026{R}).",
        "",
        f"{A}• Destino da pasta que será criada:{R}",
        f"  {CINZA}.../academic-metasearch/pesquisas/{A}{pasta_preview}{R}{CINZA}/{R}",
    ]
    desenhar_quadro_multi(
        [
            [f"{A}{N}[ETAPA 2 — IDENTIFICAÇÃO DA PESQUISA]{R}"],
            linhas_corpo_2,
        ],
        cor_borda=A,
        largura=LARGURA_QUADRO,
    )


def _preparar_pasta_existente(candidato_nome: str, pasta_pesq: Path, caminho_txt_prev: Path) -> Optional[bool]:
    """Pasta com o mesmo nome já existe: reaproveita (limpando resultados) ou pede outro nome.

    Devolve None para repetir a Etapa 2, ou se o .txt de descritores deve ser recriado.
    """
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    R = BarraProgressoVisual.RESET
    print(f"\n  {A}Já existe uma pesquisa salva com o nome '{candidato_nome}'.{R}")
    print(f"    {V}[1]{R} Iniciar busca nova nessa pasta (limpa resultados anteriores)")
    print(f"    {C}[2]{R} Escolher outro nome")
    acao_pasta = input_campo_setas("Escolha [1 ou 2]:", subtitulo="Não deixe em branco.").strip()
    if acao_pasta not in ("1", "2"):
        exibir_erro_etapa("ETAPA 2 (PASTA EXISTENTE)", f"Opção '{acao_pasta}' inválida.", "Digite '1' ou '2'.")
        return None
    if acao_pasta == "2":
        return None
    limpar_resultados_pasta(pasta_pesq)
    if caminho_txt_prev.exists():
        manter = input_sn(
            f"Aproveitar '{caminho_txt_prev.name}' existente?",
            etapa_nome="ETAPA 2 (APROVEITAR .TXT)",
        )
        return manter != "s"
    return False


def _etapa_2_identificacao(est: _EstadoAssistente) -> str:
    """ETAPA 2 — Identificação da pesquisa (nome da pasta em `pesquisas/`)."""
    A = BarraProgressoVisual.AMARELO
    R = BarraProgressoVisual.RESET
    AZUL = "\033[94m"
    linhas_nav, mapa_nav = _secao_navegacao_dupla("2", est.passou_por_1_2b)
    _quadro_etapa_2(est.nome_pesquisa)

    nome_digitado = input_campo_setas(
        "Nome da pesquisa (Etapa 2):",
        subtitulo="Digite o nome da pasta que será criada (ex: pesquisa_01).",
        secao_nav=linhas_nav,
    ).strip()

    if not nome_digitado:
        exibir_erro_etapa(
            "ETAPA 2 (IDENTIFICAÇÃO DA PESQUISA)",
            "Nenhum nome foi digitado (Enter em branco não é permitido).",
            "Informe um nome curto (ex: pesquisa_01) ou um comando de navegação.",
        )
        return "2"

    destino_nav = _tentar_navegar(nome_digitado, "2", est, mapa_nav)
    if destino_nav == "__FICAR__":
        return "2"
    if destino_nav is not None:
        return destino_nav

    try:
        candidato_nome = normalizar_nome_pesquisa(nome_digitado)
    except ValueError as exc:
        exibir_erro_etapa(
            "ETAPA 2 (IDENTIFICAÇÃO DA PESQUISA)",
            str(exc),
            "Informe um nome específico (ex: pesquisa_01) que não seja reservado.",
        )
        return "2"

    conf_nome = input_sn(
        f"Confirmar nome da pesquisa '{A}{candidato_nome}{R}'?",
        etapa_nome="ETAPA 2 (IDENTIFICAÇÃO DA PESQUISA)",
    )
    if conf_nome != "s":
        transicao_etapa("Nome não confirmado. Digite outro nome na Etapa 2...", cor=A)
        return "2"

    base_pesquisas = Path("pesquisas")
    pasta_pesq = base_pesquisas / candidato_nome
    recriar_txt = False
    if pasta_pesq.exists():
        decisao = _preparar_pasta_existente(candidato_nome, pasta_pesq, pasta_pesq / f"{candidato_nome}.txt")
        if decisao is None:
            return "2"
        recriar_txt = decisao

    pasta_pesq, caminho_txt = criar_workspace_pesquisa(
        candidato_nome, base_dir=base_pesquisas, recriar_txt=recriar_txt
    )
    est.nome_pesquisa = candidato_nome
    est.pasta_pesquisa = pasta_pesq
    est.caminho_txt = caminho_txt
    est.etapa2_confirmada = True
    transicao_etapa(f"Etapa 2 concluída (pasta 'pesquisas/{candidato_nome}/')! Abrindo Etapa 3 (E-mail)...", cor=AZUL)
    return "3"


def _quadro_etapa_3() -> None:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    AZUL = "\033[94m"
    linhas_corpo_3 = [
        f"{C}• Para que serve:{R}",
        "  APIs abertas (Crossref e OpenAlex) dão fila prioritária ('Polite Pool') e mais",
        "  estabilidade nas requisições quando há um e-mail institucional (sem senha nem spam).",
        "",
        f"{V}• Como preencher:{R}",
        f"  Digite um e-mail válido com '@' (ex: {A}nome@unesp.br{R}), ou apenas pressione",
        f"  {A}[Enter]{R} sem digitar para seguir {A}EM BRANCO{R} (com confirmação na linha abaixo).",
    ]
    desenhar_quadro_multi(
        [
            [f"{AZUL}{N}[ETAPA 3 — IDENTIFICAÇÃO ACADÊMICA (OPCIONAL)]{R}"],
            linhas_corpo_3,
        ],
        cor_borda=AZUL,
        largura=LARGURA_QUADRO,
    )


def _confirmar_email_em_branco(est: _EstadoAssistente) -> str:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    VERM = "\033[91m"
    print(
        f"\n  {A}{N}[AVISO]{R} {VERM}{N}Nenhum e-mail foi registrado.{R} "
        f"O sistema seguirá {A}{N}EM BRANCO{R}, sem notificação nem fila prioritária nas APIs."
    )
    conf_branco = input_sn(
        "Confirmar prosseguir EM BRANCO (sem e-mail registrado)?",
        etapa_nome="ETAPA 3 (E-MAIL EM BRANCO)",
    )
    if conf_branco != "s":
        transicao_etapa("Seguimento em branco cancelado. Digite seu e-mail na Etapa 3...", cor=A)
        return "3"
    est.academic_email = ""
    est.etapa3_confirmada = True
    os.environ.pop("ACADEMIC_EMAIL", None)
    print(f"    {V}[OK]{R} Seguindo sem e-mail informado (em branco).")
    transicao_etapa("Etapa 3 concluída! Abrindo Etapa 4.1 (Definição das Buscas)...", cor=V)
    return "4.1"


def _etapa_3_email(est: _EstadoAssistente) -> str:
    """ETAPA 3 — Identificação acadêmica (e-mail opcional para o Polite Pool)."""
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    R = BarraProgressoVisual.RESET
    VERM = "\033[91m"
    linhas_nav, mapa_nav = _secao_navegacao_dupla("3", est.passou_por_1_2b)
    _quadro_etapa_3()

    digitado = input_campo_setas(
        "Seu e-mail institucional (ou [Enter] para seguir em branco):",
        subtitulo="Digite seu e-mail institucional ou pressione [Enter] para seguir sem e-mail.",
        secao_nav=linhas_nav,
    ).strip()

    destino_nav = _tentar_navegar(digitado, "3", est, mapa_nav)
    if destino_nav == "__FICAR__":
        return "3"
    if destino_nav is not None:
        return destino_nav

    if not digitado:
        return _confirmar_email_em_branco(est)

    if "@" not in digitado or "." not in digitado.split("@", 1)[-1]:
        exibir_erro_etapa(
            "ETAPA 3 (VALIDAÇÃO DE E-MAIL)",
            f"'{digitado}' NÃO é um endereço de e-mail válido (falta '@' ou domínio).",
            "Digite 'n' abaixo para corrigir o endereço de e-mail.",
        )
        conf_invalido = input_sn(
            f"Isto não é um e-mail válido. Confirmar '{VERM}{digitado}{R}' mesmo assim?",
            etapa_nome="ETAPA 3 (VALIDAÇÃO DE E-MAIL)",
        )
        if conf_invalido != "s":
            transicao_etapa("Repetindo Etapa 3 para digitar um e-mail válido...", cor=A)
            return "3"
    else:
        conf_email = input_sn(
            f"Confirmar o e-mail institucional '{A}{digitado}{R}'?",
            etapa_nome="ETAPA 3 (IDENTIFICAÇÃO ACADÊMICA)",
        )
        if conf_email != "s":
            transicao_etapa("E-mail não confirmado. Repetindo Etapa 3...", cor=A)
            return "3"

    est.academic_email = digitado
    est.etapa3_confirmada = True
    os.environ["ACADEMIC_EMAIL"] = digitado
    print(f"    {V}[OK]{R} E-mail registrado: {A}{digitado}{R}")
    transicao_etapa("Etapa 3 concluída! Abrindo Etapa 4.1 (Definição das Buscas)...", cor=V)
    return "4.1"


def _quadro_etapa_4_1(caminho_txt: Path) -> None:
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    nome_txt_exib = caminho_txt.name
    if len(nome_txt_exib) > 32:
        nome_txt_exib = nome_txt_exib[:29] + "..."
    secao_topo_4 = [
        f"{V}{N}[ETAPA 4.1 — DEFINIÇÃO DAS BUSCAS / DESCRITORES]{R}",
        "Escolha como montar suas palavras-chave e expressões booleanas.",
    ]
    secao_acoes_4 = [
        f"{N}Ações principais:{R}",
        f"  {V}[1]{R} Assistente Guiado no Terminal (conduz passo a passo sem sintaxe prévia)",
        f"  {C}[2]{R} Modo Avançado: editar manualmente '{nome_txt_exib}' com limites e links",
    ]
    desenhar_quadro_multi(
        [secao_topo_4, secao_acoes_4],
        cor_borda=V,
        largura=LARGURA_QUADRO,
    )


def _definir_buscas_no_construtor(est: _EstadoAssistente) -> str:
    """Etapa 4.1, modo [1]: Construtor Booleano Guiado no terminal."""
    A = BarraProgressoVisual.AMARELO
    geradas = executar_construtor_guiado(est.apis_sel)
    if not geradas:
        transicao_etapa("Construtor Guiado cancelado. Retornando à Etapa 4.1...", cor=A)
        return "4.1"
    est.queries_com_idioma = list(geradas)
    est.etapa4_1_confirmada = True
    _salvar_queries_no_txt(est.caminho_txt, geradas)
    transicao_etapa("Construtor concluído! Abrindo Etapa 4.2 (Pré-Visualização Completa)...", cor=A, destaque_modulo=True)
    return "4.2"


def _definir_buscas_no_txt(est: _EstadoAssistente) -> str:
    """Etapa 4.1, modo [2]: o pesquisador edita o .txt de descritores no editor do sistema."""
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    R = BarraProgressoVisual.RESET
    transicao_etapa("NOVO MÓDULO: MODO AVANÇADO (.TXT)", cor=C, destaque_modulo=True)
    print()
    print(f"  {C}[ABRINDO MODO AVANÇADO]{R} Abrindo '{est.caminho_txt.name}' no editor...")
    if not abrir_arquivo_editor(est.caminho_txt):
        print(f"  {A}[AVISO]{R} Abra manualmente para editar: {est.caminho_txt.resolve()}")
    print(f"  Salve o arquivo ({V}Ctrl + S{R}) após editar seus descritores no final.")
    conf_txt = input_sn(
        "Arquivo salvo! Carregar descritores para a Pré-Visualização?",
        etapa_nome="ETAPA 4.1 (MODO AVANÇADO)",
    )
    if conf_txt != "s":
        transicao_etapa("Retornando ao menu da Etapa 4.1...", cor=A)
        return "4.1"
    try:
        lidas = carregar_keywords_txt(est.caminho_txt)
    except (FileNotFoundError, ValueError) as exc:
        exibir_erro_etapa(
            "ETAPA 4.1 (ARQUIVO .TXT)",
            str(exc),
            f"Verifique se o arquivo '{est.caminho_txt.name}' possui ao menos 1 linha válida.",
        )
        return "4.1"
    est.queries_com_idioma = [(q, "multi") for q in lidas]
    est.etapa4_1_confirmada = True
    transicao_etapa("Descritores carregados! Abrindo Etapa 4.2 (Pré-Visualização)...", cor=A, destaque_modulo=True)
    return "4.2"


def _etapa_4_1_buscas(est: _EstadoAssistente) -> str:
    """ETAPA 4.1 — Definição das buscas / descritores (Construtor Guiado ou .txt)."""
    linhas_nav, mapa_nav = _secao_navegacao_dupla("4.1", est.passou_por_1_2b)
    _quadro_etapa_4_1(est.caminho_txt)

    modo = input_campo_setas(
        "Escolha o modo de busca [1 ou 2]:",
        subtitulo="Digite '1' para o Assistente Guiado ou '2' para o Modo Avançado (.txt).",
        secao_nav=linhas_nav,
    ).strip().lower()

    if not modo:
        exibir_erro_etapa(
            "ETAPA 4.1 (DEFINIÇÃO DAS BUSCAS)",
            "Nenhuma opção foi digitada (Enter em branco não é permitido).",
            "Digite '1' (Assistente Guiado), '2' (Modo Avançado) ou um comando de navegação.",
        )
        return "4.1"

    destino_nav = _tentar_navegar(modo, "4.1", est, mapa_nav)
    if destino_nav == "__FICAR__":
        return "4.1"
    if destino_nav is not None:
        return destino_nav

    if modo == "1":
        return _definir_buscas_no_construtor(est)
    if modo == "2":
        return _definir_buscas_no_txt(est)
    exibir_erro_etapa(
        "ETAPA 4.1 (DEFINIÇÃO DAS BUSCAS)",
        f"Opção '{modo}' não existe neste menu.",
        "Digite '1', '2' ou um comando de navegação.",
    )
    return "4.1"


def _etapa_4_2_previsualizacao(est: _EstadoAssistente) -> str:
    """ETAPA 4.2 — Pré-visualização completa por indexador e disparo."""
    acao, itens_prontos, lista_atualizada = _previsualizar_e_personalizar_por_indexer(est)
    est.queries_com_idioma = list(lista_atualizada)
    if acao.startswith("nav:"):
        return acao.split(":", 1)[1]
    est.queries_finais = itens_prontos
    return _EXECUTAR


def _executar_busca(est: _EstadoAssistente) -> int:
    """Dispara a busca federada com as escolhas do assistente e mostra onde ficaram os arquivos."""
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    R = BarraProgressoVisual.RESET
    profile = carregar_domain_profile(None)
    settings = Settings.from_env(
        output_dir=str(est.pasta_pesquisa),
        score_minimo=profile.score_minimo_recomendado,
        academic_email=est.academic_email,
    )

    transicao_etapa(
        f"INICIANDO BUSCA PARALELA | Seleção: {est.bloco_label} | Consultas: {len(est.queries_finais)}",
        cor=V,
        destaque_modulo=True,
    )
    try:
        df = executar_pipeline(
            queries=est.queries_finais,
            settings=settings,
            profile=profile,
            oai_endpoints=est.oai_sel,
            apis_selecionadas=est.apis_sel,
            bloco=est.bloco_label,
            limpar_antes=True,
        )
        desenhar_quadro(
            "BUSCA CONCLUÍDA COM SUCESSO",
            [
                f"Total de registros únicos encontrados: {len(df)}",
                f"Pasta da pesquisa  : {settings.output_dir.resolve()}",
                f"Planilha Excel     : {settings.excel_path.resolve()}",
                f"Relatório Auditoria: {settings.log_path.resolve()}",
            ],
            cor_borda=V,
        )
        if len(df) == 0:
            print(
                f"  {A}[DICA INTELIGENTE]{R} Nenhum trabalho encontrado. "
                "Tente usar menos termos juntos ou ampliar as variações com OR."
            )

        abrir_pasta_saida(settings.output_dir)
        return 0
    except KeyboardInterrupt:
        print()
        print(f"  {A}[INTERRUPÇÃO]{R} Busca interrompida.")
        return 130


def executar_modo_interativo() -> int:
    """Assistente guiado: etapas 0 a 4.2 e, ao final, a busca. Devolve o código de saída do processo.

    Cada etapa é uma função `_etapa_*(est)` que devolve a próxima etapa (ou a mesma, para repetir).
    """
    online, status_rede = verificar_conexao_internet()
    exibir_boas_vindas(online, status_rede)
    if not _resolver_conexao(online, status_rede):
        return 0

    oai_disponiveis = _carregar_oai_padrao()
    etapas: Dict[str, Callable[[_EstadoAssistente], str]] = {
        "0": _etapa_0_inicio,
        "1.1": lambda est: _etapa_1_1_selecao(est, oai_disponiveis),
        "1.2a": _etapa_1_2a_fontes_ativas,
        "1.2b": _etapa_1_2b_filtro_numerico,
        "2": _etapa_2_identificacao,
        "3": _etapa_3_email,
        "4.1": _etapa_4_1_buscas,
        "4.2": _etapa_4_2_previsualizacao,
    }
    est = _EstadoAssistente()
    etapa = "0"
    while etapa != _EXECUTAR:
        etapa = etapas[etapa](est)
        if etapa == _SAIR:
            return 0
    return _executar_busca(est)
