from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import os
import re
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
    SN_COLORIDO,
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
) -> List[Tuple[str, str]]:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    CINZA = BarraProgressoVisual.CINZA

    oai_codigos_ativos = {ep.codigo for ep in oai_ativos}
    mapa_seq: List[Tuple[str, str]] = []

    rest_show = list(apis_base) if mostrar_todas_marcadas else list(apis_ativas)
    oai_show = [ep.codigo for ep in oai_base] if mostrar_todas_marcadas else [ep.codigo for ep in oai_ativos]

    total_ativas = len(apis_ativas) + len(oai_ativos)
    sel_txt = selecao_label or "personalizado"
    if mostrar_todas_marcadas:
        sub_titulo = f"{N}[ETAPA 1.2b — FILTRO NUMÉRICO DAS FONTES]{R}  Seleção atual: {A}{sel_txt}{R} ({len(apis_base) + len(oai_base)} disponíveis)"
    else:
        sub_titulo = f"{N}[ETAPA 1.2a — FONTES ATIVAS E RESUMO]{R}  Você selecionou: {A}{sel_txt}{R}"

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
            f"{N}Campo explicativo — Como você pode combinar seu filtro numérico:{R}",
            f"  • Manter apenas 1 base        : digite {C}1{R} (mantém só '{primeiro}')",
        ]
        if len(mapa_seq) >= 3:
            nomes_3 = ", ".join(cd for _, cd in mapa_seq[:3])
            linhas_ex.append(f"  • Manter um conjunto          : digite {C}1, 2, 3{R} (mantém: {nomes_3})")
        elif len(mapa_seq) == 2:
            nomes_2 = ", ".join(cd for _, cd in mapa_seq[:2])
            linhas_ex.append(f"  • Manter específicas          : digite {C}1, 2{R} (mantém: {nomes_2})")
        if len(mapa_seq) >= 2:
            linhas_ex.append(f"  • Remover 1 indesejada        : digite {A}-2{R} (tira '{mapa_seq[1][1]}' e mantém o resto)")
        if len(mapa_seq) >= 4:
            linhas_ex.append(f"  • Remover várias de uma vez   : digite {A}-2, -4{R} (tira '{mapa_seq[1][1]}' e '{mapa_seq[3][1]}')")
            linhas_ex.append(f"  • Ou listar todas as mantidas : digite os números desejados deixando de fora o que não quer")
        linhas_ex.append("  • Pressione [Enter] ou digite 'v' para voltar sem alterar a lista atual.")
        secoes.append(linhas_ex)

    desenhar_quadro_multi(
        secoes,
        cor_borda=C if mostrar_todas_marcadas else V,
        largura=LARGURA_QUADRO,
    )
    return mapa_seq


