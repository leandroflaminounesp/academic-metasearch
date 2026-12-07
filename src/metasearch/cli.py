"""Interface de linha de comando do motor de busca (usada por `main.py` e pelo comando `academic-metasearch`)."""

from pathlib import Path
from typing import List, Optional
import argparse
import io
import sys

from metasearch.config import Settings
from metasearch.connectors import CONECTORES_DISPONIVEIS, resolver_selecao_combinada
from metasearch.interactive import executar_modo_interativo
from metasearch.loaders import (
    analisar_qualidade_queries,
    carregar_domain_profile,
    carregar_keywords_txt,
    carregar_oai_endpoints_txt,
    gerar_modelo_keywords_txt,
)
from metasearch.pipeline import executar_pipeline
from metasearch.resilience import configurar_rede_padrao


def _configurar_console_windows() -> None:
    """No Windows, garante UTF-8 no console para acentos e cores ANSI não quebrarem a saída."""
    if sys.platform != "win32":
        return
    for fluxo in (sys.stdout, sys.stderr):
        if isinstance(fluxo, io.TextIOWrapper):
            fluxo.reconfigure(encoding="utf-8", errors="replace")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Motor Federado de Busca Acadêmica (100% APIs abertas e gratuitas + entrada .txt)"
    )
    parser.add_argument(
        "--interativo",
        action="store_true",
        help="Inicia o assistente interativo guiado (padrão quando executado sem argumentos).",
    )
    parser.add_argument(
        "--keywords",
        type=Path,
        default=Path("DESCRITORES_MODELO.txt"),
        help="Caminho para o arquivo .txt com palavras-chave/queries.",
    )
    parser.add_argument(
        "--gerar-txt",
        type=Path,
        default=None,
        help="Cria um novo arquivo .txt modelo com guia de busca booleana e encerra.",
    )
    parser.add_argument(
        "--oai-file",
        type=Path,
        default=Path("data/oai_endpoints.example.txt"),
        help="Caminho opcional para arquivo .txt com endpoints OAI-PMH.",
    )
    parser.add_argument(
        "--no-oai",
        action="store_true",
        help="Desativa a colheita paralela de repositórios OAI-PMH.",
    )
    parser.add_argument(
        "--profile",
        type=Path,
        default=None,
        help="Caminho opcional (reservado) para perfil temático/prosopográfico JSON.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="output",
        help="Diretório de saída para SQLite, CSV, Excel e log.",
    )
    parser.add_argument(
        "--bloco",
        type=str,
        default="geral",
        help="Grupo(s) ou subgrupo(s) separados por vírgula (ex: geral, 'geral,saude', '2a', '2b', todos).",
    )
    parser.add_argument(
        "--apis",
        nargs="+",
        choices=list(CONECTORES_DISPONIVEIS.keys()),
        default=None,
        help="Subconjunto específico de conectores a executar (sobrepõe --bloco).",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=None,
        help="Score mínimo BM25 para aprovar registros (padrão: 0.0 no modo genérico).",
    )
    parser.add_argument(
        "--retomar",
        action="store_true",
        help="Opcional: reaproveita checkpoint anterior em vez de limpar a pasta e iniciar do zero.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Ponto de entrada da CLI (`python main.py` ou comando `academic-metasearch`)."""
    _configurar_console_windows()
    configurar_rede_padrao()
    argumentos = sys.argv[1:] if argv is None else argv
    if not argumentos:
        return executar_modo_interativo()

    args = build_parser().parse_args(argumentos)
    if args.interativo:
        return executar_modo_interativo()

    if args.gerar_txt is not None:
        try:
            gerado = gerar_modelo_keywords_txt(args.gerar_txt)
            print(f"[OK] Modelo gerado com sucesso em: {gerado}")
            print("Edite as linhas finais do arquivo e execute:")
            print(f"  python main.py --keywords {gerado} --output-dir {gerado.stem}")
            return 0
        except (FileExistsError, ValueError) as exc:
            print(f"[AVISO] {exc}")
            return 1

    try:
        queries = carregar_keywords_txt(args.keywords)
        for aviso in analisar_qualidade_queries(queries, bloco=args.bloco):
            print(f"[AVISO INTELIGENTE] {aviso}")

        if args.apis is not None:
            apis_sel = args.apis
            usar_oai = not args.no_oai
        else:
            apis_sel, usar_oai, _ = resolver_selecao_combinada(args.bloco)
            if args.no_oai:
                usar_oai = False

        profile = carregar_domain_profile(args.profile)
        oai_endpoints = carregar_oai_endpoints_txt(args.oai_file) if usar_oai else []
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERRO] {exc}")
        return 1

    score_min = args.min_score if args.min_score is not None else profile.score_minimo_recomendado
    settings = Settings.from_env(output_dir=args.output_dir, score_minimo=score_min)

    try:
        df = executar_pipeline(
            queries=queries,
            settings=settings,
            profile=profile,
            oai_endpoints=oai_endpoints,
            apis_selecionadas=apis_sel,
            bloco=args.bloco,
            limpar_antes=not args.retomar,
        )
        print(f"\n[SUCESSO] Busca concluída! Total de registros únicos: {len(df)}")
        print(f"Arquivos gerados em: {settings.output_dir.resolve()}")
        return 0
    except KeyboardInterrupt:
        print("\n[INTERRUPÇÃO] Execução pausada.")
        return 130

