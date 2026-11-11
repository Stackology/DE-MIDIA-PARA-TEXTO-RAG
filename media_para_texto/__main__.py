"""
Ponto de entrada via 'python -m media_para_texto' (equivalente a main.py).

Sem argumentos (ou com --gui) abre a interface gráfica; qualquer outro
conjunto de argumentos segue para a CLI.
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
