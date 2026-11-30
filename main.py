#!/usr/bin/env python3
from pathlib import Path
import argparse
import sys

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Garante importação do pacote em src/ sem exigir instalação editável
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from metasearch.config import Settings
from metasearch.connectors import BLOCOS_CONECTORES, CONECTORES_DISPONIVEIS
from metasearch.interactive import executar_modo_interativo
from metasearch.loaders import (
    carregar_domain_profile,
    carregar_keywords_txt,
    carregar_oai_endpoints_txt,
    gerar_modelo_keywords_txt,
)
from metasearch.pipeline import executar_pipeline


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
        default=Path("COMECAR_AQUI_BUSCA.txt"),
        help="Caminho para o arquivo .txt com palavras-chave/queries (padrão: COMECAR_AQUI_BUSCA.txt).",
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
        choices=list(BLOCOS_CONECTORES.keys()),
        default="geral",
        help="Bloco temático/regional pré-configurado (padrão: geral).",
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
    return parser


def main() -> int:
    if len(sys.argv) == 1:
        return executar_modo_interativo()

    args = build_parser().parse_args()
    if args.interativo:
        return executar_modo_interativo()

    if args.gerar_txt is not None:
        try:
            gerado = gerar_modelo_keywords_txt(args.gerar_txt)
            print(f"[OK] Modelo gerado com sucesso em: {gerado}")
            print("Edite as linhas finais do arquivo e execute:")
            print(f"  python main.py --keywords {gerado} --output-dir saida_{gerado.stem}")
            return 0
        except FileExistsError as exc:
            print(f"[AVISO] {exc}")
            return 1

    queries = carregar_keywords_txt(args.keywords)
    profile = carregar_domain_profile(args.profile)
    oai_endpoints = [] if args.no_oai else carregar_oai_endpoints_txt(args.oai_file)

    score_min = args.min_score if args.min_score is not None else profile.score_minimo_recomendado
    settings = Settings.from_env(output_dir=args.output_dir, score_minimo=score_min)

    try:
        df = executar_pipeline(
            queries=queries,
            settings=settings,
            profile=profile,
            oai_endpoints=oai_endpoints,
            apis_selecionadas=args.apis,
            bloco=args.bloco,
        )
        print(f"\n[SUCESSO] Busca concluída! Total de registros únicos: {len(df)}")
        print(f"Arquivos gerados em: {settings.output_dir.resolve()}")
        return 0
    except KeyboardInterrupt:
        print("\n[INTERRUPÇÃO] Execução pausada. Progresso salvo no checkpoint SQLite.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
