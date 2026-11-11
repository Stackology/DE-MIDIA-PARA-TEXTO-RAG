#!/usr/bin/env python3
"""
Ponto de entrada do conversor de mídia para texto (RAG).

Uso:
    python main.py <arquivo-ou-pasta> [opções]
    python main.py --diagnostico

A lista completa de opções está em 'python main.py --help'.
"""

import sys

from media_para_texto.cli import main

if __name__ == "__main__":
    sys.exit(main())
