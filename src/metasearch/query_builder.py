from dataclasses import dataclass, field
from itertools import combinations
from math import comb
from typing import Dict, List, Optional, Tuple
import re
import textwrap

from metasearch.loaders import QueryItem, extrair_termos_de_query, extrair_termos_not
from metasearch.translator import verificar_ortografia_termos

VERMELHO = "\033[91m"
AMARELO = "\033[93m"
VERDE = "\033[92m"
CIANO = "\033[96m"
NEGRITO = "\033[1m"
SUBLINHADO = "\033[4m"
CINZA = "\033[90m"
RESET = "\033[0m"

SN_COLORIDO = f"[{VERDE}Sim (s){RESET} / {VERMELHO}Não (n){RESET}]"
LARGURA_QUADRO = 98
_RE_ANSI = re.compile(r"\033\[[0-9;]*m")


def vis_len(texto: str) -> int:
    """Retorna a largura visual real no terminal ignorando códigos de cor ANSI."""
    return len(_RE_ANSI.sub("", texto))


def _quebrar_linha_segura(texto: str, largura_util: int) -> List[str]:
    if vis_len(texto) <= largura_util:
        return [texto]
    sem_ansi = _RE_ANSI.sub("", texto)
    partes = textwrap.wrap(sem_ansi, width=largura_util, break_long_words=True, break_on_hyphens=False)
    return partes or [""]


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


def transicao_etapa(msg: str, cor: str = VERDE, largura: int = LARGURA_QUADRO) -> None:
    """Fecha visualmente o bloco anterior e indica transição para o próximo quadro."""
    print(f"\n  {CINZA}{'═' * largura}{RESET}")
    print(f"  {cor}▼ {msg}{RESET}")


def exibir_erro_etapa(etapa_nome: str, motivo: str, instrucao: str = "") -> None:
    """Exibe quadro vermelho chamativo identificando a etapa e orientando a correção."""
    linhas = [f"{VERMELHO}Motivo:{RESET} {motivo}"]
    if instrucao:
        linhas.append(f"{AMARELO}Como corrigir:{RESET} {instrucao}")
    desenhar_quadro(f"[ERRO DE VALIDAÇÃO — {etapa_nome}]", linhas, cor_borda=VERMELHO)


def input_campo_setas(rotulo: str, largura_campo: int = 26) -> str:
    """
    Exibe o rótulo na linha superior e, na linha de baixo, o campo delimitado
    com setas brancas »                         « destacando em Amarelo Negrito o que o usuário digita.
    """
    import sys as _sys
    BRANCO = "[97m"
    print(f"  {rotulo.lstrip()}")
    if _sys.stdin.isatty() and _sys.stdout.isatty():
        prompt = f"  {BRANCO}»{RESET} {' ' * (largura_campo - 2)}{BRANCO}«{RESET}[{largura_campo - 1}D{AMARELO}{NEGRITO}"
        val = input(prompt)
        _sys.stdout.write(RESET)
        _sys.stdout.flush()
        return val
    return input(f"  {BRANCO}»{RESET} ")


def input_sn(mensagem: str, padrao_vazio: Optional[str] = None) -> str:
    """Exibe prompt [Sim (s) / Não (n)] e imprime feedback visual verde/vermelho após a resposta."""
    sufixo = f" [Enter = {'Sim' if padrao_vazio == 's' else 'Não'}]" if padrao_vazio in ("s", "n") else ""
    resp = input(f"  {mensagem} {SN_COLORIDO}{sufixo}: ").strip().lower()
    if not resp and padrao_vazio in ("s", "n"):
        resp = padrao_vazio
    if resp in ("s", "sim", "yes"):
        print(f"  {VERDE}↳ [Sim]{RESET}")
    elif resp in ("n", "nao", "não", "no"):
        print(f"  {VERMELHO}↳ [Não]{RESET}")
    return resp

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


