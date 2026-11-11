#!/usr/bin/env python3
"""
Ponto de entrada do conversor de mídia para texto (RAG).

Uso:
    python main.py                  -> abre a interface gráfica (GUI)
    python main.py --gui            -> força a interface gráfica
    python main.py <arquivo-ou-pasta> [opções]
    python main.py --url LINK [opções]
    python main.py --diagnostico

Sem argumentos (ou com --gui) o programa abre a janela gráfica; qualquer
outro conjunto de argumentos segue para a CLI. A lista completa de opções
está em 'python main.py --help'.
"""

import sys

from media_para_texto.gui.despacho import deve_abrir_interface_grafica


def main() -> int:
    """Executa a frente adequada: GUI sem argumentos ou com --gui; senão CLI."""
    if deve_abrir_interface_grafica(sys.argv[1:]):
        from media_para_texto.gui import iniciar

        iniciar()  # Bloqueante: só retorna quando a janela é fechada.
        return 0

    from media_para_texto.cli import main as main_cli

    return main_cli()


if __name__ == "__main__":
    sys.exit(main())
