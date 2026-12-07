from dataclasses import dataclass, field
from itertools import combinations
from math import comb
from typing import Callable, Dict, List, Optional, Tuple
import re
import sys

from metasearch.loaders import QueryItem, extrair_termos_de_query, extrair_termos_not
from metasearch.translator import verificar_ortografia_termos

VERMELHO = "\033[91m"
AMARELO = "\033[93m"
VERDE = "\033[92m"
CIANO = "\033[96m"
NEGRITO = "\033[1m"
SUBLINHADO = "\033[4m"
CINZA = "\033[90m"
BRANCO = "\033[97m"
MAGENTA = "\033[95m"
AZUL = "\033[94m"
RESET = "\033[0m"

SN_COLORIDO = f"[{VERDE}Sim (s){RESET} / {VERMELHO}Não (n){RESET}]"
LARGURA_QUADRO = 98
_RE_ANSI = re.compile(r"\033\[[0-9;]*m")


def vis_len(texto: str) -> int:
    """Retorna a largura visual real no terminal ignorando códigos de cor ANSI."""
    return len(_RE_ANSI.sub("", texto))


def _quebrar_linha_segura(texto: str, largura_util: int) -> List[str]:
    """Quebra linhas longas preservando cores ANSI e alinhando continuações."""
    if vis_len(texto) <= largura_util:
        return [texto]

    m_indent = re.match(r"^(?:\033\[[0-9;]*m)*(\s+)", texto)
    indent = m_indent.group(1)[:12] if m_indent else ""
    partes_ansi = re.split(r"(\033\[[0-9;]*m)", texto)
    linhas: List[str] = []
    linha_atual = ""
    vis_atual = 0
    estilos: List[str] = []

    def _fechar(s: str) -> str:
        return (s + RESET) if (estilos and not s.endswith(RESET)) else s

    def _iniciar() -> str:
        return indent + "".join(estilos)

    for bloco in partes_ansi:
        if not bloco:
            continue
        if _RE_ANSI.fullmatch(bloco):
            if bloco == RESET:
                estilos.clear()
            else:
                estilos.append(bloco)
            linha_atual += bloco
            continue
        for tok in re.findall(r"\S+|\s+", bloco):
            t_len = len(tok)
            if vis_atual + t_len <= largura_util:
                linha_atual += tok
                vis_atual += t_len
            elif t_len > largura_util:
                if vis_atual > len(indent):
                    linhas.append(_fechar(linha_atual.rstrip()))
                    linha_atual = _iniciar()
                    vis_atual = len(indent)
                rest = tok
                while rest:
                    esp = max(largura_util - vis_atual, 1)
                    pedaco, rest = rest[:esp], rest[esp:]
                    linha_atual += pedaco
                    vis_atual += len(pedaco)
                    if rest:
                        linhas.append(_fechar(linha_atual))
                        linha_atual = _iniciar()
                        vis_atual = len(indent)
            else:
                linhas.append(_fechar(linha_atual.rstrip()))
                linha_atual = _iniciar()
                vis_atual = len(indent)
                if not tok.isspace():
                    linha_atual += tok
                    vis_atual += t_len

    if linha_atual or not linhas:
        linhas.append(_fechar(linha_atual))
    return linhas


def desenhar_quadro_multi(
    secoes: List[List[str]],
    cor_borda: str = CIANO,
    largura: int = LARGURA_QUADRO,
) -> None:
    """Renderiza um quadro fechado com múltiplas seções perfeitamente alinhado."""
    largura_util = max(largura - 4, 40)
    print(f"\n  {cor_borda}╭{'─' * (largura - 2)}╮{RESET}")
    for idx_sec, linhas in enumerate(secoes):
        if idx_sec > 0:
            print(f"  {cor_borda}├{'─' * (largura - 2)}┤{RESET}")
        for lin in linhas:
            if not lin:
                print(f"  {cor_borda}│{RESET} {' ' * largura_util} {cor_borda}│{RESET}")
                continue
            for sub in _quebrar_linha_segura(lin, largura_util):
                pad = largura_util - vis_len(sub)
                print(f"  {cor_borda}│{RESET} {sub}{' ' * max(pad, 0)} {cor_borda}│{RESET}")
    print(f"  {cor_borda}╰{'─' * (largura - 2)}╯{RESET}")


def desenhar_quadro(
    titulo: str,
    linhas_conteudo: List[str],
    cor_borda: str = CIANO,
    largura: int = LARGURA_QUADRO,
) -> None:
    """Desenha um card fechado de 1 cabeçalho + corpo com alinhamento matemático."""
    secoes = [[f"{NEGRITO}{titulo}{RESET}"]]
    if linhas_conteudo:
        secoes.append(linhas_conteudo)
    desenhar_quadro_multi(secoes, cor_borda=cor_borda, largura=largura)


def transicao_etapa(
    msg: str,
    cor: str = VERDE,
    largura: int = LARGURA_QUADRO,
    destaque_modulo: bool = False,
) -> None:
    """Destaca a conclusão da etapa e a abertura evidente do próximo momento."""
    if destaque_modulo:
        print(f"\n  {cor}{'═' * largura}{RESET}")
        print(f"  {cor}{'═' * largura}{RESET}")
        print(f"  {cor}{NEGRITO}▸▸▸  {msg}  ◂◂◂{RESET}")
        print(f"  {cor}{'═' * largura}{RESET}")
        print(f"  {cor}{'═' * largura}{RESET}")
    else:
        print(f"\n  {CINZA}{'═' * largura}{RESET}")
        print(f"  {cor}{NEGRITO}▸▸▸ {msg}{RESET}")
        print(f"  {CINZA}{'═' * largura}{RESET}")


def desenhar_nav_opcional(linhas_nav: List[str], largura: int = LARGURA_QUADRO) -> None:
    """Exibe bloco separado de navegação regressiva opcional abaixo das instruções da seleção."""
    if not linhas_nav:
        return
    largura_util = max(largura - 4, 40)
    cab = f"┌─ {AMARELO}{NEGRITO}Navegação regressiva (opcional — caso queira voltar){CINZA} "
    pad_top = max((largura - 1) - vis_len(cab), 1)
    print(f"  {CINZA}{cab}{'─' * pad_top}┐{RESET}")
    for lin in linhas_nav:
        for sub in _quebrar_linha_segura(lin, largura_util):
            pad = largura_util - vis_len(sub)
            print(f"  {CINZA}│{RESET} {sub}{' ' * max(pad, 0)} {CINZA}│{RESET}")
    print(f"  {CINZA}└{'─' * (largura - 2)}┘{RESET}")


def exibir_erro_etapa(etapa_nome: str, motivo: str, instrucao: str = "") -> None:
    """Exibe quadro vermelho chamativo identificando a etapa e orientando a correção."""
    linhas = [f"{VERMELHO}Motivo:{RESET} {motivo}"]
    if instrucao:
        linhas.append(f"{AMARELO}Como corrigir:{RESET} {instrucao}")
    desenhar_quadro(f"[ERRO DE VALIDAÇÃO — {etapa_nome}]", linhas, cor_borda=VERMELHO)


def input_campo_setas(
    rotulo: str,
    largura_campo: int = 26,
    subtitulo: str = "",
    secao_nav: Optional[List[str]] = None,
) -> str:
    """
    Exibe campo de escolha valorizado e higiênico, com navegação opcional
    posicionada separadamente logo abaixo das instruções e próxima ao cursor.
    """
    if secao_nav:
        print()
        desenhar_nav_opcional(secao_nav)
    print()
    print(f"  {CIANO}{'─' * 76}{RESET}")
    print(f"  {CIANO}{NEGRITO}▶▶ {rotulo.lstrip()}{RESET}")
    if subtitulo:
        print(f"  {BRANCO}   {subtitulo}{RESET}")
    val = input(f"    {BRANCO}{NEGRITO}»{RESET} {AMARELO}{NEGRITO}")
    sys.stdout.write(RESET)
    sys.stdout.flush()
    return val


