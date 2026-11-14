"""
Decisão da frente de entrada: interface gráfica ou linha de comando.

Regra do projeto: a flag --gui abre a GUI; a ausência total de argumentos
também (o usuário executou o programa para conhecê-lo). Qualquer outro
conjunto de argumentos segue para a CLI, que valida e reporta os erros de
uso como sempre fez — nenhum comportamento existente muda.
"""

from __future__ import annotations

# Flag que força a interface gráfica (ex.: "python main.py --gui").
FLAG_GUI = "--gui"


def deve_abrir_interface_grafica(argumentos: list[str]) -> bool:
    """
    Decide se o programa deve iniciar pela interface gráfica.

    Args:
        argumentos (list[str]): Argumentos após o nome do programa
            (sys.argv[1:]).

    Returns:
        bool: True quando --gui estiver presente (vence qualquer outro
            argumento) ou quando nenhum argumento for informado; False para
            delegar o controle à CLI.
    """
    if FLAG_GUI in argumentos:
        return True
    return not argumentos
