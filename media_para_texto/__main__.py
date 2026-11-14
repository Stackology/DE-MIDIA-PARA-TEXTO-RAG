"""
Ponto de entrada via 'python -m media_para_texto' (equivalente a main.py).

Sem argumentos (ou com --gui) abre a interface gráfica atual; --gui2 abre a
nova interface em Flet; qualquer outro conjunto de argumentos segue para a CLI.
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
