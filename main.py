#!/usr/bin/env python3
"""Atalho para executar o motor direto do repositório clonado: `python main.py [opções]`.

Com o pacote instalado (`pip install -e .`), o mesmo fluxo está disponível no comando `academic-metasearch`.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from metasearch.cli import main  # noqa: E402 - depende do sys.path ajustado acima

if __name__ == "__main__":
    raise SystemExit(main())