def input_sn(
    mensagem: str,
    padrao_vazio: Optional[str] = None,
    etapa_nome: str = "CONFIRMAÇÃO",
    permitir_voltar: bool = False,
) -> str:
    """
    Exibe pergunta [Sim (s) / Não (n)] com entrada OBRIGATÓRIA na linha abaixo
    (nunca ao lado e nunca aceita Enter em branco), imprimindo ↳ [Sim] / ↳ [Não].
    """
    while True:
        print()
        print(f"  {CIANO}{'─' * 76}{RESET}")
        sufixo_v = f"  {CINZA}|{RESET}  {AMARELO}[v] Voltar{RESET}" if permitir_voltar else ""
        print(f"  {NEGRITO}▶ {mensagem}{RESET}")
        print(f"    {SN_COLORIDO}{sufixo_v}")
        resp = input(f"    {BRANCO}{NEGRITO}»{RESET} {AMARELO}{NEGRITO}").strip().lower()
        sys.stdout.write(RESET)
        sys.stdout.flush()

        if not resp:
            exibir_erro_etapa(
                etapa_nome,
                "Nenhuma opção foi digitada (Enter em branco não é permitido).",
                "Digite 's' para Sim ou 'n' para Não" + (" (ou 'v' para Voltar)." if permitir_voltar else "."),
            )
            continue
        if resp in ("s", "sim", "yes"):
            print(f"    {VERDE}{NEGRITO}↳ [Sim]{RESET}")
            return "s"
        if resp in ("n", "nao", "não", "no"):
            print(f"    {VERMELHO}{NEGRITO}↳ [Não]{RESET}")
            return "n"
        if permitir_voltar and resp in ("v", "voltar", "<"):
            print(f"    {AMARELO}{NEGRITO}↳ [Voltar]{RESET}")
            return "v"

        exibir_erro_etapa(
            etapa_nome,
            f"Resposta '{resp}' inválida.",
            "Digite apenas 's' para Sim ou 'n' para Não" + (" (ou 'v' para Voltar)." if permitir_voltar else "."),
        )


def formatar_termo_booleano(termo: str, usar_aspas: bool) -> str:
    limpo = re.sub(r'^[\"\']+|[\"\']+$', "", (termo or "").strip())
    if not limpo:
        return ""
    if usar_aspas:
        return f'"{limpo}"'
    return limpo


def montar_expressao_booleana(
    blocos_and: List[List[str]],
    exclusoes_not: Optional[List[str]] = None,
    operador_principal: str = "AND",
) -> str:
    partes: List[str] = []
    for grupo in blocos_and:
        validos = [g.strip() for g in grupo if g and g.strip()]
        if not validos:
            continue
        if len(validos) == 1:
            partes.append(validos[0])
        else:
            partes.append("(" + " OR ".join(validos) + ")")

    sep = f" {operador_principal} "
    expr = sep.join(partes)
    excl = [e.strip() for e in (exclusoes_not or []) if e and e.strip()]
    if excl:
        if len(excl) == 1:
            expr = f"{expr} NOT {excl[0]}".strip()
        else:
            expr = f"{expr} NOT (" + " OR ".join(excl) + ")"
    return re.sub(r"\s+", " ", expr).strip()


def gerar_combinacoes_booleanas(
    termos_fmt: List[str],
    modo: str = "duplas",
    idx_ancora: Optional[int] = None,
    max_queries: Optional[int] = None,
) -> List[List[str]]:
    n = len(termos_fmt)
    if n <= 1:
        return [list(termos_fmt)] if termos_fmt else []

    if modo == "todos":
        return [list(termos_fmt)]

    if modo == "duplas":
        tamanhos = [2]
    elif modo == "trios":
        tamanhos = [min(3, n)]
    elif modo == "quartetos":
        tamanhos = [min(4, n)]
    elif modo == "ambas":
        tamanhos = [2, 3] if n >= 3 else [2]
    elif modo == "esgotamento":
        tamanhos = list(range(1, n + 1)) if idx_ancora is not None else list(range(2, n + 1))
    else:
        tamanhos = [2]

    combos: List[List[str]] = []
    if idx_ancora is not None and 0 <= idx_ancora < n:
        ancora = termos_fmt[idx_ancora]
        outros = [t for i, t in enumerate(termos_fmt) if i != idx_ancora]
        for k in tamanhos:
            r_out = k - 1
            if r_out == 0:
                combos.append([ancora])
            elif 0 < r_out <= len(outros):
                for sub in combinations(outros, r_out):
                    combos.append([ancora, *sub])
    else:
        for k in tamanhos:
            if k <= n:
                for sub in combinations(termos_fmt, k):
                    combos.append(list(sub))

    unicos: List[List[str]] = []
    vistos = set()
    for c in combos:
        chave = tuple(c)
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(c)

    if max_queries is not None and max_queries > 0:
        return unicos[:max_queries]
    return unicos


@dataclass
class _LinhaManual:
    indices_pos: Optional[List[int]] = None
    operador: str = "AND"
    expressao_custom: Optional[str] = None
    override_aspas: Optional[Dict[int, bool]] = None


@dataclass
class _TemaRascunho:
    nome_eixo: str = "TEMA_01"
    nome_definido: bool = False
    termos_brutos: List[str] = field(default_factory=list)
    aspas_map: Dict[int, bool] = field(default_factory=dict)
    extras_not: List[Tuple[str, bool]] = field(default_factory=list)
    linhas_plano: List[_LinhaManual] = field(default_factory=list)
    variacoes_pt: Dict[int, List[str]] = field(default_factory=dict)
    variacoes_not_pt: Dict[int, List[str]] = field(default_factory=dict)


def _eh_voltar_imediato(texto: str) -> bool:
    return texto.strip().lower() in ("v", "voltar", "<", "<<")


def _parse_salto_passo(texto: str, passo_atual: int) -> Optional[int]:
    t = texto.strip().lower()
    if t == "v0":
        return 0
    if re.fullmatch(r"v[1-6]", t):
        alvo = int(t[1:])
        if alvo < passo_atual:
            return alvo
    return None


def _zerar_rascunho_desde(r: _TemaRascunho, passo_alvo: int, tema_num: int) -> List[str]:
    """Limpa o estado do tema do passo_alvo em diante ao regressar."""
    limpos: List[str] = []
    if passo_alvo <= 1:
        r.nome_eixo = f"TEMA_{tema_num:02d}"
        r.nome_definido = False
        limpos.append("Passo 1 (Eixo)")
    if passo_alvo <= 2:
        r.termos_brutos = []
        r.aspas_map = {}
        r.variacoes_pt = {}
        r.linhas_plano = []
        limpos.append("Passo 2 (Termos)")
    if passo_alvo <= 3:
        if r.termos_brutos:
            r.aspas_map = {i: False for i in range(len(r.termos_brutos))}
        limpos.append("Passo 3 (Aspas)")
    if passo_alvo <= 4:
        r.extras_not = []
        r.variacoes_not_pt = {}
        limpos.append("Passo 4 (Exclusões NOT)")
    if passo_alvo <= 5:
        r.linhas_plano = []
        limpos.append("Passo 5 (Combinações)")
    if passo_alvo <= 6:
        r.variacoes_pt = {i: [t] for i, t in enumerate(r.termos_brutos)}
        r.variacoes_not_pt = {k: [t] for k, (t, _) in enumerate(r.extras_not)}
        limpos.append("Passo 6 (Revisão PT-BR)")
    return limpos


_NOMES_PASSOS = {
    1: "Passo 1 (Eixo)",
    2: "Passo 2 (Termos Positivos)",
    3: "Passo 3 (Aspas)",
    4: "Passo 4 (Exclusões NOT)",
    5: "Passo 5 (Combinações)",
    6: "Passo 6 (Revisão PT-BR)",
}


def _secao_nav_construtor(passo_atual: int, n_pos: int = 2) -> List[str]:
    """Navegação regressiva colorida em linhas curtas (nunca perde cor por quebra)."""
    if passo_atual == 1:
        return [
            f"• Retorno imediato : {AMARELO}{NEGRITO}[v]{RESET} ou {VERMELHO}{NEGRITO}[v0]{RESET} Cancelar tema e voltar para Etapa 4.1"
        ]
    passo_imed = 4 if (passo_atual == 6 and n_pos == 1) else (passo_atual - 1)
    linhas = [
        f"• Retorno imediato : {AMARELO}{NEGRITO}[v]{RESET} Voltar para {AMARELO}{_NOMES_PASSOS[passo_imed]}{RESET}"
    ]
    saltos = [f"{CIANO}{NEGRITO}[v{p}]{RESET} Passo {p}" for p in range(passo_imed - 1, 0, -1)]
    saltos.append(f"{VERMELHO}{NEGRITO}[v0]{RESET} Etapa 4.1 (cancela tema)")
    if len(saltos) <= 3:
        linhas.append("• Outras voltas    : " + "  |  ".join(saltos))
    else:
        linhas.append("• Outras voltas    : " + "  |  ".join(saltos[:3]))
        linhas.append("                     " + "  |  ".join(saltos[3:]))
    return linhas


