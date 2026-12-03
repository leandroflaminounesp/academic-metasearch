from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Tuple
import os
import re
import shutil
import subprocess
import sys

from metasearch.config import Settings
from metasearch.connectors import (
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
from metasearch.query_builder import executar_construtor_guiado
from metasearch.resilience import verificar_conexao_internet
from metasearch.storage import limpar_resultados_pasta


def _eh_wsl() -> bool:
    proc = Path("/proc/version")
    if proc.exists():
        return "microsoft" in proc.read_text(encoding="utf-8", errors="ignore").lower()
    return False


def abrir_arquivo_editor(caminho: Path) -> bool:
    """Abre o .txt em janela externa à frente da tela (sem embutir dentro do terminal)."""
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


def desenhar_quadro(
    titulo: str,
    linhas_conteudo: List[str],
    cor_borda: str = BarraProgressoVisual.CIANO,
    largura: int = 78,
) -> None:
    """Desenha um card fechado com bordas arredondadas e cores ANSI no terminal."""
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    C = cor_borda
    largura_int = max(largura - 4, 20)

    print(f"\n  {C}╭{'─' * (largura - 2)}╮{R}")
    tit_clean = re.sub(r"\033\[[0-9;]*m", "", titulo)[:largura_int]
    pad_tit = largura_int - len(tit_clean)
    print(f"  {C}│{R} {N}{titulo}{R}{' ' * max(pad_tit, 0)} {C}│{R}")

    if linhas_conteudo:
        print(f"  {C}├{'─' * (largura - 2)}┤{R}")
        for lin in linhas_conteudo:
            lin_clean = re.sub(r"\033\[[0-9;]*m", "", lin)[:largura_int]
            pad_lin = largura_int - len(lin_clean)
            print(f"  {C}│{R} {lin}{' ' * max(pad_lin, 0)} {C}│{R}")

    print(f"  {C}╰{'─' * (largura - 2)}╯{R}")


def transicao_etapa(msg: str = "Avançando para a próxima etapa...") -> None:
    """Imprime uma transição visual elegante com seta entre quadros."""
    V = BarraProgressoVisual.VERDE
    CINZA = BarraProgressoVisual.CINZA
    R = BarraProgressoVisual.RESET
    print(f"\n  {CINZA}│{R}")
    print(f"  {V}▼ {msg}{R}")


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
    CINZA = BarraProgressoVisual.CINZA

    oai_lista = _carregar_oai_padrao()
    oai_nomes = ", ".join(ep.codigo for ep in oai_lista) if oai_lista else "nenhum configurado"
    badge_rede = f"{V}[ONLINE]{R}" if online else f"{VERM}[OFFLINE]{R}"

    print(f"""
  {A}╭{'─' * 98}╮{R}
  {A}│{R}  {N}MOTOR FEDERADO DE BUSCA ACADÊMICA{R}  |  {badge_rede}{' ' * 49}{A}│{R}
  {A}├{'─' * 98}┤{R}
  {A}│{R}  Consulte diversas bases científicas gratuitas ao mesmo tempo e receba resultados organizados.    {A}│{R}
  {A}│{R}  Zero chaves de API | 100% Fontes Abertas Gratuitas | Metabusca Federada e Resiliente             {A}│{R}
  {A}╰{'─' * 98}╯{R}

  {N}TABELA DE GRUPOS E FONTES INTEGRADAS:{R}

  ┌──────┬──────────────────────┬─────────┬──────────────────────────────────────────┐
  │ Cód. │ Grupo Temático       │ Fontes  │ Foco da Cobertura Bibliográfica          │
  ├──────┼──────────────────────┼─────────┼──────────────────────────────────────────┤
  │ {A}[1]{R}  │ geral                │ 9 bases │ Literatura mundial aberta multidisciplinar│
  │      │   ├ 1a: Globais      │ (6)     │ OpenAlex, Crossref, DOAJ, OpenAIRE...    │
  │      │   └ 1b: Brasil/LatAm │ (3)     │ BDTD, Oasisbr, LA Referencia             │
  │ {A}[2]{R}  │ brasil               │ 2 subs  │ Teses, dissertações e produção nacional  │
  │      │   ├ 2a: Portais      │ (3)     │ BDTD, Oasisbr, LA Referencia             │
  │      │   └ 2b: OAI-PMH      │ (4)     │ UNESP, IPEA, UNICAMP, DIALNET            │
  │ {A}[3]{R}  │ saude                │ 4 bases │ Medicina, saúde pública e biomédicas     │
  │ {A}[4]{R}  │ educacao             │ 5 bases │ Educação, pedagogia e políticas (ERIC)   │
  │ {A}[5]{R}  │ exatas (3 bases)     │ 3 bases │ Computação, engenharias, física (arXiv)  │
  │ {A}[6]{R}  │ todos                │ 18 font │ 14 bases diretas + 4 repositórios OAI    │
  └──────┴──────────────────────┴─────────┴──────────────────────────────────────────┘

  {C}Dica de Cobertura:{R}
  - Revistas SciELO já são cobertas pelas bases globais (OpenAlex, Crossref, DOAJ).
  - Teses e dissertações brasileiras são cobertas por BDTD, Oasisbr e repositórios OAI-PMH.
  - Conectores legados (SciELO direto, BrCris, HAL) continuam disponíveis via CLI (--apis).
""")


def _exibir_fontes_unificadas(
    apis_base: List[str],
    oai_base: List[OaiEndpoint],
    apis_ativas: List[str],
    oai_ativos: List[OaiEndpoint],
    mostrar_todas_marcadas: bool = False,
) -> List[Tuple[str, str]]:
    """
    Exibe todas as fontes organizadas em colunas verticais naturais (lendo de cima para baixo),
    com numeração limpa e sem poluição visual.
    """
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
    titulo_hdr = (
        f"Fontes disponíveis na seleção ({len(apis_base) + len(oai_base)}):"
        if mostrar_todas_marcadas
        else f"Fontes ativas ({total_ativas} = {len(apis_ativas)} bases diretas + {len(oai_ativos)} repositórios OAI-PMH):"
    )
    print(f"\n  {N}{titulo_hdr}{R}")

    num = 1
    if rest_show:
        print(f"  {C}[Bases de Busca Direta]{R}")
        rest_itens = []
        for nome in rest_show:
            ativo = nome in apis_ativas
            cor_num = V if ativo else CINZA
            rest_itens.append((f"{cor_num}{num:>2}.{R} {nome:<16}", ("rest", nome)))
            num += 1

        # Formata em 3 colunas verticais (leitura de cima para baixo)
        n_linhas = (len(rest_itens) + 2) // 3
        for r in range(n_linhas):
            cols_txt = []
            for col in range(3):
                idx = col * n_linhas + r
                if idx < len(rest_itens):
                    cols_txt.append(rest_itens[idx][0])
            print("    " + "   ".join(cols_txt))
        for _, par in rest_itens:
            mapa_seq.append(par)

    if oai_show:
        print(f"  {A}[Repositórios Universitários OAI-PMH (colheita de catálogo)]{R}")
        oai_itens = []
        for cod in oai_show:
            ativo = cod in oai_codigos_ativos
            cor_num = A if ativo else CINZA
            oai_itens.append((f"{cor_num}{num:>2}.{R} {cod:<20}", ("oai", cod)))
            num += 1

        n_linhas_oai = (len(oai_itens) + 1) // 2
        for r in range(n_linhas_oai):
            cols_txt = []
            for col in range(2):
                idx = col * n_linhas_oai + r
                if idx < len(oai_itens):
                    cols_txt.append(oai_itens[idx][0])
            print("    " + "   ".join(cols_txt))
        for _, par in oai_itens:
            mapa_seq.append(par)

    return mapa_seq


def _selecionar_fontes_reversivel(
    oai_disponiveis: List[OaiEndpoint],
) -> Tuple[List[str], List[OaiEndpoint], str]:
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET
    VERM = "\033[91m"

    while True:
        desenhar_quadro(
            "[ETAPA 1/4]  1. SELEÇÃO DE FONTES (GRUPOS, SUBGRUPOS OU BASES)",
            [
                "Dica: Se não souber qual escolher, digite 6 (todos) e filtre pelos números.",
                "Exemplos: oasisbr | bdtd, oasisbr | 2a | 1 (geral) | 1, 3 (geral+saúde) | 6",
            ],
            cor_borda=BarraProgressoVisual.CIANO,
        )
        while True:
            escolha_raw = input(
                f"  Digite grupo(s), subgrupo(s) ou base(s) desejada(s) [Enter = {A}geral{R}]: "
            ).strip() or "geral"
            try:
                apis_base_grupo, usar_oai, etiquetas = resolver_selecao_combinada(escolha_raw)
            except ValueError as exc:
                print(f"  {VERM}[AVISO] {exc}{R}")
                continue

            oai_base_grupo = list(oai_disponiveis) if usar_oai else []
            total_fontes = len(apis_base_grupo) + len(oai_base_grupo)
            resumo_str = f"{'+'.join(etiquetas)} ({total_fontes} fonte(s))"
            conf_bloco = input(f"  Confirmar seleção '{resumo_str}'? [s/n]: ").strip().lower()
            if conf_bloco not in ("n", "nao", "não", "no"):
                break

        apis_sel = list(apis_base_grupo)
        oai_sel = list(oai_base_grupo)

        while True:
            _exibir_fontes_unificadas(
                apis_base_grupo, oai_base_grupo, apis_sel, oai_sel, mostrar_todas_marcadas=False
            )
            print(f"\n  {N}O que deseja fazer:{R}")
            print(f"    {V}[1]{R} Confirmar estas fontes e avançar")
            print(f"    {C}[2]{R} Escolher pelos números quais fontes deseja manter (ex: 1, 2, 5, 18)")
            print(f"    {A}[3]{R} Voltar para escolher outros grupos ou bases")
            dec = input("  Escolha [Enter = 1]: ").strip() or "1"

            if dec == "3":
                break
            if dec == "2":
                mapa_full = _exibir_fontes_unificadas(
                    apis_base_grupo, oai_base_grupo, apis_sel, oai_sel, mostrar_todas_marcadas=True
                )
                chaves_full = [f"{tp}:{cd}" for tp, cd in mapa_full]
                nums_raw = input(
                    "  Digite os números desejados (ex: 1, 3, 18) [Enter = manter atuais]: "
                ).strip()
                if nums_raw:
                    try:
                        escolhidos = filtrar_itens_por_entrada(chaves_full, nums_raw)
                        novas_apis = [e.split(":", 1)[1] for e in escolhidos if e.startswith("rest:")]
                        cods_oai = {e.split(":", 1)[1] for e in escolhidos if e.startswith("oai:")}
                        novos_oai = [ep for ep in oai_base_grupo if ep.codigo in cods_oai]
                        apis_sel = novas_apis
                        oai_sel = novos_oai
                    except ValueError as exc:
                        print(f"  {VERM}[AVISO] {exc}{R}")
                continue
            if dec == "1":
                return apis_sel, oai_sel, "+".join(etiquetas)
            print(f"  {VERM}[AVISO] Opção inválida.{R}")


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
            f"PRÉ-VISUALIZAÇÃO: ADAPTAÇÃO POR INDEXADOR ({len(estado)} consulta(s))",
            [
                "Cada indexador recebe a query formatada para seus limites e sintaxe.",
                "O filtro NOT completo e pontuação BM25 são aplicados localmente com rigor.",
            ],
            cor_borda=BarraProgressoVisual.AMARELO,
        )

        limite_exib = len(estado) if len(estado) <= 12 else 6
        for idx_q, (qi, idioma, apis_alvo, mapa) in enumerate(estado[:limite_exib], start=1):
            print(f"\n  {N}[{idx_q}] ({idioma.upper()}) {qi.eixo}{R}: {qi.query_canonica}")
            if not apis_alvo:
                print(f"      {C}(Somente OAI-PMH / filtragem local com os termos acima){R}")
                continue
            for api in apis_alvo:
                q_adapt, st, nota = mapa[api]
                cor = V if st == "OK" else (C if st == "ADAPTADA" else VERM)
                print(f"      {cor}[{st:<8}]{R} {api:<14} -> {q_adapt}")
                if st != "OK":
                    print(f"                                   {CINZA}Motivo:{R} {nota}")

        if len(estado) > limite_exib:
            print(
                f"\n  {CINZA}... (+ {len(estado) - limite_exib} consultas adicionais com a mesma adaptação por indexador) ...{R}"
            )

        print(f"\n  {N}O QUE DESEJA FAZER?{R}")
        print(f"    {V}[1]{R} Aprovar pré-visualização e INICIAR BUSCA agora")
        print(f"    {C}[2]{R} Editar ou EXCLUIR uma busca da lista")
        print(f"    {C}[3]{R} Ajustar expressão apenas para um indexador específico")
        print(f"    {A}[4]{R} Voltar para refazer as buscas do início")
        escolha = input("  Escolha [Enter = 1]: ").strip().lower() or "1"

        if escolha in ("4", "v", "voltar"):
            return "voltar", [], lista_q

        if escolha == "2":
            print(f"\n  {N}GERENCIAR BUSCAS GERADAS ({len(estado)}):{R}")
            for idx_q, (qi, idioma, _, _) in enumerate(estado[:25], start=1):
                print(f"    {idx_q:>2}. [{idioma.upper()}] {qi.eixo} | {qi.query_canonica}")
            if len(estado) > 25:
                print(f"    {CINZA}... (exibindo 25 de {len(estado)}) ...{R}")
            print(f"  {C}Dica:{R} digite o número (ex: 2), ou 'pt' para excluir todas PT, ou 'en' para excluir todas EN.")
            alvo_raw = input("  Qual busca editar/excluir [Enter = voltar]: ").strip().lower()
            if not alvo_raw or alvo_raw in ("v", "voltar"):
                continue
            if alvo_raw in ("pt", "en"):
                restantes = [(q, idm) for (q, idm) in lista_q if idm != alvo_raw]
                if not restantes:
                    print(f"  {VERM}[AVISO] Não é possível excluir todas as buscas da lista.{R}")
                    continue
                lista_q = restantes
                estado = _reconstruir_estado()
                print(f"  {V}[OK] Buscas '{alvo_raw.upper()}' removidas!{R}")
                continue
            if not alvo_raw.isdigit() or not (1 <= int(alvo_raw) <= len(lista_q)):
                print(f"  {VERM}[AVISO] Número inválido.{R}")
                continue
            pos = int(alvo_raw) - 1
            qi_sel, idm_sel = lista_q[pos]
            acao_q = input(f"  Busca {alvo_raw} ('{qi_sel.eixo}'): [E]ditar expressão ou e[X]cluir? [e/x/v]: ").strip().lower()
            if acao_q == "x":
                if len(lista_q) <= 1:
                    print(f"  {VERM}[AVISO] É preciso manter pelo menos 1 busca na lista.{R}")
                    continue
                lista_q.pop(pos)
                estado = _reconstruir_estado()
                print(f"  {V}[OK] Busca '{qi_sel.eixo}' removida!{R}")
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
                    print(f"  {V}[OK] Busca '{qi_sel.eixo}' atualizada!{R}")
            continue

        if escolha == "3":
            if not any(apis for _, _, apis, _ in estado):
                print(f"  {VERM}[AVISO] Não há bases REST selecionadas para ajustar.{R}")
                continue
            q_idx = 0
            if len(estado) > 1:
                num_q = input(f"  Ajustar qual busca (1 a {len(estado)})? [Enter = 1]: ").strip() or "1"
                if not num_q.isdigit() or not (1 <= int(num_q) <= len(estado)):
                    print(f"  {VERM}[AVISO] Número inválido.{R}")
                    continue
                q_idx = int(num_q) - 1
            qi_alvo, _, apis_alvo, mapa_alvo = estado[q_idx]
            api_escolhida = input(
                f"  Qual indexador ajustar ({', '.join(apis_alvo)})? "
            ).strip().lower()
            if api_escolhida not in mapa_alvo:
                print(f"  {VERM}[AVISO] Indexador '{api_escolhida}' não está nesta busca.{R}")
                continue
            print(f"  Atual para {api_escolhida}: {mapa_alvo[api_escolhida][0]}")
            nova_str = input("  Digite a nova expressão para este indexador [Enter = cancelar]: ").strip()
            if nova_str:
                mapa_alvo[api_escolhida] = (nova_str, "ADAPTADA", "Personalizada manualmente pelo pesquisador.")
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

        print(f"  {VERM}[AVISO] Digite 1, 2, 3 ou 4.{R}")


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
        print(f"\n  {C}Tudo bem! Conecte-se à internet e execute novamente: python main.py{R}\n")
        return 0

    while True:
        resp = input(f"  {N}Deseja iniciar uma nova pesquisa? [s/n]: {R}").strip().lower()
        if resp in ("n", "nao", "não", "no"):
            print(f"\n  {C}Tudo bem! Quando quiser pesquisar, execute: python main.py{R}\n")
            return 0
        if resp in ("s", "sim", "yes"):
            break
        print(f"  {VERM}[AVISO] Resposta inválida. Digite apenas 's' para sim ou 'n' para não.{R}")

    # 1. Seleção Combinatória e Unificada de Fontes
    oai_disponiveis = _carregar_oai_padrao()
    apis_sel, oai_endpoints, bloco_label = _selecionar_fontes_reversivel(oai_disponiveis)
    transicao_etapa("Fontes confirmadas! Definindo identificação da pesquisa...")

    # 2. Identificação da Pesquisa (Pasta exclusiva)
    desenhar_quadro(
        "[ETAPA 2/4]  2. IDENTIFICAÇÃO DA PESQUISA",
        [
            "Cada pesquisa recebe uma pasta exclusiva e isolada em pesquisas/<nome>/",
            "O arquivo raiz DESCRITORES_MODELO.txt permanece 100% protegido.",
        ],
        cor_borda=BarraProgressoVisual.AMARELO,
    )
    base_pesquisas = Path("pesquisas")
    recriar_txt = False
    while True:
        nome_digitado = input(
            f"  Dê um nome para esta pesquisa (ex: {A}pesquisa_01; tema_aula_1; estudo_2026{R}): "
        ).strip()
        try:
            nome_pesquisa = normalizar_nome_pesquisa(nome_digitado)
        except ValueError as exc:
            print(f"  {VERM}[AVISO] {exc}{R}")
            continue

        pasta_pesquisa = base_pesquisas / nome_pesquisa
        caminho_txt_prev = pasta_pesquisa / f"{nome_pesquisa}.txt"
        if pasta_pesquisa.exists():
            print(f"\n  {A}Já existe uma pesquisa salva com o nome '{nome_pesquisa}'.{R}")
            print(f"    {V}[1]{R} Iniciar busca nova nessa pasta")
            print(f"    {C}[2]{R} Escolher outro nome")
            acao = input("  Escolha [Enter = 1]: ").strip() or "1"
            if acao == "2":
                continue
            limpar_resultados_pasta(pasta_pesquisa)
            if caminho_txt_prev.exists():
                manter = input(
                    f"  Aproveitar o arquivo '{caminho_txt_prev.name}' existente [s] ou abrir um modelo limpo [n]? [s/n]: "
                ).strip().lower()
                recriar_txt = manter in ("n", "nao", "não", "no")
        break

    pasta_pesquisa, caminho_txt = criar_workspace_pesquisa(
        nome_pesquisa, base_dir=base_pesquisas, recriar_txt=recriar_txt
    )
    transicao_etapa("Pesquisa configurada! Registrando identificação cortês...")

    # 3. E-mail Acadêmico
    desenhar_quadro(
        "[ETAPA 3/4]  3. IDENTIFICAÇÃO ACADÊMICA (POLITE POOL)",
        [
            "E-mail institucional opcional para ganho de prioridade nas APIs abertas.",
            "Não exige cadastro nem senha (Crossref/OpenAlex Polite Pool).",
        ],
        cor_borda=BarraProgressoVisual.CIANO,
    )
    email_padrao = os.getenv("ACADEMIC_EMAIL", "pesquisador@instituicao.br")
    while True:
        digitado = input(f"  Informe seu e-mail institucional [Enter = {A}{email_padrao}{R}]: ").strip()
        email_candidato = digitado or email_padrao
        conf_email = input(f"  Confirmar e-mail '{email_candidato}'? [s/n]: ").strip().lower()
        if conf_email not in ("n", "nao", "não", "no"):
            academic_email = email_candidato
            os.environ["ACADEMIC_EMAIL"] = academic_email
            print(f"  {V}[OK]{R} E-mail registrado: {A}{academic_email}{R}")
            break

    # 4. Definição das Buscas + Pré-Visualização com Edição/Exclusão
    queries_finais: List[QueryItem] = []
    transicao_etapa("Identificação validada! Definindo estratégia de busca...")

    while True:
        desenhar_quadro(
            "[ETAPA 4/4]  4. DEFINIÇÃO DAS BUSCAS / DESCRITORES",
            [
                f"[1] Assistente Guiado no Terminal (monta expressões booleanas passo a passo)",
                f"[2] Modo Avançado: editar o arquivo '{caminho_txt.name}' manualmente",
            ],
            cor_borda=BarraProgressoVisual.VERDE,
        )
        modo = input("  Escolha [Enter = 1]: ").strip() or "1"

        if modo == "1":
            queries_com_idioma = executar_construtor_guiado(apis_sel)
            _salvar_queries_no_txt(caminho_txt, queries_com_idioma)
        elif modo == "2":
            print(f"\n  {C}[ABRINDO MODO AVANÇADO]{R} Abrindo '{caminho_txt.name}' em uma janela à frente...")
            abriu = abrir_arquivo_editor(caminho_txt)
            if not abriu:
                print(f"  {A}[AVISO]{R} Abra manualmente para editar: {caminho_txt.resolve()}")
            print(f"  Salve o arquivo ({V}Ctrl + S{R}) após editar seus descritores no final.")
            conf_txt = input(f"  {N}Arquivo salvo! Carregar para pré-visualização? [s/n]: {R}").strip().lower()
            if conf_txt in ("n", "nao", "não", "no"):
                print(f"\n  {A}Busca cancelada.{R}\n")
                return 0
            try:
                lidas = carregar_keywords_txt(caminho_txt)
                queries_com_idioma = [(q, "multi") for q in lidas]
            except (FileNotFoundError, ValueError) as exc:
                print(f"  {VERM}[ERRO NO ARQUIVO]{R} {exc}")
                continue
        else:
            print(f"  {VERM}[AVISO] Digite 1 ou 2.{R}")
            continue

        acao_prev, itens_prontos, lista_atualizada = _previsualizar_e_personalizar_por_indexer(queries_com_idioma, apis_sel)
        if modo == "1":
            _salvar_queries_no_txt(caminho_txt, lista_atualizada)
        if acao_prev == "voltar":
            continue
        queries_finais = itens_prontos
        break

    profile = carregar_domain_profile(None)
    settings = Settings.from_env(
        output_dir=str(pasta_pesquisa),
        score_minimo=profile.score_minimo_recomendado,
        academic_email=academic_email,
    )

    print(
        f"\n  {V}[INICIANDO]{R} Seleção: {A}{bloco_label}{R} | Consultas: {C}{len(queries_finais)}{R} | Pasta: {C}{pasta_pesquisa}/{R}"
    )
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
        print(f"\n  {V}[CONCLUÍDO]{R} Total de registros únicos encontrados: {N}{len(df)}{R}")
        if len(df) == 0:
            print(
                f"  {A}[DICA INTELIGENTE]{R} Nenhum trabalho encontrado. "
                "Tente usar menos termos juntos ou rodar a lista paralela em inglês."
            )
        print(f"  Pasta da pesquisa  : {settings.output_dir.resolve()}")
        print(f"  Planilha Excel     : {settings.excel_path.resolve()}")
        print(f"  Relatório Auditoria: {settings.log_path.resolve()}")

        abrir_pasta_saida(settings.output_dir)
        return 0
    except KeyboardInterrupt:
        print(f"\n  {A}[INTERRUPÇÃO]{R} Busca interrompida.")
        return 130