def _selecionar_fontes_reversivel(
    oai_disponiveis: List[OaiEndpoint],
    estado_anterior: Optional[Dict] = None,
) -> Tuple[Optional[Tuple[List[str], List[OaiEndpoint], str, Dict]], bool]:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    VERM = "\033[91m"

    if estado_anterior:
        apis_base_grupo = list(estado_anterior["apis_base"])
        oai_base_grupo = list(estado_anterior["oai_base"])
        apis_sel = list(estado_anterior["apis_sel"])
        oai_sel = list(estado_anterior["oai_sel"])
        etiquetas = list(estado_anterior["etiquetas"])
        subetapa = "1.2a"
    else:
        apis_base_grupo = []
        oai_base_grupo = []
        apis_sel = []
        oai_sel = []
        etiquetas = []
        subetapa = "1.1"

    while True:
        if subetapa == "1.1":
            bases_p1 = ", ".join(BASES_ATIVAS_PADRAO[:8])
            bases_p2 = ", ".join(BASES_ATIVAS_PADRAO[8:])
            secao_tit = [
                f"{N}[ETAPA 1.1 — SELEÇÃO DE GRUPOS, SUBGRUPOS OU BASES]{R}",
                "Escolha um grupo completo, um subgrupo temático ou combine códigos separados por vírgula.",
            ]
            secao_catalogo = [
                f"{N}OPÇÕES DISPONÍVEIS PARA SELEÇÃO:{R}",
                f"  {A}» 1 «{R} geral    (9 bases)  -> {C}» 1a «{R} Globais (6)     | {C}» 1b «{R} LatAm/BR (3)",
                f"  {A}» 2 «{R} brasil   (7 fontes) -> {C}» 2a «{R} Portais BR (3)  | {C}» 2b «{R} Repositórios OAI-PMH (4)",
                f"  {A}» 3 «{R} saude    (4 bases)  -> {C}» 3a «{R} Saúde (2)       | {C}» 3b «{R} Apoio Multidisc. (2)",
                f"  {A}» 4 «{R} educacao (5 bases)  -> {C}» 4a «{R} Educação (1)    | {C}» 4b «{R} Apoio Aberto (4)",
                f"  {A}» 5 «{R} exatas   (3 bases)  -> {C}» 5a «{R} Preprints (2)   | {C}» 5b «{R} Apoio Multidisc. (1)",
                f"  {A}» 6 «{R} todos    (18 fontes ativas — 14 bases diretas + 4 repositórios OAI-PMH)",
                "",
                f"  {V}Bases individuais (digite o nome exato):{R}",
                f"    {bases_p1},",
                f"    {bases_p2}",
            ]
            secao_exemplos = [
                f"{N}Exemplos de combinação:{R}",
                f"  • {A}» 1 «{R} (todo o grupo geral)    • {A}» 2a «{R} (só subgrupo 2a)    • {C}» oasisbr «{R} (só 1 base)",
                f"  • {C}» bdtd, oasisbr «{R} (2 bases)  • {C}» saude, bdtd «{R} (combinação) • {A}» 6 «{R} (todas as 18)",
                "",
                f"{N}Atalhos:{R} pressione [Enter] vazio para '{A}geral{R}' | digite '{A}v{R}' para voltar ao início.",
            ]

            while True:
                desenhar_quadro_multi(
                    [secao_tit, secao_catalogo, secao_exemplos],
                    cor_borda=C,
                    largura=LARGURA_QUADRO,
                )
                escolha_raw = input_campo_setas("Sua seleção:").strip()
                if escolha_raw.lower() in ("v", "voltar", "<"):
                    return None, True
                escolha_final = escolha_raw or "geral"
                try:
                    apis_base_grupo, usar_oai, etiquetas = resolver_selecao_combinada(escolha_final)
                except ValueError as exc:
                    exibir_erro_etapa(
                        "ETAPA 1.1 (SELEÇÃO DE FONTES)",
                        str(exc),
                        "Digite códigos válidos listados acima: grupos (1 a 6), subgrupos (1a..5b) ou nomes das bases.",
                    )
                    transicao_etapa("Repetindo Etapa 1.1 (Seleção de Grupos/Bases)...", cor=A)
                    continue

                oai_base_grupo = list(oai_disponiveis) if usar_oai else []
                total_fontes = len(apis_base_grupo) + len(oai_base_grupo)
                resumo_str = f"{'+'.join(etiquetas)} ({total_fontes} fonte(s))"
                conf_bloco = input_sn(f"Confirmar seleção '{A}{resumo_str}{R}'")
                if conf_bloco not in ("n", "nao", "não", "no"):
                    apis_sel = list(apis_base_grupo)
                    oai_sel = list(oai_base_grupo)
                    transicao_etapa(f"Seleção '{resumo_str}' confirmada! Avançando para Etapa 1.2a (Fontes Ativas)...", cor=V)
                    subetapa = "1.2a"
                    break
                transicao_etapa("Seleção não confirmada. Repetindo Etapa 1.1...", cor=A)

        elif subetapa == "1.2a":
            rotulo_sel = "+".join(etiquetas)
            _exibir_fontes_unificadas(
                apis_base_grupo, oai_base_grupo, apis_sel, oai_sel,
                mostrar_todas_marcadas=False, selecao_label=rotulo_sel,
            )
            print()
            print(f"  {N}Ações principais (Etapa 1.2a):{R}")
            print(f"    {V}[1]{R} Aceitar e confirmar estas {len(apis_sel) + len(oai_sel)} fonte(s) e avançar para Etapa 2")
            print(f"    {C}[2]{R} Filtrar pelos números (Etapa 1.2b — manter só algumas ou remover indesejadas)")
            print()
            print(f"  {N}Navegação (Voltar):{R}")
            print(f"    {A}[3]{R} Voltar para Etapa 1.1 (Seleção de Grupos/Bases)")
            print(f"    {VERM}[4]{R} Voltar ao início do assistente")
            dec = input(f"  Escolha [Enter = {V}1{R}]: ").strip().lower() or "1"

            if dec == "4":
                return None, True
            if dec in ("3", "v", "voltar"):
                transicao_etapa("Retornando para Etapa 1.1 (Seleção de Grupos/Bases)...", cor=A)
                subetapa = "1.1"
                continue
            if dec == "2":
                while True:
                    transicao_etapa("Avançando para Etapa 1.2b (Filtro Numérico das Fontes)...", cor=C)
                    mapa_full = _exibir_fontes_unificadas(
                        apis_base_grupo, oai_base_grupo, apis_sel, oai_sel,
                        mostrar_todas_marcadas=True, selecao_label=rotulo_sel,
                    )
                    chaves_full = [f"{tp}:{cd}" for tp, cd in mapa_full]
                    print()
                    print(f"  {N}Ações principais (Etapa 1.2b — Filtro Numérico):{R}")
                    print(f"    • Digite os números desejados entre as setas abaixo (ex: {C}1, 2, 3{R} ou {A}-2, -4{R})")
                    print("    • Ou pressione [Enter] sem digitar para manter a lista atual como está")
                    print()
                    print(f"  {N}Navegação (Voltar):{R}")
                    print(f"    • Digite {A}v{R} para voltar para Etapa 1.2a (Fontes Ativas e Resumo)")
                    print()

                    nums_raw = input_campo_setas("Seu filtro numérico (Etapa 1.2b):").strip()
                    if nums_raw.lower() in ("v", "voltar", "<") or not nums_raw:
                        transicao_etapa("Retornando para Etapa 1.2a (Fontes Ativas e Resumo)...", cor=A)
                        break
                    try:
                        escolhidos = filtrar_itens_por_entrada(chaves_full, nums_raw)
                        novas_apis = [e.split(":", 1)[1] for e in escolhidos if e.startswith("rest:")]
                        cods_oai = {e.split(":", 1)[1] for e in escolhidos if e.startswith("oai:")}
                        novos_oai = [ep for ep in oai_base_grupo if ep.codigo in cods_oai]
                        apis_sel = novas_apis
                        oai_sel = novos_oai
                        transicao_etapa("Filtro aplicado! Retornando para Etapa 1.2a (Fontes Ativas atualizadas):", cor=V)
                        break
                    except ValueError as exc:
                        exibir_erro_etapa(
                            "ETAPA 1.2b (FILTRO NUMÉRICO)",
                            str(exc),
                            f"Use números válidos de 1 a {len(chaves_full)} (ex: 1, 2, 3) ou negativos (ex: -2, -4).",
                        )
                continue
            if dec == "1":
                novo_estado = {
                    "apis_base": list(apis_base_grupo),
                    "oai_base": list(oai_base_grupo),
                    "apis_sel": list(apis_sel),
                    "oai_sel": list(oai_sel),
                    "etiquetas": list(etiquetas),
                }
                return (apis_sel, oai_sel, rotulo_sel, novo_estado), False

            exibir_erro_etapa(
                "ETAPA 1.2a (FONTES ATIVAS)",
                f"Opção '{dec}' não existe neste menu.",
                "Digite apenas 1 (confirmar todas), 2 (Etapa 1.2b filtro numérico), 3 (voltar p/ Etapa 1.1) ou 4 (início).",
            )
            transicao_etapa("Repetindo Etapa 1.2a (Fontes Ativas) para nova escolha...", cor=A)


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
    conteudo_saida = "\n".join(linhas) + "\n"
    caminho_txt.write_text(conteudo_saida, encoding="utf-8")