def _tratar_nav_construtor(
    entrada: str,
    passo_atual: int,
    r: _TemaRascunho,
    tema_num: int,
    n_pos: int,
    etapa_label: str,
) -> Tuple[str, Optional[int]]:
    """
    Processa comandos 'v', 'v0' ou 'v1..v6' no Construtor Guiado.
    Retorna ('cancelar', None) | ('ir', passo) | ('ficar', None) | ('nao_nav', None).
    """
    t = entrada.strip().lower()
    if passo_atual == 1 and (_eh_voltar_imediato(t) or t == "v0"):
        conf = input_sn("Cancelar este tema e voltar para Etapa 4.1?", etapa_nome=etapa_label)
        return ("cancelar", None) if conf == "s" else ("ficar", None)

    if _eh_voltar_imediato(t):
        alvo = 4 if (passo_atual == 6 and n_pos == 1) else (passo_atual - 1)
        _zerar_rascunho_desde(r, alvo, tema_num)
        transicao_etapa(f"Retornando ao {_NOMES_PASSOS[alvo]} (passo anterior limpo)...", cor=AMARELO)
        return "ir", alvo

    salto = _parse_salto_passo(t, passo_atual)
    if salto == 0:
        conf_v0 = input_sn("Cancelar este tema e voltar para Etapa 4.1?", etapa_nome=etapa_label)
        return ("cancelar", None) if conf_v0 == "s" else ("ficar", None)

    if salto is not None:
        limpos = [f"P{p}" for p in range(salto, passo_atual)]
        conf_s = input_sn(
            f"Voltar ao {_NOMES_PASSOS[salto]} vai zerar: {', '.join(limpos)}. Confirmar?",
            etapa_nome=etapa_label,
        )
        if conf_s == "s":
            _zerar_rascunho_desde(r, salto, tema_num)
            transicao_etapa(f"Retornando ao {_NOMES_PASSOS[salto]}...", cor=AMARELO)
            return "ir", salto
        return "ficar", None

    return "nao_nav", None


def _aplicar_ajuste_aspas(expr: str, aspas_atual: List[bool]) -> List[bool]:
    limpo = (expr or "").strip().lower()
    if not limpo:
        return list(aspas_atual)
    if limpo in ("todas", "all", "+"):
        return [True] * len(aspas_atual)
    if limpo in ("nenhuma", "none", "0", "-"):
        return [False] * len(aspas_atual)

    resultado = list(aspas_atual)
    for tok in re.split(r"[,;\s]+", limpo):
        if not tok:
            continue
        if tok.startswith("-"):
            bruto = tok[1:]
            forcar_off, forcar_on = True, False
        elif tok.startswith("+"):
            bruto = tok[1:]
            forcar_off, forcar_on = False, True
        else:
            bruto = tok
            forcar_off, forcar_on = False, False

        if not bruto.isdigit():
            raise ValueError(f"'{tok}' inválido. Digite os números (ex: 1, 3), 'todas' ou 'nenhuma'.")
        idx = int(bruto)
        if idx < 1 or idx > len(resultado):
            raise ValueError(f"Número {idx} fora do intervalo (1 a {len(resultado)}).")

        pos = idx - 1
        if forcar_off:
            resultado[pos] = False
        elif forcar_on:
            resultado[pos] = True
        else:
            resultado[pos] = not resultado[pos]
    return resultado


def _parse_linha_combinacao_livre(entrada: str, n_pos: int) -> _LinhaManual:
    raw = entrada.strip()
    tokens_simples = [t for t in re.split(r"[,;\s]+", raw) if t]
    if tokens_simples and all(t.isdigit() for t in tokens_simples):
        idxs = []
        for t in tokens_simples:
            v = int(t)
            if v < 1 or v > n_pos:
                raise ValueError(f"Número {v} fora da lista (1 a {n_pos}).")
            if (v - 1) not in idxs:
                idxs.append(v - 1)
        return _LinhaManual(indices_pos=idxs, operador="AND")

    if re.fullmatch(r"\d+(?:\s+OR\s+\d+)+", raw, flags=re.IGNORECASE):
        nums = [int(x) for x in re.findall(r"\d+", raw)]
        idxs = []
        for v in nums:
            if v < 1 or v > n_pos:
                raise ValueError(f"Número {v} fora da lista (1 a {n_pos}).")
            if (v - 1) not in idxs:
                idxs.append(v - 1)
        return _LinhaManual(indices_pos=idxs, operador="OR")

    if re.search(r"\b(?:AND|OR)\b", raw, flags=re.IGNORECASE) and re.fullmatch(r"[\d\s()ANDORandor]+", raw):
        nums_found = [int(x) for x in re.findall(r"\d+", raw)]
        for v in nums_found:
            if v < 1 or v > n_pos:
                raise ValueError(f"Número {v} fora da lista (1 a {n_pos}).")
        return _LinhaManual(expressao_custom=f"__TEMPLATE__:{raw}")

    return _LinhaManual(expressao_custom=raw)


def _render_linha_manual(
    linha: _LinhaManual,
    n_pos: int,
    rascunho: _TemaRascunho,
    not_list: List[str],
) -> str:
    def _bloco_pos(idx_real: int) -> List[str]:
        eh_frase = (linha.override_aspas or {}).get(idx_real, rascunho.aspas_map.get(idx_real, False))
        vars_pt = rascunho.variacoes_pt.get(idx_real) or [rascunho.termos_brutos[idx_real]]
        return [formatar_termo_booleano(v, eh_frase) for v in vars_pt]

    if linha.expressao_custom is not None:
        if linha.expressao_custom.startswith("__TEMPLATE__:"):
            tpl = linha.expressao_custom[len("__TEMPLATE__:"):]
            def _subst(m):
                v = int(m.group(0))
                b = _bloco_pos(v - 1)
                return b[0] if len(b) == 1 else "(" + " OR ".join(b) + ")"
            base = re.sub(r"\b\d+\b", _subst, tpl)
        else:
            base = linha.expressao_custom
        if not_list:
            excl_str = not_list[0] if len(not_list) == 1 else "(" + " OR ".join(not_list) + ")"
            return re.sub(r"\s+", " ", f"{base} NOT {excl_str}").strip()
        return re.sub(r"\s+", " ", base).strip()

    blocos = [_bloco_pos(pos_i) for pos_i in (linha.indices_pos or []) if 0 <= pos_i < n_pos]
    if not blocos:
        return ""
    return montar_expressao_booleana(blocos, not_list, operador_principal=linha.operador)


def _gerar_queries_do_rascunho(rascunho: _TemaRascunho) -> List[Tuple[str, str, str]]:
    n_pos = len(rascunho.termos_brutos)
    not_list: List[str] = []
    for k, (txt_extra, asp_extra) in enumerate(rascunho.extras_not):
        for v in (rascunho.variacoes_not_pt.get(k) or [txt_extra]):
            not_list.append(formatar_termo_booleano(v, asp_extra))

    linhas = rascunho.linhas_plano or [_LinhaManual(indices_pos=list(range(n_pos)), operador="AND")]
    saidas: List[Tuple[str, str, str]] = []
    vistas = set()
    contador = 1
    for ln in linhas:
        expr = _render_linha_manual(ln, n_pos, rascunho, not_list)
        if expr and expr not in vistas:
            vistas.add(expr)
            eixo_nome = rascunho.nome_eixo if len(linhas) == 1 else f"{rascunho.nome_eixo}_{contador:02d}"
            # "multi": sem etapa de tradução, cada consulta segue para todas as bases selecionadas
            # (um rótulo "pt" excluiria as bases de escopo inglês, como PubMed, DOAJ e ERIC).
            saidas.append((eixo_nome, expr, "multi"))
            contador += 1
    return saidas


