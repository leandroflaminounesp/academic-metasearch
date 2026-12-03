from dataclasses import dataclass, field
from itertools import combinations
from math import comb
from typing import Dict, List, Optional, Tuple
import re

from metasearch.loaders import QueryItem, extrair_termos_de_query, extrair_termos_not
from metasearch.translator import traduzir_lista_cientifica, traduzir_lista_termos, verificar_ortografia_termos

VERMELHO = "\033[91m"
AMARELO = "\033[93m"
VERDE = "\033[92m"
CIANO = "\033[96m"
NEGRITO = "\033[1m"
SUBLINHADO = "\033[4m"
CINZA = "\033[90m"
RESET = "\033[0m"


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
    """
    Monta expressão booleana completa com aspas, parênteses, OR, AND e NOT (...).
    """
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
    """
    Gera combinações flexíveis: 'duplas', 'trios', 'quartetos', 'todos' (tudo junto),
    ou 'esgotamento' (completo, sem teto artificial quando max_queries is None).
    Quando há âncora fixa no esgotamento, inclui também o termo âncora sozinho (k=1).
    """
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


@dataclass
class _TemaRascunho:
    nome_eixo: str = "TEMA_01"
    termos_brutos: List[str] = field(default_factory=list)
    aspas_map: Dict[int, bool] = field(default_factory=dict)
    indices_not: List[int] = field(default_factory=list)
    extras_not: List[Tuple[str, bool]] = field(default_factory=list)
    linhas_plano: List[_LinhaManual] = field(default_factory=list)
    variacoes_pt: Dict[int, List[str]] = field(default_factory=dict)
    variacoes_not_pt: Dict[int, List[str]] = field(default_factory=dict)
    modo_idioma: str = "1"
    traducoes_pos: Dict[int, str] = field(default_factory=dict)
    variacoes_en: Dict[int, List[str]] = field(default_factory=dict)
    traducoes_not: Dict[int, str] = field(default_factory=dict)


def _eh_voltar(texto: str) -> bool:
    return texto.strip().lower() in ("voltar", "<", "<<", "v")


def _confirmar_etapa(mensagem: str = "Confirmar esta etapa e avançar?") -> bool:
    while True:
        resp = input(f"  {NEGRITO}{mensagem} [s/n] [Enter = s]: {RESET}").strip().lower() or "s"
        if resp in ("s", "sim", "yes"):
            print(f"  {VERDE}[OK] Etapa confirmada!{RESET}")
            return True
        if resp in ("n", "nao", "não", "no"):
            return False
        print(f"  {VERMELHO}[AVISO] Digite apenas 's' ou 'n'.{RESET}")


def _parse_indices(expr: str, max_val: int) -> List[int]:
    if not expr.strip():
        return []
    nums: List[int] = []
    for tok in re.split(r"[,;\s]+", expr.strip()):
        if not tok:
            continue
        if not tok.isdigit():
            raise ValueError(f"'{tok}' não é um número válido.")
        val = int(tok)
        if val < 1 or val > max_val:
            raise ValueError(f"Número {val} fora do intervalo (1 a {max_val}).")
        if val not in nums:
            nums.append(val)
    return nums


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
            forcar_off = True
            forcar_on = False
        elif tok.startswith("+"):
            bruto = tok[1:]
            forcar_off = False
            forcar_on = True
        else:
            bruto = tok
            forcar_off = False
            forcar_on = False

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
            # Toggle intuitivo: se estava sem aspas, coloca; se ja tinha, tira!
            resultado[pos] = not resultado[pos]
    return resultado


def _parse_linha_combinacao_livre(
    entrada: str,
    positivos_idx: List[int],
    rascunho: _TemaRascunho,
) -> _LinhaManual:
    raw = entrada.strip()
    n_pos = len(positivos_idx)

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
    positivos_idx: List[int],
    rascunho: _TemaRascunho,
    usar_en: bool,
    not_list: List[str],
) -> str:
    def _bloco_pos(pos_i: int) -> List[str]:
        idx_real = positivos_idx[pos_i]
        eh_frase = rascunho.aspas_map.get(idx_real, False)
        if usar_en:
            vars_en = rascunho.variacoes_en.get(idx_real)
            if vars_en:
                return [formatar_termo_booleano(v, eh_frase) for v in vars_en]
            texto = rascunho.traducoes_pos.get(idx_real, rascunho.termos_brutos[idx_real])
            return [formatar_termo_booleano(texto, eh_frase)]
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

    blocos = [_bloco_pos(pos_i) for pos_i in (linha.indices_pos or []) if 0 <= pos_i < len(positivos_idx)]
    if not blocos:
        return ""
    return montar_expressao_booleana(blocos, not_list, operador_principal=linha.operador)