def _previsualizar_e_personalizar_por_indexer(
    queries_com_idioma: List[Tuple[QueryItem, str]],
    apis_sel: List[str],
) -> Tuple[str, List[QueryItem], List[Tuple[QueryItem, str]]]:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    CINZA = BarraProgressoVisual.CINZA
    VERM = "\033[91m"

    lista_q = list(queries_com_idioma)

    def _reconstruir_estado():
        est = []
        for qi, idioma in lista_q:
            apis_alvo = filtrar_apis_por_idioma(apis_sel, idioma) if apis_sel else []
            mapa = construir_mapa_queries_por_api(qi.query_canonica, apis_alvo)
            est.append((qi, idioma, apis_alvo, mapa))
        return est

    estado = _reconstruir_estado()

    while True:
        desenhar_quadro(
            f"[ETAPA 4.2 — PRÉ-VISUALIZAÇÃO COMPLETA POR INDEXADOR ({len(estado)} consulta(s))]",
            [
                "Exibindo 100% das consultas e o formato exato enviado a cada indexador.",
                "O filtro NOT completo e a pontuação BM25 são sempre aplicados localmente.",
            ],
            cor_borda=A,
        )

        for idx_q, (qi, idioma, apis_alvo, mapa) in enumerate(estado, start=1):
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

        print()
        print(f"  {N}Ações principais (Etapa 4.2):{R}")
        print(f"    {V}[1]{R} Aprovar pré-visualização e INICIAR BUSCA agora")
        print(f"    {C}[2]{R} Editar ou EXCLUIR uma busca específica da lista")
        print(f"    {C}[3]{R} Ajustar expressão apenas para um indexador específico")
        print()
        print(f"  {N}Navegação (Voltar):{R}")
        print(f"    {A}[4]{R} Voltar para Etapa 4.1 (Definição das Buscas)")
        print(f"    {A}[5]{R} Voltar para Etapa 1.2a (Alterar Fontes Selecionadas mantendo buscas)")
        escolha = input(f"  Escolha [Enter = {V}1{R}]: ").strip().lower() or "1"

        if escolha == "5":
            return "voltar_fontes", [], lista_q
        if escolha in ("4", "v", "voltar"):
            return "voltar", [], lista_q

        if escolha == "2":
            transicao_etapa("Gerenciamento de buscas aberto...", cor=C)
            print()
            print(f"  {N}GERENCIAR BUSCAS GERADAS ({len(estado)}):{R}")
            for idx_q, (qi, _, _, _) in enumerate(estado, start=1):
                print(f"    {idx_q:>2}. {qi.eixo} | {qi.query_canonica}")
            alvo_raw = input("  Qual número editar/excluir [Enter = voltar]: ").strip().lower()
            if not alvo_raw or alvo_raw in ("v", "voltar"):
                continue
            if not alvo_raw.isdigit() or not (1 <= int(alvo_raw) <= len(lista_q)):
                exibir_erro_etapa("ETAPA 4.2 (GERENCIAR BUSCAS)", f"Número '{alvo_raw}' inválido.", f"Digite um número de 1 a {len(lista_q)}.")
                continue
            pos = int(alvo_raw) - 1
            qi_sel, idm_sel = lista_q[pos]
            acao_q = input(f"  Busca {alvo_raw} ('{qi_sel.eixo}'): [E]ditar expressão ou e[X]cluir? [e/x/v]: ").strip().lower()
            if acao_q == "x":
                if len(lista_q) <= 1:
                    exibir_erro_etapa("ETAPA 4.2 (GERENCIAR BUSCAS)", "Não é possível excluir a única busca da lista.", "Edite a expressão com 'e' em vez de excluir.")
                    continue
                lista_q.pop(pos)
                estado = _reconstruir_estado()
                transicao_etapa(f"Busca '{qi_sel.eixo}' removida! Atualizando Pré-Visualização...", cor=V)
            elif acao_q == "e":
                nova_expr = input(f"  Nova expressão booleana (atual: {qi_sel.query_canonica}): ").strip()
                if nova_expr:
                    novo_qi = QueryItem(
                        eixo=qi_sel.eixo,
                        query_canonica=nova_expr,
                        termos_chave=extrair_termos_de_query(nova_expr),
                        termos_not=extrair_termos_not(nova_expr),
                    )
                    lista_q[pos] = (novo_qi, idm_sel)
                    estado = _reconstruir_estado()
                    transicao_etapa(f"Busca '{qi_sel.eixo}' atualizada! Atualizando Pré-Visualização...", cor=V)
            continue

        if escolha == "3":
            if not any(apis for _, _, apis, _ in estado):
                exibir_erro_etapa("ETAPA 4.2 (AJUSTE POR INDEXADOR)", "Não há bases REST selecionadas nesta busca.", "Somente repositórios OAI-PMH estão ativos.")
                continue
            transicao_etapa("Ajuste fino por indexador...", cor=C)
            q_idx = 0
            if len(estado) > 1:
                num_q = input(f"  Ajustar qual busca (1 a {len(estado)})? [Enter = 1]: ").strip() or "1"
                if not num_q.isdigit() or not (1 <= int(num_q) <= len(estado)):
                    exibir_erro_etapa("ETAPA 4.2 (AJUSTE POR INDEXADOR)", f"Número '{num_q}' inválido.", f"Digite um número entre 1 e {len(estado)}.")
                    continue
                q_idx = int(num_q) - 1
            _, _, apis_alvo, mapa_alvo = estado[q_idx]
            api_escolhida = input(f"  Qual indexador ajustar ({', '.join(apis_alvo)})? ").strip().lower()
            if api_escolhida not in mapa_alvo:
                exibir_erro_etapa("ETAPA 4.2 (AJUSTE POR INDEXADOR)", f"Indexador '{api_escolhida}' não está nesta busca.", f"Escolha entre: {', '.join(apis_alvo)}.")
                continue
            print(f"  Atual para {api_escolhida}: {mapa_alvo[api_escolhida][0]}")
            nova_str = input("  Digite a nova expressão para este indexador [Enter = cancelar]: ").strip()
            if nova_str:
                mapa_alvo[api_escolhida] = (nova_str, "ADAPTADA", "Personalizada manualmente pelo pesquisador.")
                transicao_etapa(f"Expressão personalizada para '{api_escolhida}'! Atualizando...", cor=V)
            continue

        if escolha == "1":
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

        exibir_erro_etapa("ETAPA 4.2 (PRÉ-VISUALIZAÇÃO)", f"Opção '{escolha}' não reconhecida.", "Digite 1, 2, 3, 4 ou 5.")
        transicao_etapa("Repetindo Etapa 4.2 (Pré-Visualização)...", cor=A)