_TOTAL_PASSOS = 6

# Retornos especiais dos passos; nos demais casos o passo devolve o número do próximo passo
# (o próprio número para repetir o passo).
_CANCELAR_TEMA = -1
_CONCLUIR = -2
_NOVO_TEMA = -3


@dataclass
class _ContextoPasso:
    """Dados compartilhados pelos passos do Construtor Guiado durante a construção de um tema."""

    r: _TemaRascunho
    tema_num: int
    n_pos: int  # quantidade de termos positivos no início do passo
    queries_finais: List[Tuple[QueryItem, str]]


def _exibir_abertura_construtor() -> None:
    transicao_etapa("NOVO MÓDULO: CONSTRUTOR BOOLEANO GUIADO DE BUSCA ACADÊMICA", cor=MAGENTA, destaque_modulo=True)
    desenhar_quadro(
        f"{MAGENTA}CONSTRUTOR BOOLEANO GUIADO DE BUSCA ACADÊMICA{RESET}",
        [
            "Monte suas expressões booleanas em 6 passos com controle de precisão e revisão PT-BR.",
            "Cada passo exige escolha explícita + confirmação [Sim/Não] na linha abaixo.",
        ],
        cor_borda=MAGENTA,
    )


def _passo_1_eixo(ctx: _ContextoPasso) -> int:
    """PASSO 1 — Identificação do Eixo / Tema."""
    r, tema_num = ctx.r, ctx.tema_num
    sugestao_eixo = f"TEMA_{tema_num:02d}"
    desenhar_quadro_multi(
        [
            [f"{CIANO}{NEGRITO}[Passo 1/{_TOTAL_PASSOS} — Identificação do Eixo / Tema]{RESET}"],
            [
                f"Dê um nome curto para identificar o eixo da pesquisa (ex: {AMARELO}{sugestao_eixo}{RESET} ou {AMARELO}DEFESA{RESET}),",
                "para que este conjunto de descritores fique salvo e organizado na sua pesquisa.",
            ],
        ],
        cor_borda=CIANO,
    )
    resp = input_campo_setas(
        f"Nome do tema/eixo (ex: {sugestao_eixo}):",
        subtitulo="Digite um nome curto para salvar este eixo.",
        secao_nav=_secao_nav_construtor(1),
    ).strip()
    acao_n, _ = _tratar_nav_construtor(resp, 1, r, tema_num, ctx.n_pos, "PASSO 1 (EIXO)")
    if acao_n == "cancelar":
        return _CANCELAR_TEMA
    if acao_n == "ficar":
        return 1
    if not resp:
        exibir_erro_etapa(
            "PASSO 1 (EIXO)",
            "Nenhum nome de tema foi digitado (Enter em branco não é permitido).",
            f"Digite um nome curto (ex: {sugestao_eixo}) ou 'v0' para voltar.",
        )
        return 1
    candidato = re.sub(r"[^\w\-]+", "_", resp).strip("_")
    if not candidato:
        exibir_erro_etapa("PASSO 1 (EIXO)", "Nome inválido.", "Use letras ou números (ex: TEMA_01).")
        return 1
    conf_p1 = input_sn(f"Confirmar eixo '{AMARELO}{candidato}{RESET}'?", etapa_nome="PASSO 1 (EIXO)")
    if conf_p1 != "s":
        transicao_etapa("Repetindo Passo 1 (Eixo) para nova escolha...", cor=AMARELO)
        return 1
    r.nome_eixo = candidato
    r.nome_definido = True
    transicao_etapa(f"Eixo definido como '{r.nome_eixo}'! Carregando Passo 2 (Descritores)...")
    return 2


def _separar_descritores(resp: str) -> Tuple[List[str], Dict[int, bool]]:
    """Divide a entrada por ';' ou ',', remove duplicados (sem diferenciar maiúsculas) e detecta aspas."""
    brutos = [re.sub(r"\s+", " ", t).strip() for t in re.split(r"[;,]+", resp) if t.strip()]
    unicos: List[str] = []
    aspas_init: Dict[int, bool] = {}
    vistos = set()
    for b in brutos:
        tem_a = len(b) >= 2 and b.startswith('"') and b.endswith('"')
        limpo = b[1:-1].strip() if tem_a else b
        if limpo and limpo.lower() not in vistos:
            vistos.add(limpo.lower())
            aspas_init[len(unicos)] = tem_a
            unicos.append(limpo)
    return unicos, aspas_init


def _passo_2_descritores(ctx: _ContextoPasso) -> int:
    """PASSO 2 — Descritores / Palavras-Chave Positivas."""
    r = ctx.r
    desenhar_quadro_multi(
        [
            [f"{AZUL}{NEGRITO}[Passo 2/{_TOTAL_PASSOS} — Descritores / Palavras-Chave Positivas]{RESET}"],
            [
                "Digite as palavras ou expressões que representam o assunto pesquisado.",
                f"Separe por ';' ou ',' (ex: {AMARELO}inteligência artificial; robótica; educação{RESET}).",
                "Dica: se já quiser frase exata, use aspas ou ajuste no Passo 3.",
            ],
        ],
        cor_borda=AZUL,
    )
    resp = input_campo_setas(
        "Digite seus termos positivos:",
        subtitulo="Separe múltiplos termos com ';' ou ','.",
        secao_nav=_secao_nav_construtor(2),
    ).strip()
    acao_n, dest = _tratar_nav_construtor(resp, 2, r, ctx.tema_num, ctx.n_pos, "PASSO 2 (DESCRITORES)")
    if acao_n == "cancelar":
        return _CANCELAR_TEMA
    if acao_n == "ir" and dest is not None:
        return dest
    if acao_n == "ficar":
        return 2
    if not resp:
        exibir_erro_etapa(
            "PASSO 2 (DESCRITORES)",
            "Nenhum termo digitado (Enter em branco não é permitido).",
            "Digite ao menos 1 termo positivo separado por ';' ou ','.",
        )
        return 2

    unicos, aspas_init = _separar_descritores(resp)
    if not unicos:
        exibir_erro_etapa("PASSO 2 (DESCRITORES)", "Nenhum termo válido encontrado.", "Digite termos válidos.")
        return 2

    print(f"\n  {CIANO}Descritores reconhecidos ({len(unicos)}):{RESET}")
    for idx_u, t_u in enumerate(unicos, start=1):
        print(f"    {idx_u:>2}. {t_u}")
    conf_p2 = input_sn(f"Confirmar estes {len(unicos)} descritor(es) positivos?", etapa_nome="PASSO 2")
    if conf_p2 != "s":
        transicao_etapa("Repetindo Passo 2 (Descritores Positivos)...", cor=AMARELO)
        return 2

    r.termos_brutos = unicos
    r.aspas_map = aspas_init
    r.linhas_plano = []
    r.variacoes_pt = {i: [t] for i, t in enumerate(unicos)}
    transicao_etapa(f"{len(r.termos_brutos)} termo(s) salvo(s)! Carregando Passo 3 (Aspas)...")
    return 3