def _gerar_queries_do_rascunho(rascunho: _TemaRascunho) -> List[Tuple[str, str, str]]:
    excluidos_set = set(rascunho.indices_not)
    positivos_idx = [i for i in range(len(rascunho.termos_brutos)) if i not in excluidos_set]

    def _montar_not(usar_en: bool) -> List[str]:
        n_list: List[str] = []
        for idx_not in rascunho.indices_not:
            eh_frase = rascunho.aspas_map.get(idx_not, False)
            if usar_en:
                texto = rascunho.traducoes_pos.get(idx_not, rascunho.termos_brutos[idx_not])
                n_list.append(formatar_termo_booleano(texto, eh_frase))
            else:
                for v in (rascunho.variacoes_pt.get(idx_not) or [rascunho.termos_brutos[idx_not]]):
                    n_list.append(formatar_termo_booleano(v, eh_frase))
        for k, (txt_extra, asp_extra) in enumerate(rascunho.extras_not):
            if usar_en:
                texto = rascunho.traducoes_not.get(k, txt_extra)
                n_list.append(formatar_termo_booleano(texto, asp_extra))
            else:
                for v in (rascunho.variacoes_not_pt.get(k) or [txt_extra]):
                    n_list.append(formatar_termo_booleano(v, asp_extra))
        return n_list

    linhas = rascunho.linhas_plano or [_LinhaManual(indices_pos=list(range(len(positivos_idx))), operador="AND")]
    saidas: List[Tuple[str, str, str]] = []

    def _construir_para_idioma(usar_en: bool, tag_idioma: str) -> None:
        idioma = "en" if usar_en else "pt"
        not_list = _montar_not(usar_en)
        vistas = set()
        contador = 1
        for ln in linhas:
            expr = _render_linha_manual(ln, positivos_idx, rascunho, usar_en, not_list)
            if expr and expr not in vistas:
                vistas.add(expr)
                if len(linhas) == 1:
                    eixo_nome = f"{rascunho.nome_eixo}_{tag_idioma}" if tag_idioma else rascunho.nome_eixo
                else:
                    suf = f"_{tag_idioma}" if tag_idioma else ""
                    eixo_nome = f"{rascunho.nome_eixo}_{contador:02d}{suf}"
                saidas.append((eixo_nome, expr, idioma))
                contador += 1

    if rascunho.modo_idioma == "1":
        _construir_para_idioma(False, "PT")
        _construir_para_idioma(True, "EN")
    elif rascunho.modo_idioma == "2":
        _construir_para_idioma(True, "EN")
    elif rascunho.modo_idioma == "3":
        _construir_para_idioma(False, "")

    return saidas


