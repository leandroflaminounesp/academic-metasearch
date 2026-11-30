from pathlib import Path
import os
import shutil
import subprocess
import sys

from metasearch.config import Settings
from metasearch.connectors import BLOCOS_CONECTORES
from metasearch.loaders import (
    carregar_domain_profile,
    carregar_keywords_txt,
    carregar_oai_endpoints_txt,
    gerar_modelo_keywords_txt,
)
from metasearch.pipeline import BarraProgressoVisual, _ativar_cores_ansi_windows, executar_pipeline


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
        if sys.platform == "darwin" and shutil.which("open"):
            subprocess.Popen(["open", str(caminho_abs)])
            return True
        if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
            if shutil.which("xdg-open"):
                subprocess.Popen(["xdg-open", str(caminho_abs)])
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
    except Exception:
        pass


def exibir_boas_vindas() -> None:
    _ativar_cores_ansi_windows()
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET

    print(f"""
{A}{'=' * 78}
  {N}MOTOR FEDERADO DE BUSCA ACADEMICA (academic-metasearch){R}{A}
{'=' * 78}{R}
  {N}Bem-vindo(a)!{R} Voce esta em uma estacao de metabusca cientifica reprodutivel.
  O sistema consulta multiplas bases academicas, aplica ranqueamento BM25,
  deduplica via SQLite WAL e gera tabelas em {V}Excel (.xlsx){R} e {V}CSV{R} (10 colunas).

  {N}QUADRO DE INDEXACOES E DISTINCAO POR TIERS:{R}

  {V}[TIER 1: 100% Gratuitas e Abertas - Zero Chaves / Zero Cadastro]{R}
  * {N}Globais Multidisciplinares:{R} OpenAlex, Crossref, DOAJ, OpenAIRE, Zenodo, Dataverse
  * {N}Brasil & America Latina:{R} BDTD (Teses/Dissertacoes BR), Oasisbr (IBICT), BrCris, LA Referencia, SciELO
  * {N}Saude & Biomedicina:{R} PubMed (NCBI), Europe PMC
  * {N}Educacao & Humanidades:{R} ERIC (Education Resources Information Center)
  * {N}Exatas & Preprints:{R} arXiv, HAL Science, DataCite (DOIs e Datasets)
  * {N}OAI-PMH Universitario:{R} UNESP, UNICAMP, IPEA, Redalyc, CLACSO, Dialnet

  {A}[TIER 2: Gratuitas, mas exigem cadastro para chave de cota ampliada]{R}
  * {N}CORE API v3{R} -> {C}https://core.ac.uk/services/api{R} (configurar CORE_API_KEY no .env)
  * {N}Semantic Scholar{R} -> {C}https://www.semanticscholar.org/product/api{R} (configurar S2_API_KEY no .env)
  *(Observacao: As bases Tier 2 so sao acionadas no bloco 'chaves' ou 'todos').

  {N}TAXONOMIA DE BLOCOS DISPONIVEIS (--bloco):{R}
  * {A}geral{R}    : Nucleo multidisciplinar estavel (9 bases abertas Tier 1) [Padrao]
  * {A}brasil{R}   : Foco total na producao brasileira e teses (BDTD, Oasisbr, BrCris, LA Referencia, SciELO)
  * {A}saude{R}    : Foco em saude e biomedicina (PubMed, Europe PMC, OpenAlex, DOAJ)
  * {A}educacao{R} : Foco em educacao e ciencias humanas (ERIC, OpenAlex, DOAJ, BDTD, Oasisbr)
  * {A}exatas{R}   : Foco em exatas, computacao e preprints (arXiv, HAL, DataCite, OpenAlex)
  * {A}chaves{R}   : Bases com cadastro gratuito opcional (CORE, Semantic Scholar)
  * {A}todos{R}    : {N}Varredura massiva em todas as 18 bases integradas!{R}
""")