def _passo_3_aspas(ctx: _ContextoPasso) -> int:
    """PASSO 3 — Controle de Aspas (precisão vs. amplitude)."""
    r = ctx.r
    desenhar_quadro_multi(
        [
            [f"{MAGENTA}{NEGRITO}[Passo 3/{_TOTAL_PASSOS} — Controle de Aspas (Precisão vs. Amplitude)]{RESET}"],
            [
                'COM ASPAS ("..."): exige expressão exata e junta (reduz falsos positivos).',
                "SEM ASPAS          : aceita palavras soltas no texto (amplia resultados).",
                f"Digite números ({AMARELO}1, 3{RESET}), '{AMARELO}todas{RESET}', '{AMARELO}nenhuma{RESET}' ou pressione {VERDE}{NEGRITO}[Enter]{RESET} para confirmar.",
            ],
        ],
        cor_borda=MAGENTA,
    )
    while True:
        print()
        for i, t in enumerate(r.termos_brutos, start=1):
            com_a = r.aspas_map.get(i - 1, False)
            marca = f'{VERDE}[COM ASPAS "..."]{RESET}' if com_a else f"{CINZA}[SEM ASPAS    ]{RESET}"
            print(f"    {CIANO}{i:>2}.{RESET} {marca} {t}")

        resp_asp = input_campo_setas(
            "Alternar aspas ou pressione [Enter] para prosseguir:",
            subtitulo="Ex: '1, 3', 'todas', 'nenhuma', ou apenas [Enter] / 'ok' para confirmar.",
            secao_nav=_secao_nav_construtor(3),
        ).strip()
        acao_n, dest = _tratar_nav_construtor(resp_asp, 3, r, ctx.tema_num, ctx.n_pos, "PASSO 3 (ASPAS)")
        if acao_n == "cancelar":
            return _CANCELAR_TEMA
        if acao_n == "ir" and dest is not None:
            return dest
        if acao_n == "ficar":
            continue
        if not resp_asp or resp_asp.lower() in ("ok", "pronto", "avancar", "avançar", "confirmar"):
            conf_asp = input_sn("Confirmar configuração de aspas exibida acima?", etapa_nome="PASSO 3")
            if conf_asp == "s":
                transicao_etapa("Aspas confirmadas! Carregando Passo 4 (Exclusões NOT)...")
                return 4
            print(f"    {AMARELO}↳ Mantido no Passo 3 para ajustar as aspas.{RESET}")
            continue

        try:
            atual_l = [r.aspas_map.get(k, False) for k in range(len(r.termos_brutos))]
            nova_l = _aplicar_ajuste_aspas(resp_asp, atual_l)
            for k, val in enumerate(nova_l):
                r.aspas_map[k] = val
            print(f"    {VERDE}{NEGRITO}↳ Aspas atualizadas! Digite outro número ou 'ok' para continuar.{RESET}")
        except ValueError as exc:
            exibir_erro_etapa("PASSO 3 (ASPAS)", str(exc), "Use números válidos, 'todas', 'nenhuma' ou 'ok'.")


def _interpretar_exclusoes(resp_not: str, termos_brutos: List[str]) -> List[Tuple[str, bool]]:
    """Converte a entrada do Passo 4 em pares (termo, com_aspas); números reaproveitam termos positivos."""
    partes_not = [re.sub(r"\s+", " ", x).strip() for x in re.split(r"[;,]+", resp_not) if x.strip()]
    novos_not: List[Tuple[str, bool]] = []
    for p in partes_not:
        if p.isdigit():
            idx_p = int(p)
            if 1 <= idx_p <= len(termos_brutos):
                novos_not.append((termos_brutos[idx_p - 1], False))
        else:
            eh_a = len(p) >= 2 and p.startswith('"') and p.endswith('"')
            limpo_n = p[1:-1].strip() if eh_a else p
            if limpo_n:
                novos_not.append((limpo_n, eh_a))
    return novos_not


def _passo_4_exclusoes(ctx: _ContextoPasso) -> int:
    """PASSO 4 — Exclusão de Ruídos (operador NOT)."""
    r = ctx.r
    desenhar_quadro_multi(
        [
            [f"{AMARELO}{NEGRITO}[Passo 4/{_TOTAL_PASSOS} — Exclusão de Ruídos (Operador NOT)]{RESET}"],
            [
                "Insira termos que NÃO devem aparecer nos artigos encontrados (filtro de limpeza).",
                f"Exemplo: {AMARELO}jogos; crianças; hospital{RESET} (separe múltiplos com ';' ou ',').",
                f"Se não quiser excluir nada, pressione {VERDE}{NEGRITO}[Enter]{RESET} (ou digite '{AMARELO}nenhum{RESET}').",
            ],
        ],
        cor_borda=AMARELO,
    )
    print(f"  {CINZA}Termos positivos mantidos: {', '.join(r.termos_brutos)}{RESET}")

    resp_not = input_campo_setas(
        "Termos para excluir (NOT) ou [Enter] para seguir sem exclusões:",
        subtitulo="Separe múltiplos com ';' ou pressione [Enter] / 'nenhum' para avançar.",
        secao_nav=_secao_nav_construtor(4),
    ).strip()
    acao_n, dest = _tratar_nav_construtor(resp_not, 4, r, ctx.tema_num, ctx.n_pos, "PASSO 4 (EXCLUSÕES NOT)")
    if acao_n == "cancelar":
        return _CANCELAR_TEMA
    if acao_n == "ir" and dest is not None:
        return dest
    if acao_n == "ficar":
        return 4

    if not resp_not or resp_not.lower() in ("nenhum", "nenhuma", "0", "nao", "não"):
        if input_sn("Confirmar prosseguir SEM exclusões (NOT)?", etapa_nome="PASSO 4") == "s":
            r.extras_not = []
            r.variacoes_not_pt = {}
            transicao_etapa("Sem exclusões NOT confirmado! Carregando Passo 5 (Combinações)...")
            return 5
        return 4

    novos_not = _interpretar_exclusoes(resp_not, r.termos_brutos)
    if not novos_not:
        exibir_erro_etapa("PASSO 4 (EXCLUSÕES NOT)", "Nenhum termo válido reconhecido.", "Digite termos válidos ou 'nenhum'.")
        return 4

    print(f"\n  {VERMELHO}Exclusões NOT informadas ({len(novos_not)}):{RESET}")
    for k_n, (txt_n, asp_n) in enumerate(novos_not, start=1):
        print(f"    {k_n:>2}. NOT {formatar_termo_booleano(txt_n, asp_n)}")
    if input_sn("Confirmar estas exclusões (NOT)?", etapa_nome="PASSO 4") == "s":
        r.extras_not = novos_not
        r.variacoes_not_pt = {k: [t] for k, (t, _) in enumerate(r.extras_not)}
        transicao_etapa(f"{len(r.extras_not)} exclusão(ões) NOT salva(s)! Carregando Passo 5...")
        return 5
    return 4


def _passo_5_termo_unico(ctx: _ContextoPasso) -> int:
    """PASSO 5 com um único termo positivo: só confirma (ou volta ao Passo 4 / Passo 2)."""
    r, tema_num = ctx.r, ctx.tema_num
    desenhar_quadro_multi(
        [
            [f"{VERDE}{NEGRITO}[Passo 5/{_TOTAL_PASSOS} — Estratégia Combinatória (Termo Único)]{RESET}"],
            [f"Você informou apenas 1 termo positivo: {AMARELO}{formatar_termo_booleano(r.termos_brutos[0], r.aspas_map.get(0, False))}{RESET}."],
        ],
        cor_borda=VERDE,
    )
    print()
    desenhar_nav_opcional(_secao_nav_construtor(5))
    dec_1 = input_sn(
        "Confirmar busca com este termo único e avançar para Revisão Ortográfica?",
        etapa_nome="PASSO 5",
        permitir_voltar=True,
    )
    if dec_1 == "v":
        _zerar_rascunho_desde(r, 4, tema_num)
        transicao_etapa("Retornando ao Passo 4 (Exclusões NOT)...", cor=AMARELO)
        return 4
    if dec_1 == "n":
        _zerar_rascunho_desde(r, 2, tema_num)
        transicao_etapa("Retornando ao Passo 2 para alterar ou adicionar termos...", cor=AMARELO)
        return 2
    r.linhas_plano = [_LinhaManual(indices_pos=[0], operador="AND")]
    transicao_etapa("Termo único confirmado! Carregando Passo 6 (Revisão Ortográfica)...")
    return 6