def executar_construtor_guiado(apis_selecionadas: List[str]) -> List[Tuple[QueryItem, str]]:
    queries_finais: List[Tuple[QueryItem, str]] = []
    tema_num = 1

    print(f"\n  {AMARELO}{'=' * 76}")
    print(f"  {NEGRITO}CONSTRUTOR GUIADO DE BUSCA BOOLEANA{RESET}{AMARELO}")
    print(f"  {'=' * 76}{RESET}")
    print(f"  * Montagem simplificada com correção gramatical e tradução opcional para Inglês.")
    print(f"  * Em qualquer etapa, digite {AMARELO}'voltar'{RESET} (ou {AMARELO}'<'{RESET}) para retornar à etapa anterior.")

    while True:
        r = _TemaRascunho(nome_eixo=f"TEMA_{tema_num:02d}")
        etapa = 1
        while etapa <= 8:
            if etapa == 1:
                print(f"\n  {CIANO}{NEGRITO}[Etapa 1/7 — Nome do Tema]{RESET}")
                padrao = f"TEMA_{tema_num:02d}"
                resp = input(f"  Nome curto para identificar este tema [Enter = {padrao}]: ").strip()
                if _eh_voltar(resp):
                    print(f"  {AMARELO}Você já está na primeira etapa deste tema.{RESET}")
                    continue
                candidato = re.sub(r"[^\w\-]+", "_", resp or padrao).strip("_") or padrao
                print(f"  Tema definido: {AMARELO}{candidato}{RESET}")
                if not _confirmar_etapa("Confirmar o nome do tema?"):
                    continue
                r.nome_eixo = candidato
                etapa = 2

            elif etapa == 2:
                print(f"\n  {CIANO}{NEGRITO}[Etapa 2/7 — Suas Palavras-Chave / Descritores]{RESET}")
                atual_str = "; ".join(r.termos_brutos)
                dica = f" [Enter = manter: {atual_str}]" if r.termos_brutos else ""
                print("  Digite quantos termos quiser separados por ';' ou ',' (incluindo exclusões se desejar).")
                resp = input(f"  Seus termos{dica}: ").strip()
                if _eh_voltar(resp):
                    etapa = 1
                    continue
                if resp:
                    brutos = [re.sub(r"\s+", " ", t).strip() for t in re.split(r"[;,]+", resp) if t.strip()]
                    vistos = set()
                    unicos = []
                    for b in brutos:
                        if b.lower() not in vistos:
                            vistos.add(b.lower())
                            unicos.append(b)
                elif r.termos_brutos:
                    unicos = list(r.termos_brutos)
                else:
                    print(f"  {VERMELHO}[AVISO] Digite pelo menos 1 termo para continuar.{RESET}")
                    continue

                if not unicos:
                    print(f"  {VERMELHO}[AVISO] Digite pelo menos 1 termo para continuar.{RESET}")
                    continue

                print(f"  Termos capturados ({len(unicos)}): {CIANO}{', '.join(unicos)}{RESET}")
                if not _confirmar_etapa("Confirmar estes termos?"):
                    continue
                r.termos_brutos = unicos
                r.aspas_map = {i: False for i in range(len(unicos))}
                r.indices_not = []
                r.extras_not = []
                r.linhas_plano = []
                r.variacoes_pt = {}
                r.variacoes_not_pt = {}
                r.variacoes_en = {}
                etapa = 3

            elif etapa == 3:
                print(f"\n  {CIANO}{NEGRITO}[Etapa 3/7 — Aspas (\"...\") para Expressões Exatas]{RESET}")
                print(
                    f"  {AMARELO}Por que usar aspas?{RESET} Sem aspas, a base procura as palavras separadas em qualquer parte\n"
                    f"  do texto. {VERDE}COM ASPAS (\"tríplice hélice\"){RESET}, exige a expressão exata e junta!"
                )
                for i, t in enumerate(r.termos_brutos, start=1):
                    marca = f'{VERDE}[COM ASPAS "..."]{RESET}' if r.aspas_map.get(i - 1) else f"{CINZA}[SEM ASPAS    ]{RESET}"
                    print(f"    {i:>2}. {marca} {t}")
                print(f"  {CINZA}Dica: digitar o número alterna (coloca/retira). Digite 'todas' ou 'nenhuma' para tudo.{RESET}")
                resp = input(
                    "  Alternar aspas (ex: 1, 3 | 'todas' | 'nenhuma') [Enter = confirmar]: "
                ).strip()
                if _eh_voltar(resp):
                    etapa = 2
                    continue
                if resp:
                    try:
                        atual_list = [r.aspas_map.get(i, False) for i in range(len(r.termos_brutos))]
                        nova_list = _aplicar_ajuste_aspas(resp, atual_list)
                        for i, val in enumerate(nova_list):
                            r.aspas_map[i] = val
                        print("")
                        for i, t in enumerate(r.termos_brutos, start=1):
                            marca = f'{VERDE}[COM ASPAS "..."]{RESET}' if r.aspas_map.get(i - 1) else f"{CINZA}[SEM ASPAS    ]{RESET}"
                            print(f"    {i:>2}. {marca} {t}")
                    except ValueError as exc:
                        print(f"  {VERMELHO}[AVISO] {exc}{RESET}")
                        continue
                if not _confirmar_etapa("Confirmar aspas?"):
                    continue
                etapa = 4

            elif etapa == 4:
                print(f"\n  {CIANO}{NEGRITO}[Etapa 4/7 — Exclusões ({VERMELHO}{SUBLINHADO}NOT{RESET}{CIANO}{NEGRITO})]{RESET}")
                print(f"  Termos que {VERMELHO}{SUBLINHADO}NÃO devem aparecer{RESET} (que atrapalham e trazem artigos fora do tema).")
                for i, t in enumerate(r.termos_brutos, start=1):
                    print(f"    {i:>2}. {t}")
                resp = input(
                    "  Digite números da lista e/ou palavras novas (sep. por ';') ou [Enter = nenhuma]: "
                ).strip()
                if _eh_voltar(resp):
                    etapa = 3
                    continue
                r.indices_not = []
                r.extras_not = []
                if resp:
                    erro = False
                    for tok in [x.strip() for x in re.split(r"[;,]+", resp) if x.strip()]:
                        if tok.isdigit():
                            v = int(tok)
                            if 1 <= v <= len(r.termos_brutos):
                                if (v - 1) not in r.indices_not:
                                    r.indices_not.append(v - 1)
                            else:
                                print(f"  {VERMELHO}[AVISO] Número {v} fora da lista.{RESET}")
                                erro = True
                                break
                        else:
                            r.extras_not.append([tok, False])
                    if erro:
                        continue

                    itens_excl_show = [
                        (r.termos_brutos[idx_n], r.aspas_map.get(idx_n, False), "lista", idx_n)
                        for idx_n in r.indices_not
                    ] + [
                        (pair[0], pair[1], "extra", k)
                        for k, pair in enumerate(r.extras_not)
                    ]
                    if itens_excl_show:
                        voltar_excl = False
                        while True:
                            print(f"\n  Exclusões marcadas ({len(itens_excl_show)}):")
                            for pos_e, (txt_e, asp_e, _, _) in enumerate(itens_excl_show, start=1):
                                m_e = f'{VERDE}[COM ASPAS "..."]{RESET}' if asp_e else f"{CINZA}[SEM ASPAS    ]{RESET}"
                                print(f"    {pos_e:>2}. {m_e} {VERMELHO}{SUBLINHADO}{txt_e}{RESET}")
                            inv = input(
                                "  Números para ADICIONAR aspas (ex: 1), '-num' para tirar, ou [Enter] para manter: "
                            ).strip()
                            if _eh_voltar(inv):
                                voltar_excl = True
                                break
                            if not inv:
                                break
                            try:
                                atual_e = [it[1] for it in itens_excl_show]
                                novas_e = _aplicar_ajuste_aspas(inv, atual_e)
                                for pos_e, novo_asp in enumerate(novas_e):
                                    txt_e, _, tipo_e, ref_e = itens_excl_show[pos_e]
                                    itens_excl_show[pos_e] = (txt_e, novo_asp, tipo_e, ref_e)
                                    if tipo_e == "lista":
                                        r.aspas_map[ref_e] = novo_asp
                                    else:
                                        r.extras_not[ref_e][1] = novo_asp
                            except ValueError as exc:
                                print(f"  {VERMELHO}[AVISO] {exc}{RESET}")
                        if voltar_excl:
                            continue
                    r.extras_not = [(p[0], p[1]) for p in r.extras_not]

                if not _confirmar_etapa("Confirmar exclusões?"):
                    continue
                etapa = 5

            elif etapa == 5:
                positivos = [i for i in range(len(r.termos_brutos)) if i not in set(r.indices_not)]
                if not positivos:
                    print(f"  {VERMELHO}[AVISO] Todos os termos ficaram como exclusão! Ajuste a Etapa 4.{RESET}")
                    etapa = 4
                    continue

                print(f"\n  {CIANO}{NEGRITO}[Etapa 5/7 — Estratégia Combinatória de Busca]{RESET}")
                print(
                    f"  {AMARELO}Guia rápido booleano:{RESET}\n"
                    f"    * {VERDE}AND{RESET} : exige que TODOS os termos da linha apareçam no artigo (afunila).\n"
                    f"    * {CIANO}OR{RESET}  : aceita QUALQUER um dos termos (amplia).\n"
                    f"    * {AMARELO}Dica{RESET}: você pode montar 1 palavra só, duplas, trios ou o esgotamento combinatório!\n"
                )
                print(f"  {NEGRITO}Seus termos disponíveis:{RESET}")
                for pos_n, idx_real in enumerate(positivos, start=1):
                    lbl = formatar_termo_booleano(r.termos_brutos[idx_real], r.aspas_map.get(idx_real, False))
                    print(f"    {CIANO}{pos_n:>2}.{RESET} {lbl}")

                n_pos = len(positivos)
                if n_pos == 1:
                    r.linhas_plano = [_LinhaManual(indices_pos=[0], operador="AND")]
                    print(f"  {VERDE}[OK] Termo único pronto para busca direta.{RESET}")
                    etapa = 6
                    continue

                print(f"\n  {NEGRITO}Como deseja montar suas combinações?{RESET}")
                print(f"    {VERDE}[1]{RESET} Construtor Livre (você monta quantas linhas quiser: 1 termo só, duplas, trios, livres)")
                print(f"    {CIANO}[2]{RESET} Combinações Automáticas (duplas, trios, quartetos, esgotamento total ou todos juntos)")
                esc_comb = input("  Escolha [Enter = 1]: ").strip() or "1"
                if _eh_voltar(esc_comb):
                    etapa = 4
                    continue

                linhas_montadas: List[_LinhaManual] = list(r.linhas_plano)

                if esc_comb == "1":
                    print(
                        f"\n  {CINZA}Exemplos do que digitar em cada linha:{RESET}\n"
                        f"    * {AMARELO}1{RESET}               -> busca só o termo 1 isolado\n"
                        f"    * {AMARELO}1, 2, 3{RESET}         -> junta 1 AND 2 AND 3\n"
                        f"    * {AMARELO}1 OR 2{RESET}          -> busca 1 OR 2\n"
                        f"    * {AMARELO}(1 OR 2) AND 3{RESET}  -> combina OR e AND usando os números\n"
                        f"    * {AMARELO}-N{RESET}              -> remove a linha N já criada (ex: -2)\n"
                        f"    * {VERDE}ok{RESET} (ou Enter)   -> conclui quando terminar suas linhas"
                    )
                    voltar_5 = False
                    while True:
                        if linhas_montadas:
                            print(f"\n  {NEGRITO}Prévia atual ({len(linhas_montadas)} linha(s)):{RESET}")
                            for idx_l, lm in enumerate(linhas_montadas, start=1):
                                ex_l = _render_linha_manual(lm, positivos, r, False, [])
                                print(f"    {VERDE}[{idx_l}]{RESET} {ex_l}")
                        entrada = input("  Nova linha (números/expressão), '-num' para apagar, ou 'ok' para concluir: ").strip()
                        if _eh_voltar(entrada):
                            voltar_5 = True
                            break
                        if not entrada or entrada.lower() in ("ok", "pronto", "fim"):
                            if not linhas_montadas:
                                print(f"  {VERMELHO}[AVISO] Adicione pelo menos 1 linha antes de concluir.{RESET}")
                                continue
                            break
                        if entrada.startswith("-") and entrada[1:].isdigit():
                            rm_i = int(entrada[1:])
                            if 1 <= rm_i <= len(linhas_montadas):
                                linhas_montadas.pop(rm_i - 1)
                                print(f"  {AMARELO}Linha {rm_i} removida.{RESET}")
                            else:
                                print(f"  {VERMELHO}[AVISO] Linha {rm_i} não existe.{RESET}")
                            continue
                        try:
                            lm = _parse_linha_combinacao_livre(entrada, positivos, r)
                            linhas_montadas.append(lm)
                        except ValueError as exc:
                            print(f"  {VERMELHO}[AVISO] {exc}{RESET}")

                    if voltar_5:
                        continue
                    r.linhas_plano = linhas_montadas

                elif esc_comb == "2":
                    anc_raw = input(
                        "  Algum número é o TEMA CENTRAL obrigatório em todas as linhas? (ou [Enter] = combinar todos entre si): "
                    ).strip()
                    if _eh_voltar(anc_raw):
                        continue
                    idx_anc: Optional[int] = None
                    if anc_raw:
                        if not anc_raw.isdigit() or not (1 <= int(anc_raw) <= n_pos):
                            print(f"  {VERMELHO}[AVISO] Número inválido.{RESET}")
                            continue
                        idx_anc = int(anc_raw) - 1

                    # Calcula contagens reais para mostrar exatamente ao usuário
                    if idx_anc is not None:
                        qtd_2 = n_pos - 1
                        qtd_3 = comb(n_pos - 1, 2) if n_pos >= 3 else 0
                        qtd_4 = comb(n_pos - 1, 3) if n_pos >= 4 else 0
                        qtd_esg = 2 ** (n_pos - 1)  # inclui termo âncora sozinho (k=1) até todos (k=n)
                    else:
                        qtd_2 = comb(n_pos, 2)
                        qtd_3 = comb(n_pos, 3) if n_pos >= 3 else 0
                        qtd_4 = comb(n_pos, 4) if n_pos >= 4 else 0
                        qtd_esg = (2 ** n_pos) - n_pos - 1

                    print(f"\n  {NEGRITO}Escolha o alcance das combinações automáticas:{RESET}")
                    print(f"    [1] Duplas (2 termos)            — {qtd_2} linha(s)")
                    if n_pos >= 3:
                        print(f"    [2] Trios (3 termos)             — {qtd_3} linha(s)")
                    if n_pos >= 4:
                        print(f"    [3] Quartetos (4 termos)         — {qtd_4} linha(s)")
                    nota_anc = " (inclui termo central sozinho até todos juntos)" if idx_anc is not None else " (de 2 até todos juntos)"
                    print(f"    [4] Esgotamento completo         — {qtd_esg} linha(s){nota_anc}")
                    print(f"    [5] Todos os {n_pos} termos juntos    — 1 linha única (AND ou OR)")
                    tam_raw = input("  Escolha [Enter = 1]: ").strip() or "1"
                    if _eh_voltar(tam_raw):
                        continue

                    if tam_raw == "5":
                        op_raw = input("  Juntar todos com [1] AND ou [2] OR? [Enter = 1]: ").strip() or "1"
                        if _eh_voltar(op_raw):
                            continue
                        op_str = "AND" if op_raw != "2" else "OR"
                        r.linhas_plano = [_LinhaManual(indices_pos=list(range(n_pos)), operador=op_str)]
                    else:
                        mapa_m = {"1": "duplas", "2": "trios", "3": "quartetos", "4": "esgotamento"}
                        if tam_raw not in mapa_m:
                            print(f"  {VERMELHO}[AVISO] Opção inválida.{RESET}")
                            continue
                        combos = gerar_combinacoes_booleanas(
                            [str(i) for i in range(n_pos)],
                            modo=mapa_m[tam_raw],
                            idx_ancora=idx_anc,
                            max_queries=None,
                        )
                        if len(combos) > 30:
                            print(
                                f"\n  {AMARELO}[ATENÇÃO]{RESET} Essa combinação gera {NEGRITO}{len(combos)} linhas{RESET} de busca."
                            )
                            lim_raw = input(
                                "  Gerar TODAS [Enter], digitar um máximo (ex: 50), ou 'v' para voltar: "
                            ).strip().lower()
                            if _eh_voltar(lim_raw):
                                continue
                            if lim_raw.isdigit() and int(lim_raw) > 0:
                                combos = combos[: int(lim_raw)]
                        r.linhas_plano = [_LinhaManual(indices_pos=[int(x) for x in g], operador="AND") for g in combos]
                else:
                    print(f"  {VERMELHO}[AVISO] Digite 1 ou 2.{RESET}")
                    continue

                total_comb = len(r.linhas_plano)
                print(f"\n  {VERDE}[OK]{RESET} {NEGRITO}Prévia combinatória ({total_comb} linha(s)):{RESET}")
                if total_comb <= 25:
                    for idx_c, lm in enumerate(r.linhas_plano, start=1):
                        print(f"    {CIANO}{idx_c:>2}.{RESET} {_render_linha_manual(lm, positivos, r, False, [])}")
                else:
                    for idx_c in range(1, 13):
                        lm = r.linhas_plano[idx_c - 1]
                        print(f"    {CIANO}{idx_c:>3}.{RESET} {_render_linha_manual(lm, positivos, r, False, [])}")
                    print(f"    {CINZA}... (+ {total_comb - 15} combinações intermediárias) ...{RESET}")
                    for idx_c in range(total_comb - 2, total_comb + 1):
                        lm = r.linhas_plano[idx_c - 1]
                        print(f"    {CIANO}{idx_c:>3}.{RESET} {_render_linha_manual(lm, positivos, r, False, [])}")

                if not _confirmar_etapa("Confirmar estas combinações?"):
                    continue
                etapa = 6

            elif etapa == 6:
                print(f"\n  {CIANO}{NEGRITO}[Etapa 6/7 — Revisão Gramatical e Acentuação (Português)]{RESET}")
                print(f"  {CINZA}Verificando ortografia/acentos (siglas em MAIÚSCULAS como ETEC são preservadas)...{RESET}")
                todos_pt = list(r.termos_brutos) + [txt for txt, _ in r.extras_not]
                sugestoes = verificar_ortografia_termos(todos_pt)

                r.variacoes_pt = {i: [t] for i, t in enumerate(r.termos_brutos)}
                r.variacoes_not_pt = {k: [t] for k, (t, _) in enumerate(r.extras_not)}

                if not sugestoes:
                    print(f"  {VERDE}[OK] Nenhuma correção ortográfica sugerida.{RESET}")
                else:
                    voltar_et6 = False
                    for idx_s, sug in sorted(sugestoes.items()):
                        orig = todos_pt[idx_s]
                        print(f"\n  {AMARELO}[SUGESTÃO ORTOGRÁFICA]{RESET} '{orig}'  ->  '{VERDE}{sug}{RESET}'")
                        print(f"    {VERDE}[1]{RESET} Corrigir para '{sug}'")
                        print(f"    {CIANO}[2]{RESET} Manter AMBAS ('{sug}' OR '{orig}') na busca em PT")
                        print(f"    {CINZA}[3]{RESET} Manter exatamente '{orig}'")
                        print(f"    {AMARELO}[4]{RESET} Editar / redigitar manualmente este termo agora")
                        esc_ort = input("  Escolha [Enter = 1]: ").strip() or "1"
                        if _eh_voltar(esc_ort):
                            voltar_et6 = True
                            break

                        novo_val = orig
                        ambas = False
                        if esc_ort == "1":
                            novo_val = sug
                        elif esc_ort == "2":
                            novo_val = sug
                            ambas = True
                        elif esc_ort == "4":
                            editado = input(f"  Digite a forma correta para '{orig}' [Enter = manter]: ").strip()
                            novo_val = editado or orig

                        if idx_s < len(r.termos_brutos):
                            r.termos_brutos[idx_s] = novo_val
                            r.variacoes_pt[idx_s] = [novo_val, orig] if (ambas and novo_val != orig) else [novo_val]
                        else:
                            k_e = idx_s - len(r.termos_brutos)
                            asp_e = r.extras_not[k_e][1]
                            r.extras_not[k_e] = (novo_val, asp_e)
                            r.variacoes_not_pt[k_e] = [novo_val, orig] if (ambas and novo_val != orig) else [novo_val]

                    if voltar_et6:
                        etapa = 5
                        continue

                while True:
                    print(f"\n  {NEGRITO}Termos em Português após revisão:{RESET}")
                    for i, t in enumerate(r.termos_brutos, start=1):
                        v_show = " OR ".join(r.variacoes_pt.get(i - 1, [t]))
                        print(f"    {CIANO}{i:>2}.{RESET} {v_show}")
                    ed_num = input(
                        "  Deseja editar algum termo manualmente? Digite o número ou [Enter] para confirmar: "
                    ).strip()
                    if _eh_voltar(ed_num):
                        etapa = 5
                        break
                    if not ed_num:
                        print(f"  {VERDE}[OK] Termos em Português confirmados!{RESET}")
                        etapa = 7
                        break
                    if ed_num.isdigit() and 1 <= int(ed_num) <= len(r.termos_brutos):
                        idx_ed = int(ed_num) - 1
                        novo_manual = input(f"  Novo texto para '{r.termos_brutos[idx_ed]}': ").strip()
                        if novo_manual:
                            r.termos_brutos[idx_ed] = novo_manual
                            r.variacoes_pt[idx_ed] = [novo_manual]
                            print(f"  {VERDE}[OK] Termo {ed_num} atualizado!{RESET}")
                    else:
                        print(f"  {VERMELHO}[AVISO] Número inválido.{RESET}")

            elif etapa == 7:
                print(f"\n  {CIANO}{NEGRITO}[Etapa 7/7 — Tradução para o Inglês e Lista Paralela]{RESET}")
                print(f"  {AMARELO}[AVISO]{RESET} Bases internacionais ampliam muito o alcance com descritores em Inglês.")
                print(f"    {VERDE}[1]{RESET} Traduzir para Inglês e rodar AMBAS em paralelo (Português + Inglês)")
                print(f"    {CIANO}[2]{RESET} Traduzir para Inglês e PULAR a lista em Português (rodar SOMENTE em Inglês)")
                print(f"    {CINZA}[3]{RESET} Manter apenas os termos originais (sem traduzir)")
                resp_id = input("  Escolha [Enter = 1]: ").strip() or "1"
                if _eh_voltar(resp_id):
                    etapa = 6
                    continue
                if resp_id not in ("1", "2", "3"):
                    print(f"  {VERMELHO}[AVISO] Digite 1, 2 ou 3.{RESET}")
                    continue
                r.modo_idioma = resp_id

                if resp_id in ("1", "2"):
                    print(f"\n  {CIANO}Buscando traduções científicas comparativas (Wikipédia / Google / Lingva / MyMemory)...{RESET}")
                    extras_txt = [t for t, _ in r.extras_not]
                    eh_mock = getattr(traduzir_lista_termos, "__module__", "") != "metasearch.translator"
                    if eh_mock:
                        trads_main = traduzir_lista_termos(r.termos_brutos)
                        opcoes_main = [[(trad, prov)] for _, trad, prov in trads_main]
                        trads_ext = traduzir_lista_termos(extras_txt) if extras_txt else []
                        opcoes_ext = [[(trad, prov)] for _, trad, prov in trads_ext]
                    else:
                        cient_main = traduzir_lista_cientifica(r.termos_brutos)
                        trads_main = [(o, m_t, m_p) for o, m_t, m_p, _ in cient_main]
                        opcoes_main = [ops for _, _, _, ops in cient_main]
                        cient_ext = traduzir_lista_cientifica(extras_txt) if extras_txt else []
                        trads_ext = [(o, m_t, m_p) for o, m_t, m_p, _ in cient_ext]
                        opcoes_ext = [ops for _, _, _, ops in cient_ext]

                    r.variacoes_en = {}
                    for i, (_, trad, _) in enumerate(trads_main):
                        r.traducoes_pos[i] = trad
                        r.variacoes_en[i] = [trad]
                    for k, (_, trad, _) in enumerate(trads_ext):
                        r.traducoes_not[k] = trad

                    voltar_etapa7 = False
                    while True:
                        print(f"\n  {NEGRITO}REVISÃO DA LISTA TRADUZIDA PARA O INGLÊS:{RESET}")
                        total_t = len(trads_main) + len(trads_ext)
                        for i, (orig, _, prov) in enumerate(trads_main):
                            v_en = r.variacoes_en.get(i) or [r.traducoes_pos[i]]
                            exib_en = " OR ".join(v_en)
                            print(f"    {CIANO}{i + 1:>2}.{RESET} {orig:<28} ->  {VERDE}{exib_en}{RESET}  [{prov}]")
                            if len(opcoes_main[i]) > 1:
                                alts = " | ".join(f"[{chr(97 + idx_o)}] {t_o} ({p_o})" for idx_o, (t_o, p_o) in enumerate(opcoes_main[i]))
                                print(f"        {CINZA}Alternativas: {alts}{RESET}")
                        for k, (orig, _, prov) in enumerate(trads_ext):
                            idx_show = len(trads_main) + k + 1
                            print(f"    {CIANO}{idx_show:>2}.{RESET} {VERMELHO}(NOT){RESET} {orig:<22} ->  {VERDE}{r.traducoes_not[k]}{RESET}  [{prov}]")

                        adj = input(
                            f"\n  Digite o {AMARELO}número{RESET} para escolher/editar (ou unir com OR) ou {VERDE}[Enter] / 'ok'{RESET} para aprovar: "
                        ).strip()
                        if _eh_voltar(adj):
                            voltar_etapa7 = True
                            break
                        if not adj or adj.lower() in ("ok", "aprovar", "aceitar"):
                            print(f"  {VERDE}[OK] Bloco de traduções aprovado!{RESET}")
                            break
                        if adj.isdigit() and 1 <= int(adj) <= total_t:
                            n_int = int(adj)
                            if n_int <= len(trads_main):
                                idx_m = n_int - 1
                                orig_p = r.termos_brutos[idx_m]
                                atual_p = " OR ".join(r.variacoes_en.get(idx_m) or [r.traducoes_pos[idx_m]])
                                ops_item = opcoes_main[idx_m]
                                if len(ops_item) > 1:
                                    dica_ops = " (ou letra 'a'/'b', 'a+b' para OR, ou texto manual)"
                                else:
                                    dica_ops = ""
                                novo_t = input(
                                    f"  Nova tradução para '{orig_p}' (atual: '{atual_p}'){dica_ops} [Enter = manter]: "
                                ).strip()
                                if novo_t:
                                    tokens_letra = [tk.strip().lower() for tk in re.split(r"[+,;\s]+", novo_t) if tk.strip()]
                                    letras_validas = {chr(97 + j): ops_item[j][0] for j in range(len(ops_item))}
                                    if novo_t.lower() == "or" and len(ops_item) > 1:
                                        escolhidas = [t_o for t_o, _ in ops_item[:2]]
                                        r.variacoes_en[idx_m] = escolhidas
                                        r.traducoes_pos[idx_m] = escolhidas[0]
                                    elif tokens_letra and all(tk in letras_validas for tk in tokens_letra):
                                        escolhidas = []
                                        for tk in tokens_letra:
                                            val = letras_validas[tk]
                                            if val not in escolhidas:
                                                escolhidas.append(val)
                                        r.variacoes_en[idx_m] = escolhidas
                                        r.traducoes_pos[idx_m] = escolhidas[0]
                                    else:
                                        r.variacoes_en[idx_m] = [novo_t]
                                        r.traducoes_pos[idx_m] = novo_t
                                    print(f"  {VERDE}[OK] Item {n_int} atualizado!{RESET}")
                            else:
                                k_ext = n_int - len(trads_main) - 1
                                orig_e = extras_txt[k_ext]
                                atual_e = r.traducoes_not[k_ext]
                                novo_t = input(
                                    f"  Nova tradução (NOT) para '{orig_e}' (atual: '{atual_e}') [Enter = manter]: "
                                ).strip()
                                if novo_t:
                                    r.traducoes_not[k_ext] = novo_t
                                    print(f"  {VERDE}[OK] Item {n_int} atualizado!{RESET}")
                        else:
                            print(f"  {VERMELHO}[AVISO] Digite um número de 1 a {total_t}, ou Enter/'ok' para aprovar.{RESET}")

                    if voltar_etapa7:
                        continue
                else:
                    print(f"  {VERDE}[OK] Mantida somente a lista original.{RESET}")

                etapa = 8

            elif etapa == 8:
                geradas = _gerar_queries_do_rascunho(r)
                total_g = len(geradas)
                print(f"\n  {VERDE}{'=' * 76}")
                print(f"  [OK] RESUMO DAS BUSCAS GERADAS PARA '{r.nome_eixo}' ({total_g} linha(s)){RESET}")
                print(f"  {'-' * 76}")
                if total_g <= 25:
                    for idx_g, (eixo_g, expr_g, idioma_g) in enumerate(geradas, start=1):
                        cor_idm = CIANO if idioma_g == "pt" else VERDE
                        print(f"    {idx_g:>2}. {cor_idm}[{idioma_g.upper()}]{RESET} {eixo_g:<18} | {expr_g}")
                else:
                    for idx_g in range(1, 11):
                        eixo_g, expr_g, idioma_g = geradas[idx_g - 1]
                        cor_idm = CIANO if idioma_g == "pt" else VERDE
                        print(f"    {idx_g:>3}. {cor_idm}[{idioma_g.upper()}]{RESET} {eixo_g:<18} | {expr_g}")
                    print(f"    {CINZA}... (+ {total_g - 14} buscas intermediárias; todas serão salvas no .txt) ...{RESET}")
                    for idx_g in range(total_g - 3, total_g + 1):
                        eixo_g, expr_g, idioma_g = geradas[idx_g - 1]
                        cor_idm = CIANO if idioma_g == "pt" else VERDE
                        print(f"    {idx_g:>3}. {cor_idm}[{idioma_g.upper()}]{RESET} {eixo_g:<18} | {expr_g}")

                print(f"  {'-' * 76}")
                print(f"    {VERDE}[1]{RESET} Seguir para a Pré-Visualização e Busca")
                print(f"    {CIANO}[2]{RESET} Adicionar OUTRO tema diferente")
                print(f"    {AMARELO}[3]{RESET} Voltar para corrigir alguma etapa deste tema (1 a 7)")
                dec = input("  Escolha [Enter = 1]: ").strip() or "1"

                if _eh_voltar(dec) or dec == "3":
                    qual = input("  Ir para qual etapa (1 a 7)? [Enter = 5]: ").strip() or "5"
                    etapa = int(qual) if (qual.isdigit() and 1 <= int(qual) <= 7) else 5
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
                        etapa = 99
                    else:
                        return queries_finais
                else:
                    print(f"  {VERMELHO}[AVISO] Digite 1, 2 ou 3.{RESET}")