def executar_modo_interativo() -> int:
    online, status_rede = verificar_conexao_internet()
    exibir_boas_vindas(online, status_rede)
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    VERM = "\033[91m"

    while not online:
        acao_net = input(
            f"  {VERM}Sem internet no momento.{R} Tentar reconectar [r], continuar mesmo assim [s] ou sair [n]? [r/s/n]: "
        ).strip().lower() or "n"
        if acao_net == "r":
            online, status_rede = verificar_conexao_internet()
            print(f"  Status: {'[ONLINE]' if online else f'[OFFLINE] {status_rede}'}")
            continue
        if acao_net in ("s", "sim", "yes"):
            break
        print()
        print(f"  {C}Tudo bem! Conecte-se à internet e execute novamente: python main.py{R}")
        print()
        return 0

    oai_disponiveis = _carregar_oai_padrao()
    estado_etapa1: Optional[Dict] = None
    apis_sel: List[str] = []
    oai_endpoints: List[OaiEndpoint] = []
    bloco_label = "geral"
    nome_pesquisa = ""
    pasta_pesquisa = Path("pesquisas")
    caminho_txt = Path("DESCRITORES_MODELO.txt")
    academic_email = os.getenv("ACADEMIC_EMAIL", "").strip()
    queries_salvas_etapa4: Optional[List[Tuple[QueryItem, str]]] = None
    queries_finais: List[QueryItem] = []

    etapa_macro = 0
    while etapa_macro <= 4:
        # ETAPA 0 — Início do Assistente
        if etapa_macro == 0:
            while True:
                resp = input_sn(f"{N}Deseja iniciar uma nova pesquisa?{R}")
                if resp in ("n", "nao", "não", "no"):
                    print()
                    print(f"  {C}Tudo bem! Quando quiser pesquisar, execute: python main.py{R}")
                    print()
                    return 0
                if resp in ("s", "sim", "yes"):
                    transicao_etapa("Nova pesquisa iniciada! Seguindo para a Etapa 1.1 (Seleção de Fontes)...", cor=V)
                    etapa_macro = 1
                    break
                exibir_erro_etapa(
                    "INÍCIO DO ASSISTENTE",
                    "Resposta inválida. Digite apenas 's' para sim ou 'n' para não.",
                    "Digite 's' para iniciar ou 'n' para sair.",
                )

        # ETAPA 1 — Seleção de Fontes (1.1, 1.2a e 1.2b)
        elif etapa_macro == 1:
            res_1, voltar_inicio = _selecionar_fontes_reversivel(oai_disponiveis, estado_anterior=estado_etapa1)
            if voltar_inicio or res_1 is None:
                transicao_etapa("Retornando para o início do assistente...", cor=A)
                etapa_macro = 0
                continue
            apis_sel, oai_endpoints, bloco_label, estado_etapa1 = res_1
            transicao_etapa("Etapa 1 concluída! Avançando para a Etapa 2 (Identificação da Pesquisa)...", cor=V)
            etapa_macro = 2

        # ETAPA 2 — Identificação da Pesquisa
        elif etapa_macro == 2:
            pasta_preview = nome_pesquisa or "<nome_da_pesquisa>"
            linhas_corpo_2 = [
                f"{C}• Para que serve:{R}",
                "  Cria uma pasta exclusiva para organizar suas planilhas Excel (.xlsx), CSV, descritores",
                "  e relatório de auditoria, totalmente isolados de outras pesquisas.",
                "",
                f"{V}• Como preencher:{R}",
                f"  Digite um nome curto sem espaços especiais (ex: {A}pesquisa_01{R}, {A}estudo_defesa_2026{R}).",
                "",
                f"{A}• Destino onde será criada a pasta da pesquisa:{R}",
                f"  {CINZA}.../academic-metasearch/pesquisas/{A}{pasta_preview}{R}{CINZA}/{R}",
            ]
            desenhar_quadro_multi(
                [
                    [f"{N}[ETAPA 2 — IDENTIFICAÇÃO DA PESQUISA]{R}"],
                    linhas_corpo_2,
                ],
                cor_borda=A,
                largura=LARGURA_QUADRO,
            )
            print()
            print(f"  {N}Navegação (Voltar):{R}")
            print(f"    • Digite {A}v{R} para voltar para Etapa 1.2a (Fontes Ativas e Resumo)")
            print()

            base_pesquisas = Path("pesquisas")
            recriar_txt = False
            voltou_2 = False
            while True:
                rotulo_p2 = f"Nome da pesquisa [Enter = manter '{nome_pesquisa}']:" if nome_pesquisa else "Nome da pesquisa:"
                nome_digitado = input_campo_setas(rotulo_p2).strip()
                if nome_digitado.lower() in ("v", "voltar", "<"):
                    voltou_2 = True
                    break
                if not nome_digitado and nome_pesquisa:
                    break
                try:
                    candidato_nome = normalizar_nome_pesquisa(nome_digitado)
                except ValueError as exc:
                    exibir_erro_etapa(
                        "ETAPA 2 (IDENTIFICAÇÃO DA PESQUISA)",
                        str(exc),
                        "Informe um nome específico (ex: pesquisa_01) que não seja reservado.",
                    )
                    continue

                conf_nome = input_sn(f"Confirmar nome da pesquisa '{A}{candidato_nome}{R}'")
                if conf_nome in ("n", "nao", "não", "no"):
                    transicao_etapa("Ok, digite outro nome para a pesquisa:", cor=A)
                    continue

                nome_pesquisa = candidato_nome
                pasta_pesquisa = base_pesquisas / nome_pesquisa
                caminho_txt_prev = pasta_pesquisa / f"{nome_pesquisa}.txt"
                if pasta_pesquisa.exists():
                    print()
                    print(f"  {A}Já existe uma pesquisa salva com o nome '{nome_pesquisa}'.{R}")
                    print(f"    {V}[1]{R} Iniciar busca nova nessa pasta (limpa resultados anteriores)")
                    print(f"    {C}[2]{R} Escolher outro nome")
                    acao = input(f"  Escolha [Enter = {V}1{R}]: ").strip() or "1"
                    if acao == "2":
                        continue
                    limpar_resultados_pasta(pasta_pesquisa)
                    if caminho_txt_prev.exists():
                        manter = input_sn(f"Aproveitar '{caminho_txt_prev.name}' existente?")
                        recriar_txt = manter in ("n", "nao", "não", "no")
                break

            if voltou_2:
                transicao_etapa("Retornando para Etapa 1.2a (Fontes Ativas — estado preservado)...", cor=A)
                etapa_macro = 1
                continue

            pasta_pesquisa, caminho_txt = criar_workspace_pesquisa(
                nome_pesquisa, base_dir=base_pesquisas, recriar_txt=recriar_txt
            )
            transicao_etapa("Etapa 2 concluída! Avançando para a Etapa 3 (Identificação Acadêmica)...", cor=V)
            etapa_macro = 3

        # ETAPA 3 — E-mail Acadêmico
        elif etapa_macro == 3:
            linhas_corpo_3 = [
                f"{C}• Para que serve:{R}",
                "  APIs abertas (Crossref, OpenAlex) concedem fila prioritária ('Polite Pool') e maior",
                "  estabilidade nas requisições quando um e-mail institucional válido é informado (sem senha nem spam).",
                "",
                f"{V}• Como preencher:{R}",
                f"  Digite um e-mail com '@' (ex: {A}nome@unesp.br{R}),",
                "  ou pressione [Enter] sem digitar nada para seguir EM BRANCO (sem identificação cortês).",
            ]
            desenhar_quadro_multi(
                [
                    [f"{N}[ETAPA 3 — IDENTIFICAÇÃO ACADÊMICA (OPCIONAL)]{R}"],
                    linhas_corpo_3,
                ],
                cor_borda=C,
                largura=LARGURA_QUADRO,
            )
            print()
            print(f"  {N}Navegação (Voltar):{R}")
            print(f"    • Digite {A}v{R} para voltar para Etapa 2 (Identificação da Pesquisa)")
            print()

            voltou_3 = False
            while True:
                rotulo_p3 = f"Seu e-mail institucional [Enter = manter '{academic_email}']:" if academic_email else "Seu e-mail institucional [Enter = deixar em branco]:"
                digitado = input_campo_setas(rotulo_p3).strip()
                if digitado.lower() in ("v", "voltar", "<"):
                    voltou_3 = True
                    break

                if not digitado:
                    if academic_email:
                        conf_manter = input_sn(f"Manter e-mail '{A}{academic_email}{R}'?")
                        if conf_manter in ("n", "nao", "não", "no"):
                            academic_email = ""
                            continue
                        break
                    conf_branco = input_sn("Nenhum e-mail digitado (seguirá EM BRANCO, sem identificação prioritária). Confirmar?")
                    if conf_branco not in ("n", "nao", "não", "no"):
                        academic_email = ""
                        os.environ.pop("ACADEMIC_EMAIL", None)
                        print(f"  {V}[OK]{R} Seguindo sem e-mail informado (em branco).")
                        break
                    continue

                if "@" not in digitado or "." not in digitado.split("@", 1)[-1]:
                    exibir_erro_etapa(
                        "ETAPA 3 (VALIDAÇÃO DE E-MAIL)",
                        f"'{digitado}' NÃO é um endereço de e-mail válido (falta '@' ou domínio).",
                        "Informar um texto que não é e-mail pode gerar falhas nas APIs. Digite 'n' para corrigir.",
                    )
                    conf_invalido = input_sn(f"Isto não é um e-mail válido. Confirmar '{VERM}{digitado}{R}' mesmo assim?")
                    if conf_invalido in ("s", "sim", "yes"):
                        academic_email = digitado
                        os.environ["ACADEMIC_EMAIL"] = academic_email
                        break
                    continue

                conf_email = input_sn(f"Confirmar e-mail '{A}{digitado}{R}'")
                if conf_email not in ("n", "nao", "não", "no"):
                    academic_email = digitado
                    os.environ["ACADEMIC_EMAIL"] = academic_email
                    print(f"  {V}[OK]{R} E-mail registrado: {A}{academic_email}{R}")
                    break

            if voltou_3:
                transicao_etapa("Retornando para Etapa 2 (Identificação da Pesquisa)...", cor=A)
                etapa_macro = 2
                continue

            transicao_etapa("Etapa 3 concluída! Avançando para a Etapa 4.1 (Definição das Buscas)...", cor=V)
            etapa_macro = 4

        # ETAPA 4 — Definição das Buscas (4.1) + Pré-Visualização (4.2)
        elif etapa_macro == 4:
            while True:
                secao_topo_4 = [
                    f"{N}[ETAPA 4.1 — DEFINIÇÃO DAS BUSCAS / DESCRITORES]{R}",
                    "Escolha como montar suas palavras-chave e expressões booleanas.",
                ]
                secao_acoes_4 = [f"{N}Ações principais:{R}"]
                if queries_salvas_etapa4:
                    secao_acoes_4.append(f"  {V}[0]{R} Manter as {len(queries_salvas_etapa4)} busca(s) já montadas e ir para Etapa 4.2 (Pré-Visualização)")
                secao_acoes_4.extend([
                    f"  {V}[1]{R} Assistente Guiado no Terminal (conduz passo a passo sem exigir sintaxe prévia)",
                    f"  {C}[2]{R} Modo Avançado: editar manualmente o arquivo '{caminho_txt.name}' com limites e links",
                ])
                secao_nav_4 = [
                    f"{N}Navegação (Voltar):{R}",
                    f"  {A}[3]{R} Voltar para Etapa 3 (Identificação Acadêmica)",
                    f"  {A}[4]{R} Voltar para Etapa 1.2a (Fontes Ativas)",
                ]
                desenhar_quadro_multi(
                    [secao_topo_4, secao_acoes_4, secao_nav_4],
                    cor_borda=V,
                    largura=LARGURA_QUADRO,
                )
                esc_padrao4 = "0" if queries_salvas_etapa4 else "1"
                modo = input(f"  Escolha [Enter = {V}{esc_padrao4}{R}]: ").strip().lower() or esc_padrao4

                if modo == "4":
                    transicao_etapa("Retornando para Etapa 1.2a (Fontes Ativas — estado preservado)...", cor=A)
                    etapa_macro = 1
                    break
                if modo in ("3", "v", "voltar"):
                    transicao_etapa("Retornando para Etapa 3 (Identificação Acadêmica)...", cor=A)
                    etapa_macro = 3
                    break

                if modo == "0" and queries_salvas_etapa4:
                    queries_com_idioma = list(queries_salvas_etapa4)
                elif modo == "1":
                    transicao_etapa("Abrindo Construtor Booleano Guiado...", cor=V)
                    queries_com_idioma = executar_construtor_guiado(apis_sel)
                    queries_salvas_etapa4 = list(queries_com_idioma)
                    _salvar_queries_no_txt(caminho_txt, queries_com_idioma)
                elif modo == "2":
                    transicao_etapa("Abrindo Modo Avançado (.txt)...", cor=C)
                    print()
                    print(f"  {C}[ABRINDO MODO AVANÇADO]{R} Abrindo '{caminho_txt.name}' em uma janela à frente...")
                    abriu = abrir_arquivo_editor(caminho_txt)
                    if not abriu:
                        print(f"  {A}[AVISO]{R} Abra manualmente para editar: {caminho_txt.resolve()}")
                    print(f"  Salve o arquivo ({V}Ctrl + S{R}) após editar seus descritores no final.")
                    conf_txt = input_sn(f"{N}Arquivo salvo! Carregar para pré-visualização?{R} (ou 'v' voltar)")
                    if conf_txt in ("v", "voltar"):
                        continue
                    if conf_txt in ("n", "nao", "não", "no"):
                        print()
                        print(f"  {A}Busca cancelada.{R}")
                        print()
                        return 0
                    try:
                        lidas = carregar_keywords_txt(caminho_txt)
                        queries_com_idioma = [(q, "multi") for q in lidas]
                        queries_salvas_etapa4 = list(queries_com_idioma)
                    except (FileNotFoundError, ValueError) as exc:
                        exibir_erro_etapa(
                            "ETAPA 4.1 (ARQUIVO .TXT)",
                            str(exc),
                            f"Verifique se o arquivo '{caminho_txt.name}' possui ao menos 1 linha válida.",
                        )
                        continue
                else:
                    exibir_erro_etapa(
                        "ETAPA 4.1 (DEFINIÇÃO DAS BUSCAS)",
                        f"Opção '{modo}' não existe neste menu.",
                        "Digite 1, 2, 3 ou 4 (ou 0 se já houver buscas salvas).",
                    )
                    transicao_etapa("Repetindo Etapa 4.1...", cor=A)
                    continue

                transicao_etapa("Avançando para Etapa 4.2 (Pré-Visualização Completa por Indexador)...", cor=A)
                acao_prev, itens_prontos, lista_atualizada = _previsualizar_e_personalizar_por_indexer(queries_com_idioma, apis_sel)
                queries_salvas_etapa4 = list(lista_atualizada)
                if modo == "1":
                    _salvar_queries_no_txt(caminho_txt, lista_atualizada)
                if acao_prev == "voltar_fontes":
                    transicao_etapa("Retornando para Etapa 1.2a (Fontes Ativas — buscas mantidas em memória!)...", cor=A)
                    etapa_macro = 1
                    break
                if acao_prev == "voltar":
                    transicao_etapa("Retornando para Etapa 4.1 (Definição das Buscas)...", cor=A)
                    continue
                queries_finais = itens_prontos
                etapa_macro = 99
                break

    profile = carregar_domain_profile(None)
    settings = Settings.from_env(
        output_dir=str(pasta_pesquisa),
        score_minimo=profile.score_minimo_recomendado,
        academic_email=academic_email,
    )

    transicao_etapa(f"Iniciando execução paralela | Seleção: {bloco_label} | Consultas: {len(queries_finais)}", cor=V)
    try:
        df = executar_pipeline(
            queries=queries_finais,
            settings=settings,
            profile=profile,
            oai_endpoints=oai_endpoints,
            apis_selecionadas=apis_sel,
            bloco=bloco_label,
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