def _passo_5_construtor_livre(ctx: _ContextoPasso) -> int:
    """PASSO 5, modo [1]: o pesquisador escreve cada linha booleana (ex.: '1, 2', '1 OR 2')."""
    r, n_pos = ctx.r, ctx.n_pos
    linhas_montadas: List[_LinhaManual] = list(r.linhas_plano)
    desenhar_quadro(
        f"{VERDE}PASSO 5 — CONSTRUTOR LIVRE{RESET}",
        [
            f"Comandos: {CIANO}1{RESET} (só termo 1) | {CIANO}1, 2{RESET} (AND) | {CIANO}1 OR 2{RESET} | {AMARELO}-N{RESET} (remove linha N)",
            f"Ao finalizar, digite '{VERDE}{NEGRITO}ok{RESET}' (ou pressione [Enter] após criar linhas) para confirmar.",
        ],
        cor_borda=VERDE,
    )
    while True:
        if linhas_montadas:
            print(f"\n  {NEGRITO}Prévia atual ({len(linhas_montadas)} linha(s)):{RESET}")
            for idx_l, lm in enumerate(linhas_montadas, start=1):
                print(f"    {VERDE}[{idx_l}]{RESET} {_render_linha_manual(lm, n_pos, r, [])}")
        entrada = input_campo_setas(
            "Nova linha booleana (ou 'ok' / [Enter] para concluir):",
            subtitulo="Ex: '1, 2', '1 OR 2', '-1' para remover ou 'ok' para avançar.",
            secao_nav=_secao_nav_construtor(5),
        ).strip()
        if _eh_voltar_imediato(entrada):
            return 5
        if not entrada or entrada.lower() in ("ok", "pronto", "fim"):
            if not linhas_montadas:
                exibir_erro_etapa("PASSO 5 (CONSTRUTOR LIVRE)", "Nenhuma linha adicionada ainda.", "Crie ao menos 1 linha (ex: 1, 2) antes de concluir.")
                continue
            if input_sn(f"Confirmar estas {len(linhas_montadas)} linha(s) combinadas?", etapa_nome="PASSO 5") == "s":
                break
            continue
        if entrada.startswith("-") and entrada[1:].isdigit():
            rm_i = int(entrada[1:])
            if 1 <= rm_i <= len(linhas_montadas):
                linhas_montadas.pop(rm_i - 1)
                print(f"    {AMARELO}↳ Linha {rm_i} removida.{RESET}")
            else:
                exibir_erro_etapa("PASSO 5 (CONSTRUTOR LIVRE)", f"Linha {rm_i} não existe.", "Informe um número da prévia.")
            continue
        try:
            linhas_montadas.append(_parse_linha_combinacao_livre(entrada, n_pos))
        except ValueError as exc:
            exibir_erro_etapa("PASSO 5 (CONSTRUTOR LIVRE)", str(exc), f"Use números de 1 a {n_pos}.")
    r.linhas_plano = linhas_montadas
    transicao_etapa(f"{len(r.linhas_plano)} linha(s) salva(s)! Carregando Passo 6...")
    return 6


def _escolher_opcao_passo5(
    rotulo: str,
    validas: Tuple[str, ...],
    erro_etapa: str,
    erro_instrucao: str,
    confirmacao: Callable[[str], Tuple[str, str]],
    subtitulo: str = "",
) -> Optional[str]:
    """Pergunta uma opção do Passo 5 até ser válida e confirmada. Devolve None se o pesquisador pedir 'v'."""
    while True:
        escolha = input_campo_setas(rotulo, subtitulo=subtitulo, secao_nav=_secao_nav_construtor(5)).strip()
        if _eh_voltar_imediato(escolha):
            return None
        if escolha not in validas:
            exibir_erro_etapa(erro_etapa, f"Opção '{escolha}' inválida.", erro_instrucao)
            continue
        mensagem, etapa_nome = confirmacao(escolha)
        if input_sn(mensagem, etapa_nome=etapa_nome) == "s":
            return escolha


def _escolher_tema_central(r: _TemaRascunho, n_pos: int) -> Tuple[bool, Optional[int]]:
    """Pergunta o descritor fixo em todas as combinações. Devolve (voltar, índice ou None para nenhum)."""
    while True:
        anc_raw = input_campo_setas(
            f"Número do TEMA CENTRAL (1 a {n_pos}) ou [Enter] para nenhum:",
            subtitulo="Pressione [Enter] para combinar todos entre si ou digite o número do tema fixo.",
            secao_nav=_secao_nav_construtor(5),
        ).strip()
        if _eh_voltar_imediato(anc_raw):
            return True, None
        if not anc_raw or anc_raw.lower() in ("nenhum", "nenhuma", "todos", "0"):
            if input_sn("Nenhum tema central fixo — confirmar combinar todos entre si?", etapa_nome="PASSO 5 (TEMA CENTRAL)") == "s":
                return False, None
            continue
        if not anc_raw.isdigit() or not (1 <= int(anc_raw) <= n_pos):
            exibir_erro_etapa("PASSO 5 (TEMA CENTRAL)", f"Valor '{anc_raw}' inválido.", f"Digite de 1 a {n_pos} ou pressione [Enter] para nenhum.")
            continue
        cand_anc = int(anc_raw) - 1
        if input_sn(f"Confirmar '{AMARELO}{r.termos_brutos[cand_anc]}{RESET}' como tema central obrigatório?", etapa_nome="PASSO 5 (TEMA CENTRAL)") == "s":
            return False, cand_anc


def _exibir_alcance_combinatorio(n_pos: int, idx_anc: Optional[int]) -> None:
    qtd_2 = n_pos - 1 if idx_anc is not None else comb(n_pos, 2)
    qtd_3 = (comb(n_pos - 1, 2) if n_pos >= 3 else 0) if idx_anc is not None else (comb(n_pos, 3) if n_pos >= 3 else 0)
    qtd_esg = (2 ** (n_pos - 1)) if idx_anc is not None else ((2 ** n_pos) - n_pos - 1)

    lbl_duplas = f"{'Duplas (2 termos)':<38}"
    lbl_trios = f"{'Trios (3 termos)':<38}"
    lbl_esgot = f"{'Esgotamento Completo (2 até todos)':<38}"
    lbl_todos = f"{f'Todos os {n_pos} termos juntos':<38}"
    linhas_alc = [
        f"  {VERDE}{NEGRITO}[1]{RESET} {lbl_duplas} — {qtd_2} busca(s) base",
    ]
    if n_pos >= 3:
        linhas_alc.append(f"  {CIANO}{NEGRITO}[2]{RESET} {lbl_trios} — {qtd_3} busca(s) base")
    linhas_alc.extend([
        f"  {MAGENTA}{NEGRITO}[3]{RESET} {lbl_esgot} — {qtd_esg} busca(s) base",
        f"  {AMARELO}{NEGRITO}[4]{RESET} {lbl_todos} — 1 busca única",
    ])
    desenhar_quadro(f"{VERDE}PASSO 5 — ALCANCE COMBINATÓRIO{RESET}", linhas_alc, cor_borda=VERDE)


def _linhas_todos_juntos(n_pos: int) -> Optional[List[_LinhaManual]]:
    """Alcance [4]: uma única linha com todos os termos, unidos por AND ou OR. None = voltar."""
    print(f"\n  {VERDE}[1]{RESET} AND (exige todos)  |  {CIANO}[2]{RESET} OR (aceita qualquer um)")
    op_raw = _escolher_opcao_passo5(
        "Juntar todos com [1] AND ou [2] OR?",
        ("1", "2"),
        "PASSO 5 (OPERADOR)",
        "Digite '1' ou '2'.",
        lambda op: (f"Confirmar operador {'AND' if op == '1' else 'OR'}?", "PASSO 5"),
    )
    if op_raw is None:
        return None
    return [_LinhaManual(indices_pos=list(range(n_pos)), operador="AND" if op_raw == "1" else "OR")]