def executar_modo_interativo() -> int:
    exibir_boas_vindas()
    A = BarraProgressoVisual.AMARELO
    V = BarraProgressoVisual.VERDE
    C = BarraProgressoVisual.CIANO
    N = BarraProgressoVisual.NEGRITO
    R = BarraProgressoVisual.RESET

    resp = input(f"  {N}Voce deseja iniciar a busca? [S/N]: {R}").strip().lower()
    if resp not in ("s", "sim", "y", "yes"):
        print(f"\n  {C}Tudo bem! Quando quiser iniciar, execute: python main.py{R}\n")
        return 0

    # CLAUSULA DE E-MAIL ACADEMICO (Polite Pool / Prioridade de Trafego)
    print(f"\n  {N}CLAUSULA DE CORTESIA ACADEMICA (Polite Pool):{R}")
    print(f"  Informar seu e-mail garante prioridade e evita bloqueios no OpenAlex, Crossref e Unpaywall.")
    email_padrao = os.getenv("ACADEMIC_EMAIL", "")
    prompt_email = f"  Digite seu e-mail academico [Enter = {A}{email_padrao or 'pesquisador@instituicao.br'}{R}]: "
    email_digitado = input(prompt_email).strip()
    academic_email = email_digitado or email_padrao or "pesquisador@instituicao.br"
    os.environ["ACADEMIC_EMAIL"] = academic_email
    print(f"  {V}[OK]{R} E-mail registrado para as requisicoes: {A}{academic_email}{R}")

    # 1. Escolha do bloco
    blocos_validos = list(BLOCOS_CONECTORES.keys())
    bloco = input(
        f"\n  Escolha o bloco {C}({', '.join(blocos_validos)}){R} [Enter = {A}geral{R}]: "
    ).strip().lower() or "geral"
    if bloco not in BLOCOS_CONECTORES:
        print(f"  {A}[AVISO] Bloco '{bloco}' nao reconhecido. Usando 'geral'.{R}")
        bloco = "geral"

    # 2. OAI-PMH
    resp_oai = input(
        f"  Incluir repositorios universitarios OAI-PMH (UNESP, UNICAMP, IPEA, etc.)? [S/n] [Enter = {V}Sim{R}]: "
    ).strip().lower()
    usar_oai = resp_oai not in ("n", "nao", "não", "no")

    # 3. Arquivo .txt
    nome_txt = input(
        f"  Arquivo .txt de palavras-chave [Enter = {A}COMECAR_AQUI_BUSCA.txt{R}]: "
    ).strip() or "COMECAR_AQUI_BUSCA.txt"
    caminho_txt = Path(nome_txt)
    if not caminho_txt.exists():
        gerar_modelo_keywords_txt(caminho_txt)
        print(f"  {V}[OK] Novo arquivo modelo criado em: {caminho_txt}{R}")

    # 4. Pasta de saida
    pasta_padrao = f"output_{caminho_txt.stem}" if caminho_txt.name != "COMECAR_AQUI_BUSCA.txt" else "output"
    output_dir = input(
        f"  Pasta para salvar os resultados [Enter = {A}{pasta_padrao}{R}]: "
    ).strip() or pasta_padrao

    # 5. Abre o editor
    print(f"\n  {C}[ABRINDO]{R} Abrindo '{caminho_txt}' para voce editar suas palavras-chave...")
    abriu = abrir_arquivo_editor(caminho_txt)
    if not abriu:
        print(f"  {A}[AVISO]{R} Abra manualmente o arquivo: {caminho_txt.resolve()}")

    print(f"""
  {N}INSTRUCOES RAPIDAS:{R}
    1) Role ate a {A}PARTE 4{R} do arquivo.
    2) Escreva suas buscas (2 a 5 termos por linha).
    3) {V}SALVE o arquivo (Ctrl+S){R} no editor e volte para esta janela.
""")

    while True:
        comando = input(
            f"  Digite {V}continuar{R} para iniciar a busca (ou {A}sair{R} para cancelar): "
        ).strip().lower()
        if comando in ("sair", "cancelar", "n", "exit", "quit"):
            print(f"\n  {A}Busca cancelada pelo usuario.{R}\n")
            return 0
        if comando != "continuar":
            print(f"  {A}Aguardando... Salve o arquivo .txt e digite exatamente 'continuar'.{R}")
            continue

        try:
            queries = carregar_keywords_txt(caminho_txt)
            break
        except (FileNotFoundError, ValueError) as exc:
            print(f"  {A}[ERRO NO .TXT]{R} {exc}")
            print("  Confira a Parte 4 do arquivo, salve novamente e digite 'continuar'.")

    profile = carregar_domain_profile(None)
    oai_file = Path("data/oai_endpoints.example.txt")
    oai_endpoints = carregar_oai_endpoints_txt(oai_file) if usar_oai else []
    settings = Settings.from_env(
        output_dir=output_dir,
        score_minimo=profile.score_minimo_recomendado,
        academic_email=academic_email,
    )

    print(f"\n  {V}[INICIANDO]{R} Bloco: {A}{bloco}{R} | Queries: {C}{len(queries)}{R} | Saida: {C}{output_dir}/{R}\n")
    try:
        df = executar_pipeline(
            queries=queries,
            settings=settings,
            profile=profile,
            oai_endpoints=oai_endpoints,
            bloco=bloco,
        )
        print(f"\n  {V}[SUCESSO]{R} Busca concluida! Total de registros unicos: {N}{len(df)}{R}")
        print(f"  Planilha Excel: {settings.excel_path.resolve()}")
        print(f"  Log Auditoria : {settings.log_path.resolve()}")

        abrir_res = input(f"\n  Deseja abrir a pasta de resultados agora? [S/n]: ").strip().lower()
        if abrir_res not in ("n", "nao", "não", "no"):
            abrir_pasta_saida(settings.output_dir)
        return 0
    except KeyboardInterrupt:
        print(f"\n  {A}[INTERRUPCAO]{R} Execucao pausada. Progresso salvo no checkpoint SQLite.")
        return 130