def _eh_voltar(texto: str) -> bool:
    return texto.strip().lower() in ("voltar", "<", "<<", "v")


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
            saidas.append((eixo_nome, expr, "pt"))
            contador += 1
    return saidas


def executar_construtor_guiado(apis_selecionadas: List[str]) -> List[Tuple[QueryItem, str]]:
    queries_finais: List[Tuple[QueryItem, str]] = []
    tema_num = 1
    total_passos = 6

    desenhar_quadro(
        "CONSTRUTOR BOOLEANO GUIADO DE BUSCA ACADÊMICA",
        [
            "Monte suas expressões booleanas em 6 passos com controle de precisão e revisão PT-BR.",
            "Navegação: digite 'v' (ou 'voltar') em qualquer passo para retornar preservando seus dados.",
        ],
        cor_borda=AMARELO,
    )

    while True:
        r = _TemaRascunho(nome_eixo=f"TEMA_{tema_num:02d}")
        etapa = 1
        while etapa <= 7:
            if etapa == 1:
                desenhar_quadro(
                    f"[Passo 1/{total_passos} — Identificação do Eixo / Tema]",
                    [
                        "Dê um nome curto para identificar este grupo de buscas (ex: TEMA_01, DEFESA).",
                        "Ele aparecerá na coluna 'Query_Origem' da planilha Excel gerada ao final.",
                    ],
                    cor_borda=CIANO,
                )
                padrao = r.nome_eixo if r.nome_definido else f"TEMA_{tema_num:02d}"
                rotulo_padrao = f"manter '{padrao}'" if r.nome_definido else padrao
                resp = input(f"  Nome do tema [Enter = {AMARELO}{rotulo_padrao}{RESET}]: ").strip()
                if _eh_voltar(resp):
                    print(f"  {CINZA}Você já está no primeiro passo deste tema.{RESET}")
                    continue
                candidato = re.sub(r"[^\w\-]+", "_", resp or padrao).strip("_") or padrao
                r.nome_eixo = candidato
                r.nome_definido = True
                transicao_etapa(f"Eixo definido como '{r.nome_eixo}'! Avançando para o Passo 2 (Descritores)...")
                etapa = 2

            elif etapa == 2:
                desenhar_quadro(
                    f"[Passo 2/{total_passos} — Descritores / Palavras-Chave Positivas]",
                    [
                        "Digite as palavras ou expressões que representam o assunto pesquisado.",
                        "Separe por ';' ou ',' (ex: inteligência artificial; robótica; educação superior).",
                        "Dica: se já quiser frase exata desde já, envolva com aspas ou ajuste no Passo 3.",
                    ],
                    cor_borda=CIANO,
                )
                atual_str = "; ".join(r.termos_brutos)
                dica = f" [Enter = manter atuais: {CIANO}{atual_str}{RESET}]" if r.termos_brutos else ""
                resp = input(f"  Seus termos positivos ('v' voltar para Passo 1){dica}: ").strip()
                if _eh_voltar(resp):
                    transicao_etapa("Retornando ao Passo 1 (Identificação do Eixo)...", cor=AMARELO)
                    etapa = 1
                    continue
                if resp:
                    brutos = [re.sub(r"\s+", " ", t).strip() for t in re.split(r"[;,]+", resp) if t.strip()]
                    unicos = []
                    aspas_init = {}
                    vistos = set()
                    for b in brutos:
                        tem_a = len(b) >= 2 and b.startswith('"') and b.endswith('"')
                        limpo = b[1:-1].strip() if tem_a else b
                        if limpo and limpo.lower() not in vistos:
                            vistos.add(limpo.lower())
                            aspas_init[len(unicos)] = tem_a
                            unicos.append(limpo)
                    if unicos != r.termos_brutos:
                        r.termos_brutos = unicos
                        r.aspas_map = aspas_init
                        r.linhas_plano = []
                        r.variacoes_pt = {i: [t] for i, t in enumerate(unicos)}
                elif not r.termos_brutos:
                    print(f"  {VERMELHO}[AVISO] Digite pelo menos 1 termo para continuar.{RESET}")
                    continue

                transicao_etapa(f"{len(r.termos_brutos)} termo(s) salvo(s)! Avançando para o Passo 3 (Controle de Aspas)...")
                etapa = 3

            elif etapa == 3:
                desenhar_quadro(
                    f"[Passo 3/{total_passos} — Controle de Aspas (Precisão vs. Amplitude)]",
                    [
                        "COM ASPAS (\"...\"): exige a expressão exata e junta (afunila e reduz falsos positivos).",
                        "SEM ASPAS          : aceita palavras soltas no texto (amplia o alcance da busca).",
                        "Digite o número para alternar (coloca/retira), 'todas' ou 'nenhuma'.",
                    ],
                    cor_borda=CIANO,
                )
                while True:
                    for i, t in enumerate(r.termos_brutos, start=1):
                        com_a = r.aspas_map.get(i - 1, False)
                        marca = f'{VERDE}[COM ASPAS "..."]{RESET}' if com_a else f"{CINZA}[SEM ASPAS    ]{RESET}"
                        print(f"    {CIANO}{i:>2}.{RESET} {marca} {t}")

                    resp_asp = input("\n  Alternar aspas (ex: 1, 3 | 'todas' | 'nenhuma' | 'v' voltar p/ Passo 2) [Enter = confirmar]: ").strip()
                    if _eh_voltar(resp_asp):
                        transicao_etapa("Retornando ao Passo 2 (Descritores Positivos)...", cor=AMARELO)
                        etapa = 2
                        break
                    if not resp_asp:
                        transicao_etapa("Configuração de aspas confirmada! Avançando para o Passo 4 (Exclusões NOT)...")
                        etapa = 4
                        break

                    try:
                        atual_l = [r.aspas_map.get(k, False) for k in range(len(r.termos_brutos))]
                        nova_l = _aplicar_ajuste_aspas(resp_asp, atual_l)
                        for k, val in enumerate(nova_l):
                            r.aspas_map[k] = val
                        print(f"  {VERDE}[OK] Aspas atualizadas!{RESET}\n")
                    except ValueError as exc:
                        print(f"  {VERMELHO}[AVISO] {exc}{RESET}\n")

            elif etapa == 4:
                desenhar_quadro(
                    f"[Passo 4/{total_passos} — Exclusão de Ruídos (Operador NOT)]",
                    [
                        "Insira aqui NOVOS termos que NÃO devem aparecer nos artigos encontrados.",
                        "Exemplo: se você busca 'cidades inteligentes', pode excluir: jogos; crianças; hospital.",
                        "Impacto: funciona como filtro de limpeza contra assuntos fora do seu tema.",
                    ],
                    cor_borda=AMARELO,
                )
                print(f"  {CINZA}Termos positivos atuais (mantidos na busca): {', '.join(r.termos_brutos)}{RESET}")

                if r.extras_not:
                    print("\n  Exclusões (NOT) salvas atualmente:")
                    for pos_e, (txt_e, asp_e) in enumerate(r.extras_not, start=1):
                        m_e = f'{VERDE}[COM ASPAS "..."]{RESET}' if asp_e else f"{CINZA}[SEM ASPAS    ]{RESET}"
                        print(f"    {VERMELHO}{pos_e:>2}. (NOT) {m_e} {txt_e}{RESET}")
                    prompt_not = "\n  Novos termos a excluir, 'limpar' para zerar, 'v' voltar p/ Passo 3 [Enter = manter atuais]: "
                else:
                    prompt_not = "\n  Novos termos a excluir (sep. por ';', 'v' voltar p/ Passo 3) [Enter = prosseguir sem exclusões]: "

                resp_not = input(prompt_not).strip()
                if _eh_voltar(resp_not):
                    transicao_etapa("Retornando ao Passo 3 (Controle de Aspas)...", cor=AMARELO)
                    etapa = 3
                    continue

                if resp_not.lower() in ("limpar", "nenhum", "nenhuma", "zerar"):
                    r.extras_not = []
                    r.variacoes_not_pt = {}
                    transicao_etapa("Exclusões removidas! Avançando para o Passo 5 (Estratégia Combinatória)...")
                    etapa = 5
                elif resp_not:
                    partes_not = [re.sub(r"\s+", " ", x).strip() for x in re.split(r"[;,]+", resp_not) if x.strip()]
                    novos_not = []
                    for p in partes_not:
                        if p.isdigit():
                            idx_p = int(p)
                            if 1 <= idx_p <= len(r.termos_brutos):
                                novos_not.append((r.termos_brutos[idx_p - 1], False))
                        else:
                            eh_a = len(p) >= 2 and p.startswith('"') and p.endswith('"')
                            limpo_n = p[1:-1].strip() if eh_a else p
                            if limpo_n:
                                novos_not.append((limpo_n, eh_a))

                    r.extras_not = novos_not
                    r.variacoes_not_pt = {k: [t] for k, (t, _) in enumerate(r.extras_not)}
                    transicao_etapa(f"{len(r.extras_not)} exclusão(ões) NOT salva(s)! Avançando para o Passo 5...")
                    etapa = 5
                else:
                    if r.extras_not:
                        transicao_etapa(f"Mantendo {len(r.extras_not)} exclusão(ões) NOT salva(s)! Avançando para o Passo 5...")
                    else:
                        transicao_etapa("Prosseguindo sem exclusões NOT... Avançando para o Passo 5...")
                    etapa = 5

            elif etapa == 5:
                n_pos = len(r.termos_brutos)
                desenhar_quadro(
                    f"[Passo 5/{total_passos} — Estratégia Combinatória (AND, OR e Esgotamento)]",
                    [
                        f"Você tem {n_pos} descritores positivos para combinar nas linhas de busca.",
                        "AND: exige TODOS os termos da linha no artigo (afunila).",
                        "OR : aceita QUALQUER um dos termos (amplia o retorno).",
                        "No modo automático você também pode variar com/sem aspas para máxima cobertura.",
                    ],
                    cor_borda=VERDE,
                )
                print(f"  {NEGRITO}Seus descritores disponíveis:{RESET}")
                for pos_n, t_pos in enumerate(r.termos_brutos, start=1):
                    lbl = formatar_termo_booleano(t_pos, r.aspas_map.get(pos_n - 1, False))
                    print(f"    {CIANO}{pos_n:>2}.{RESET} {lbl}")

                if n_pos == 1:
                    r.linhas_plano = [_LinhaManual(indices_pos=[0], operador="AND")]
                    transicao_etapa("Termo único pronto! Avançando para o Passo 6 (Revisão Ortográfica)...")
                    etapa = 6
                    continue

                if r.linhas_plano:
                    print(f"\n  {NEGRITO}Combinações já salvas ({len(r.linhas_plano)} linha(s)):{RESET}")
                    print(f"    {VERDE}[0]{RESET} Manter combinações já salvas e avançar para Passo 6")
                    print(f"    {CIANO}[1]{RESET} Refazer / editar no Construtor Livre")
                    print(f"    {AMARELO}[2]{RESET} Refazer com Combinações Automáticas")
                    esc_default = "0"
                else:
                    print(f"\n  {NEGRITO}Como deseja montar suas combinações?{RESET}")
                    print(f"    {VERDE}[1]{RESET} Construtor Livre (você monta: termo isolado '1', '1, 2', '1 OR 2', '(1 OR 2) AND 3')")
                    print(f"    {CIANO}[2]{RESET} Combinações Automáticas (duplas, trios, esgotamento completo com AND/OR e aspas)")
                    esc_default = "1"

                esc_comb = input(f"  Escolha ('v' voltar p/ Passo 4) [Enter = {esc_default}]: ").strip() or esc_default
                if _eh_voltar(esc_comb):
                    transicao_etapa("Retornando ao Passo 4 (Exclusões NOT)...", cor=AMARELO)
                    etapa = 4
                    continue

                if esc_comb == "0" and r.linhas_plano:
                    transicao_etapa(f"Mantendo {len(r.linhas_plano)} combinação(ões)! Avançando para o Passo 6...")
                    etapa = 6
                    continue

                if esc_comb == "1":
                    linhas_montadas: List[_LinhaManual] = list(r.linhas_plano)
                    print(
                        f"\n  {CINZA}Exemplos: '1' (só termo 1) | '1, 2' (1 AND 2) | '1 OR 2' | '-num' (remove) | 'ok' (concluir){RESET}"
                    )
                    voltar_5 = False
                    while True:
                        if linhas_montadas:
                            print(f"\n  Prévia atual ({len(linhas_montadas)} linha(s)):")
                            for idx_l, lm in enumerate(linhas_montadas, start=1):
                                print(f"    {VERDE}[{idx_l}]{RESET} {_render_linha_manual(lm, n_pos, r, [])}")
                        entrada = input("  Nova linha ('ok' ou Enter para concluir, 'v' voltar): ").strip()
                        if _eh_voltar(entrada):
                            voltar_5 = True
                            break
                        if not entrada or entrada.lower() in ("ok", "pronto", "fim"):
                            if not linhas_montadas:
                                print(f"  {VERMELHO}[AVISO] Crie pelo menos 1 linha antes de concluir.{RESET}")
                                continue
                            break
                        if entrada.startswith("-") and entrada[1:].isdigit():
                            rm_i = int(entrada[1:])
                            if 1 <= rm_i <= len(linhas_montadas):
                                linhas_montadas.pop(rm_i - 1)
                                print(f"  {AMARELO}Linha {rm_i} removida.{RESET}")
                            continue
                        try:
                            lm = _parse_linha_combinacao_livre(entrada, n_pos)
                            linhas_montadas.append(lm)
                        except ValueError as exc:
                            print(f"  {VERMELHO}[AVISO] {exc}{RESET}")
                    if voltar_5:
                        continue
                    r.linhas_plano = linhas_montadas
                    transicao_etapa(f"{len(r.linhas_plano)} linha(s) salva(s)! Avançando para o Passo 6...")
                    etapa = 6

                elif esc_comb == "2":
                    anc_raw = input("\n  Algum número é TEMA CENTRAL obrigatório em todas as linhas? ('v' voltar) [Enter = combinar todos]: ").strip()
                    if _eh_voltar(anc_raw):
                        continue
                    idx_anc: Optional[int] = None
                    if anc_raw:
                        if not anc_raw.isdigit() or not (1 <= int(anc_raw) <= n_pos):
                            print(f"  {VERMELHO}[AVISO] Número inválido.{RESET}")
                            continue
                        idx_anc = int(anc_raw) - 1

                    qtd_2 = n_pos - 1 if idx_anc is not None else comb(n_pos, 2)
                    qtd_3 = (comb(n_pos - 1, 2) if n_pos >= 3 else 0) if idx_anc is not None else (comb(n_pos, 3) if n_pos >= 3 else 0)
                    qtd_esg = (2 ** (n_pos - 1)) if idx_anc is not None else ((2 ** n_pos) - n_pos - 1)

                    print(f"\n  {NEGRITO}Escolha o alcance combinatório:{RESET}")
                    print(f"    [1] Duplas (2 termos)                  — {qtd_2} busca(s)")
                    if n_pos >= 3:
                        print(f"    [2] Trios (3 termos)                   — {qtd_3} busca(s)")
                    print(f"    [3] Esgotamento Completo (2 até todos) — {qtd_esg} busca(s)")
                    print(f"    [4] Todos os {n_pos} termos juntos          — 1 busca única")
                    tam_raw = input("  Escolha ('v' voltar) [Enter = 1]: ").strip() or "1"
                    if _eh_voltar(tam_raw):
                        continue

                    if tam_raw == "4":
                        op_raw = input("  Juntar todos com [1] AND ou [2] OR? [Enter = 1]: ").strip() or "1"
                        r.linhas_plano = [_LinhaManual(indices_pos=list(range(n_pos)), operador="AND" if op_raw != "2" else "OR")]
                    else:
                        mapa_m = {"1": "duplas", "2": "trios", "3": "esgotamento"}
                        modo_esc = mapa_m.get(tam_raw, "duplas")
                        combos = gerar_combinacoes_booleanas(
                            [str(i) for i in range(n_pos)],
                            modo=modo_esc,
                            idx_ancora=idx_anc,
                            max_queries=None,
                        )

                        print(f"\n  {NEGRITO}Operador entre termos combinados:{RESET}")
                        print("    [1] AND (mais precisão / exige todos juntos)")
                        print("    [2] OR  (mais amplitude / aceita qualquer um)")
                        print("    [3] Ambos (AND e OR quando aplicável)")
                        op_esc = input("  Escolha [Enter = 1]: ").strip() or "1"
                        if _eh_voltar(op_esc):
                            continue

                        print(f"\n  {NEGRITO}Variação de Aspas nas Combinações:{RESET}")
                        print("    [1] Manter aspas exatamente como configurado no Passo 3")
                        print("    [2] Gerar variantes COM e SEM aspas (amplia cobertura sem perder exatidão)")
                        resp_asp_comb = input("  Escolha [Enter = 1]: ").strip() or "1"
                        if _eh_voltar(resp_asp_comb):
                            continue

                        linhas_auto = []
                        ops = ["AND"] if op_esc == "1" else (["OR"] if op_esc == "2" else ["AND", "OR"])
                        for op_curr in ops:
                            for g in combos:
                                idxs = [int(x) for x in g]
                                linhas_auto.append(_LinhaManual(indices_pos=idxs, operador=op_curr))
                                if resp_asp_comb == "2":
                                    override = {idx: not r.aspas_map.get(idx, False) for idx in idxs}
                                    linhas_auto.append(_LinhaManual(indices_pos=idxs, operador=op_curr, override_aspas=override))
                        r.linhas_plano = linhas_auto

                    transicao_etapa(f"{len(r.linhas_plano)} combinação(ões) salva(s)! Avançando para o Passo 6...")
                    etapa = 6
                else:
                    print(f"  {VERMELHO}[AVISO] Opção inválida.{RESET}")

            elif etapa == 6:
                desenhar_quadro(
                    f"[Passo 6/{total_passos} — Revisão Gramatical e Acentuação (PT-BR)]",
                    [
                        "Verifica erros de digitação ou acentuação preservando siglas (ETEC, BNDES, UFSM).",
                        "Dica: 'Manter AMBAS (correta OR original)' amplia o retorno em bases antigas sem acento.",
                    ],
                    cor_borda=CIANO,
                )
                todos_pt = list(r.termos_brutos) + [txt for txt, _ in r.extras_not]
                sugestoes = verificar_ortografia_termos(todos_pt)

                r.variacoes_pt = {i: r.variacoes_pt.get(i, [t]) for i, t in enumerate(r.termos_brutos)}
                r.variacoes_not_pt = {k: r.variacoes_not_pt.get(k, [t]) for k, (t, _) in enumerate(r.extras_not)}

                if not sugestoes:
                    print(f"  {VERDE}[OK] Nenhuma correção ortográfica necessária.{RESET}")
                else:
                    voltar_6 = False
                    for idx_s, sug in sorted(sugestoes.items()):
                        orig = todos_pt[idx_s]
                        print(f"\n  {AMARELO}[SUGESTÃO]{RESET} '{orig}'  ->  '{VERDE}{sug}{RESET}'")
                        print(f"    [1] Corrigir para '{sug}'")
                        print(f"    [2] Manter AMBAS ('{sug}' OR '{orig}') na busca (amplia o alcance)")
                        print(f"    [3] Manter exatamente '{orig}'")
                        print(f"    [4] Editar manualmente este termo")
                        esc_ort = input("  Escolha ('v' voltar p/ Passo 5) [Enter = 1]: ").strip() or "1"
                        if _eh_voltar(esc_ort):
                            voltar_6 = True
                            break

                        novo_val, ambas = orig, False
                        if esc_ort == "1":
                            novo_val = sug
                        elif esc_ort == "2":
                            novo_val, ambas = sug, True
                        elif esc_ort == "4":
                            editado = input(f"  Forma correta para '{orig}': ").strip()
                            novo_val = editado or orig

                        if idx_s < len(r.termos_brutos):
                            r.termos_brutos[idx_s] = novo_val
                            r.variacoes_pt[idx_s] = [novo_val, orig] if (ambas and novo_val != orig) else [novo_val]
                        else:
                            k_e = idx_s - len(r.termos_brutos)
                            asp_e = r.extras_not[k_e][1]
                            r.extras_not[k_e] = (novo_val, asp_e)
                            r.variacoes_not_pt[k_e] = [novo_val, orig] if (ambas and novo_val != orig) else [novo_val]
                    if voltar_6:
                        transicao_etapa("Retornando ao Passo 5 (Estratégia Combinatória)...", cor=AMARELO)
                        etapa = 5
                        continue

                transicao_etapa("Revisão concluída! Exibindo resumo do tema...")
                etapa = 7

            elif etapa == 7:
                geradas = _gerar_queries_do_rascunho(r)
                total_g = len(geradas)

                linhas_resumo = [
                    f"Total de expressões booleanas geradas para '{r.nome_eixo}': {total_g}",
                    "Todas as expressões abaixo serão mostradas integralmente na Pré-Visualização:",
                ]
                desenhar_quadro(f"RESUMO DO TEMA '{r.nome_eixo}'", linhas_resumo, cor_borda=VERDE)

                for idx_g, (eixo_g, expr_g, _) in enumerate(geradas, start=1):
                    print(f"    {CIANO}{idx_g:>2}.{RESET} {eixo_g:<18} | {expr_g}")

                print(f"\n  {NEGRITO}O que deseja fazer agora?{RESET}")
                print(f"    {VERDE}[1]{R if False else RESET} Seguir para a Pré-Visualização completa por Indexador e Disparo")
                print(f"    {CIANO}[2]{RESET} Adicionar OUTRO tema / eixo diferente")
                print(f"    {AMARELO}[3]{RESET} Voltar para corrigir algum passo específico deste tema (Passos 1 a 6)")
                dec = input("  Escolha [Enter = 1]: ").strip() or "1"

                if _eh_voltar(dec) or dec == "3":
                    qual = input("  Ir para qual passo (1 a 6)? [Enter = 5]: ").strip() or "5"
                    alvo_p = int(qual) if (qual.isdigit() and 1 <= int(qual) <= 6) else 5
                    transicao_etapa(f"Retornando ao Passo {alvo_p} (mantendo seus dados salvos)...", cor=AMARELO)
                    etapa = alvo_p
                    continue
                if dec in ("1", "2"):
                    for eixo_g, expr_g, idioma_g in geradas:
                        qi = QueryItem(
                            eixo=eixo_g,
                            query_canonica=expr_g,
                            termos_chave=extrair_termos_de_query(expr_g),
                            termos_not=extrair_termos_not(expr_g),
                        )
                        queries_finais.append((qi, idioma_g))
                    if dec == "2":
                        tema_num += 1
                        transicao_etapa(f"Tema salvo! Iniciando Tema {tema_num:02d}...")
                        etapa = 99
                    else:
                        return queries_finais
                else:
                    print(f"  {VERMELHO}[AVISO] Digite 1, 2 ou 3.{RESET}")