def _linhas_combinadas(r: _TemaRascunho, n_pos: int, tam_raw: str, idx_anc: Optional[int]) -> Optional[Tuple[List[_LinhaManual], str]]:
    """Alcances [1]-[3]: combina os termos, escolhe operador(es) e variação de aspas. None = voltar."""
    mapa_m = {"1": "duplas", "2": "trios", "3": "esgotamento"}
    combos = gerar_combinacoes_booleanas(
        [str(i) for i in range(n_pos)],
        modo=mapa_m[tam_raw],
        idx_ancora=idx_anc,
        max_queries=None,
    )
    desenhar_quadro(
        f"{CIANO}PASSO 5 — OPERADOR BOOLEANO{RESET}",
        [
            f"  {VERDE}{NEGRITO}[1]{RESET} AND   (mais precisão / exige todos juntos)",
            f"  {CIANO}{NEGRITO}[2]{RESET} OR    (mais amplitude / aceita qualquer um)",
            f"  {MAGENTA}{NEGRITO}[3]{RESET} Ambos (AND e OR)",
        ],
        cor_borda=CIANO,
    )
    op_esc = _escolher_opcao_passo5(
        "Operador [1, 2 ou 3]:",
        ("1", "2", "3"),
        "PASSO 5 (OPERADOR)",
        "Digite 1, 2 ou 3.",
        lambda op: (f"Confirmar operador opção [{op}]?", "PASSO 5 (OPERADOR)"),
    )
    if op_esc is None:
        return None

    desenhar_quadro(
        f"{MAGENTA}PASSO 5 — VARIAÇÃO DE ASPAS{RESET}",
        [
            f"  {VERDE}{NEGRITO}[1]{RESET} Manter aspas configuradas no Passo 3",
            f"  {CIANO}{NEGRITO}[2]{RESET} Gerar variantes COM e SEM aspas",
        ],
        cor_borda=MAGENTA,
    )
    resp_asp_comb = _escolher_opcao_passo5(
        "Variação de aspas [1 ou 2]:",
        ("1", "2"),
        "PASSO 5 (ASPAS)",
        "Digite 1 ou 2.",
        lambda op: (f"Confirmar variação de aspas opção [{op}]?", "PASSO 5 (ASPAS)"),
    )
    if resp_asp_comb is None:
        return None

    ops = ["AND"] if op_esc == "1" else (["OR"] if op_esc == "2" else ["AND", "OR"])
    linhas_auto: List[_LinhaManual] = []
    for op_curr in ops:
        for g in combos:
            idxs = [int(x) for x in g]
            linhas_auto.append(_LinhaManual(indices_pos=idxs, operador=op_curr))
            if resp_asp_comb == "2":
                override = {idx: not r.aspas_map.get(idx, False) for idx in idxs}
                linhas_auto.append(_LinhaManual(indices_pos=idxs, operador=op_curr, override_aspas=override))
    f_asp = 2 if resp_asp_comb == "2" else 1
    return linhas_auto, f"{len(linhas_auto)} combinações ({len(combos)} base × {len(ops)} op. × {f_asp} aspa)"


def _passo_5_automatico(ctx: _ContextoPasso) -> int:
    """PASSO 5, modo [2]: combinações automáticas (duplas, trios, esgotamento ou todos juntos)."""
    r, n_pos = ctx.r, ctx.n_pos
    desenhar_quadro(
        f"{CIANO}PASSO 5 — COMBINAÇÕES AUTOMÁTICAS (TEMA CENTRAL){RESET}",
        [
            "Escolha se algum descritor é o TEMA CENTRAL obrigatório em todas as combinações,",
            f"ou pressione {VERDE}{NEGRITO}[Enter]{RESET} para combinar todos livremente (nenhum fixo).",
        ],
        cor_borda=CIANO,
    )
    for pos_n, t_pos in enumerate(r.termos_brutos, start=1):
        print(f"    {CIANO}{NEGRITO}{pos_n:>2}.{RESET} {t_pos}")

    voltar, idx_anc = _escolher_tema_central(r, n_pos)
    if voltar:
        return 5

    _exibir_alcance_combinatorio(n_pos, idx_anc)
    tam_raw = _escolher_opcao_passo5(
        "Escolha o alcance combinatório [1..4]:",
        ("1", "2", "3", "4") if n_pos >= 3 else ("1", "3", "4"),
        "PASSO 5 (ALCANCE)",
        "Escolha um número listado acima.",
        lambda op: (f"Confirmar alcance opção [{op}]?", "PASSO 5 (ALCANCE)"),
        subtitulo="Digite o número da opção desejada.",
    )
    if tam_raw is None:
        return 5

    if tam_raw == "4":
        linhas_todos = _linhas_todos_juntos(n_pos)
        if linhas_todos is None:
            return 5
        linhas_auto, msg_tot = linhas_todos, f"{len(linhas_todos)} combinação(ões)"
    else:
        combinadas = _linhas_combinadas(r, n_pos, tam_raw, idx_anc)
        if combinadas is None:
            return 5
        linhas_auto, msg_tot = combinadas

    if input_sn(f"Confirmar {msg_tot} geradas?", etapa_nome="PASSO 5") == "s":
        r.linhas_plano = linhas_auto
        transicao_etapa(f"{len(r.linhas_plano)} combinação(ões) salva(s)! Carregando Passo 6...")
        return 6
    return 5


def _passo_5_combinacoes(ctx: _ContextoPasso) -> int:
    """PASSO 5 — Estratégia Combinatória (AND, OR e esgotamento)."""
    if ctx.n_pos == 1:
        return _passo_5_termo_unico(ctx)

    r, n_pos = ctx.r, ctx.n_pos
    linhas_desc_p5 = [f"{NEGRITO}Seus descritores disponíveis ({n_pos}):{RESET}"]
    for pos_n, t_pos in enumerate(r.termos_brutos, start=1):
        lbl = formatar_termo_booleano(t_pos, r.aspas_map.get(pos_n - 1, False))
        linhas_desc_p5.append(f"  {CIANO}{NEGRITO}{pos_n:>2}.{RESET} {lbl}")

    desenhar_quadro_multi(
        [
            [f"{VERDE}{NEGRITO}[Passo 5/{_TOTAL_PASSOS} — Estratégia Combinatória (AND, OR e Esgotamento)]{RESET}"],
            linhas_desc_p5,
            [
                f"{NEGRITO}Modos de combinação:{RESET}",
                f"  {VERDE}{NEGRITO}[1]{RESET} Construtor Livre     (ex: '1', '1, 2', '1 OR 2', '(1 OR 2) AND 3')",
                f"  {CIANO}{NEGRITO}[2]{RESET} Combinações Automáticas (duplas, trios ou esgotamento com AND/OR)",
            ],
        ],
        cor_borda=VERDE,
    )

    esc_comb = input_campo_setas(
        "Escolha o modo combinatório [1 ou 2]:",
        subtitulo="Digite '1' (Construtor Livre) ou '2' (Combinações Automáticas).",
        secao_nav=_secao_nav_construtor(5),
    ).strip()
    acao_n, dest = _tratar_nav_construtor(esc_comb, 5, r, ctx.tema_num, n_pos, "PASSO 5 (COMBINAÇÕES)")
    if acao_n == "cancelar":
        return _CANCELAR_TEMA
    if acao_n == "ir" and dest is not None:
        return dest
    if acao_n == "ficar":
        return 5
    if not esc_comb:
        exibir_erro_etapa(
            "PASSO 5 (COMBINAÇÕES)",
            "Nenhuma opção digitada (Enter em branco não é permitido).",
            "Digite '1' ou '2' (ou comando de volta).",
        )
        return 5

    if esc_comb == "1":
        return _passo_5_construtor_livre(ctx)
    if esc_comb == "2":
        return _passo_5_automatico(ctx)
    exibir_erro_etapa("PASSO 5 (COMBINAÇÕES)", f"Opção '{esc_comb}' inválida.", "Digite '1' ou '2'.")
    return 5


def _passo_6_sem_sugestoes(ctx: _ContextoPasso) -> int:
    r, n_pos = ctx.r, ctx.n_pos
    print(f"\n  {VERDE}[OK] Nenhuma correção ortográfica necessária.{RESET}")
    print()
    desenhar_nav_opcional(_secao_nav_construtor(6, n_pos=n_pos))
    dec_p6 = input_sn(
        "Confirmar termos revisados e visualizar Resumo do Tema?",
        etapa_nome="PASSO 6",
        permitir_voltar=True,
    )
    if dec_p6 == "v":
        alvo_v = 4 if n_pos == 1 else 5
        _zerar_rascunho_desde(r, alvo_v, ctx.tema_num)
        transicao_etapa(f"Retornando ao {_NOMES_PASSOS[alvo_v]}...", cor=AMARELO)
        return alvo_v
    if dec_p6 == "n":
        _zerar_rascunho_desde(r, 2, ctx.tema_num)
        transicao_etapa("Retornando ao Passo 2 para reeditar os termos...", cor=AMARELO)
        return 2
    transicao_etapa("Revisão confirmada! Exibindo Resumo do Tema...")
    return 7


