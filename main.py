#!/usr/bin/env python3
"""
Ponto de entrada do conversor de mídia para texto (RAG).

Uso:
    python main.py                  -> abre a interface gráfica atual
    python main.py --gui            -> força a interface gráfica atual
    python main.py --gui2           -> abre a nova interface em Flet (migração)
    python main.py <arquivo-ou-pasta> [opções]
    python main.py --url LINK [opções]
    python main.py --diagnostico

Sem argumentos (ou com --gui) o programa abre a janela gráfica atual; --gui2
abre a nova interface em Flet; qualquer outro conjunto de argumentos segue
para a CLI. As flags de interface são resolvidas antes do parser; a lista de
opções da CLI está em 'python main.py --help'.
"""

import sys

from media_para_texto.cli.interface import (
    deve_abrir_interface_grafica_2,
    iniciar_interface_grafica_2,
)
from media_para_texto.gui.despacho import deve_abrir_interface_grafica


def main() -> int:
    """Executa a frente adequada: GUI, GUI2 ou CLI."""
    if deve_abrir_interface_grafica_2(sys.argv[1:]):
        iniciar_interface_grafica_2()  # Bloqueante.
        return 0

    if deve_abrir_interface_grafica(sys.argv[1:]):
        from media_para_texto.gui import iniciar

        iniciar()  # Bloqueante: só retorna quando a janela é fechada.
        return 0

    from media_para_texto.cli import main as main_cli

    return main_cli()


if __name__ == "__main__":
    sys.exit(main())