def _revisar_sugestoes(ctx: _ContextoPasso, todos_pt: List[str], sugestoes: Dict[int, str]) -> Optional[int]:
    """Pergunta o que fazer com cada sugestão ortográfica. Devolve None ao terminar ou o destino da navegação."""
    r, n_pos = ctx.r, ctx.n_pos
    for idx_s, sug in sorted(sugestoes.items()):
        orig = todos_pt[idx_s]
        while True:
            print(f"\n  {AMARELO}[SUGESTÃO]{RESET} '{orig}'  ->  '{VERDE}{sug}{RESET}'")
            print(f"    [1] Corrigir para '{sug}'")
            print(f"    [2] Manter AMBAS ('{sug}' OR '{orig}') na busca")
            print(f"    [3] Manter exatamente '{orig}'")
            print("    [4] Editar manualmente este termo")
            esc_ort = input_campo_setas(
                "Escolha a ação ortográfica [1..4]:",
                subtitulo="Digite 1, 2, 3 ou 4.",
                secao_nav=_secao_nav_construtor(6, n_pos=n_pos),
            ).strip()
            acao_n, dest = _tratar_nav_construtor(esc_ort, 6, r, ctx.tema_num, n_pos, "PASSO 6 (ORTOGRAFIA)")
            if acao_n == "cancelar":
                return _CANCELAR_TEMA
            if acao_n == "ir" and dest is not None:
                return dest
            if acao_n == "ficar":
                continue
            if esc_ort not in ("1", "2", "3", "4"):
                exibir_erro_etapa("PASSO 6 (ORTOGRAFIA)", f"Opção '{esc_ort}' inválida.", "Digite 1, 2, 3 ou 4.")
                continue

            novo_val, ambas = orig, False
            if esc_ort == "1":
                novo_val = sug
            elif esc_ort == "2":
                novo_val, ambas = sug, True
            elif esc_ort == "4":
                editado = input_campo_setas(f"Forma correta para '{orig}':").strip()
                if not editado:
                    exibir_erro_etapa("PASSO 6 (EDIÇÃO)", "Texto vazio (Enter em branco não é permitido).", "Digite a forma desejada.")
                    continue
                novo_val = editado

            variacoes = [novo_val, orig] if (ambas and novo_val != orig) else [novo_val]
            if idx_s < len(r.termos_brutos):
                r.termos_brutos[idx_s] = novo_val
                r.variacoes_pt[idx_s] = variacoes
            else:
                k_e = idx_s - len(r.termos_brutos)
                r.extras_not[k_e] = (novo_val, r.extras_not[k_e][1])
                r.variacoes_not_pt[k_e] = variacoes
            break
    return None


def _passo_6_revisao(ctx: _ContextoPasso) -> int:
    """PASSO 6 — Revisão Gramatical e Acentuação (PT-BR)."""
    r = ctx.r
    desenhar_quadro_multi(
        [
            [f"{CIANO}{NEGRITO}[Passo 6/{_TOTAL_PASSOS} — Revisão Gramatical e Acentuação (PT-BR)]{RESET}"],
            [
                "Verifica erros de digitação/acentuação preservando siglas (ETEC, BNDES, UFSM).",
                "Dica: 'Manter AMBAS (correta OR original)' amplia o retorno em bases sem acento.",
            ],
        ],
        cor_borda=CIANO,
    )
    todos_pt = list(r.termos_brutos) + [txt for txt, _ in r.extras_not]
    sugestoes = verificar_ortografia_termos(todos_pt)

    r.variacoes_pt = {i: r.variacoes_pt.get(i, [t]) for i, t in enumerate(r.termos_brutos)}
    r.variacoes_not_pt = {k: r.variacoes_not_pt.get(k, [t]) for k, (t, _) in enumerate(r.extras_not)}

    if not sugestoes:
        return _passo_6_sem_sugestoes(ctx)

    destino = _revisar_sugestoes(ctx, todos_pt, sugestoes)
    if destino is not None:
        return destino

    if input_sn("Confirmar revisão ortográfica e ver Resumo do Tema?", etapa_nome="PASSO 6") == "s":
        transicao_etapa("Revisão confirmada! Exibindo Resumo do Tema...")
        return 7
    _zerar_rascunho_desde(r, 6, ctx.tema_num)
    transicao_etapa("Repetindo Passo 6 (Revisão Ortográfica)...", cor=AMARELO)
    return 6


def _passo_7_resumo(ctx: _ContextoPasso) -> int:
    """PASSO 7 — Resumo do Tema: concluir, adicionar outro tema ou voltar."""
    r, tema_num, n_pos = ctx.r, ctx.tema_num, ctx.n_pos
    geradas = _gerar_queries_do_rascunho(r)
    total_g = len(geradas)

    linhas_expr = [
        f"{CIANO}{NEGRITO}{i:>2}.{RESET} {AMARELO}{eixo_g:<16}{RESET} | {expr_g}"
        for i, (eixo_g, expr_g, _) in enumerate(geradas, start=1)
    ]
    desenhar_quadro_multi(
        [
            [f"{VERDE}{NEGRITO}RESUMO DO TEMA '{r.nome_eixo}' ({total_g} expressão(ões)){RESET}"],
            linhas_expr,
            [
                f"{NEGRITO}Ações principais:{RESET}",
                f"  {VERDE}{NEGRITO}[1]{RESET} Seguir para a Pré-Visualização por Indexador {CINZA}(ou pressione [Enter]){RESET}",
                f"  {CIANO}{NEGRITO}[2]{RESET} Salvar este tema e adicionar OUTRO tema diferente",
            ],
        ],
        cor_borda=VERDE,
    )
    dec = input_campo_setas(
        "O que deseja fazer com este tema [1 ou 2]?",
        subtitulo="Pressione [Enter] ou digite '1' para avançar, ou '2' para adicionar outro tema.",
        secao_nav=_secao_nav_construtor(7, n_pos=n_pos),
    ).strip() or "1"
    acao_n, dest = _tratar_nav_construtor(dec, 7, r, tema_num, n_pos, "RESUMO DO TEMA")
    if acao_n == "cancelar":
        return _CANCELAR_TEMA
    if acao_n == "ir" and dest is not None:
        return dest
    if acao_n == "ficar":
        return 7
    if dec not in ("1", "2"):
        exibir_erro_etapa("RESUMO DO TEMA", f"Opção '{dec}' inválida.", "Digite '1', '2' ou comando de volta.")
        return 7

    msg_conf = (
        f"Confirmar {total_g} busca(s) de '{r.nome_eixo}' e avançar para Pré-Visualização?"
        if dec == "1"
        else f"Confirmar '{r.nome_eixo}' e iniciar criação do Tema {tema_num + 1:02d}?"
    )
    if input_sn(msg_conf, etapa_nome="RESUMO DO TEMA") != "s":
        return 7

    for eixo_g, expr_g, idioma_g in geradas:
        qi = QueryItem(
            eixo=eixo_g,
            query_canonica=expr_g,
            termos_chave=extrair_termos_de_query(expr_g),
            termos_not=extrair_termos_not(expr_g),
        )
        ctx.queries_finais.append((qi, idioma_g))
    if dec == "2":
        transicao_etapa(f"Tema salvo! Iniciando Tema {tema_num + 1:02d}...")
        return _NOVO_TEMA
    return _CONCLUIR


_PASSOS_CONSTRUTOR: Dict[int, Callable[[_ContextoPasso], int]] = {
    1: _passo_1_eixo,
    2: _passo_2_descritores,
    3: _passo_3_aspas,
    4: _passo_4_exclusoes,
    5: _passo_5_combinacoes,
    6: _passo_6_revisao,
    7: _passo_7_resumo,
}


def executar_construtor_guiado(apis_selecionadas: List[str]) -> List[Tuple[QueryItem, str]]:
    """Conduz o pesquisador pelos 6 passos (+ resumo) de cada tema e devolve as buscas aprovadas.

    Cada passo é uma função `_passo_N(ctx)` que devolve o próximo passo; devolve lista vazia se o
    pesquisador cancelar o tema (volta para a Etapa 4.1).
    """
    queries_finais: List[Tuple[QueryItem, str]] = []
    tema_num = 1
    _exibir_abertura_construtor()

    while True:
        r = _TemaRascunho(nome_eixo=f"TEMA_{tema_num:02d}")
        passo = 1
        while True:
            ctx = _ContextoPasso(r=r, tema_num=tema_num, n_pos=len(r.termos_brutos), queries_finais=queries_finais)
            passo = _PASSOS_CONSTRUTOR[passo](ctx)
            if passo == _CANCELAR_TEMA:
                return []
            if passo == _CONCLUIR:
                return queries_finais
            if passo == _NOVO_TEMA:
                tema_num += 1
                break
