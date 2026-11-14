"""
Ponto de chamada das interfaces gráficas a partir da CLI.

A interface antiga continua sendo a padrão em ``python main.py`` (sem
argumentos) e ``--gui``. Esta fachada adiciona a chamada explícita da nova
interface em Flet (``gui2``) sem importar o Flet no carregamento da CLI: o
import acontece apenas quando a interface é realmente solicitada.

Uso programático:
    >>> from media_para_texto.cli import iniciar_interface_grafica_2
    >>> iniciar_interface_grafica_2()  # bloqueante

Uso no terminal:
    python main.py --gui2
    media-para-texto --gui2
"""

from __future__ import annotations

#: Flag explícita da nova interface gráfica em Flet.
FLAG_GUI_2 = "--gui2"


def deve_abrir_interface_grafica_2(argumentos: list[str]) -> bool:
    """
    Decide se a chamada deve abrir a nova interface em Flet.

    Args:
        argumentos (list[str]): Argumentos após o nome do programa
            (``sys.argv[1:]``).

    Returns:
        bool: True quando ``--gui2`` estiver presente. A ausência da flag não
            altera a regra existente (sem argumentos ou ``--gui`` continua
            abrindo a interface antiga).
    """
    return FLAG_GUI_2 in argumentos


def iniciar_interface_grafica_2() -> None:
    """
    Abre a nova interface gráfica em Flet (bloqueante).

    O import de ``gui2`` é feito dentro da função para que a CLI e os testes
    continuem funcionando em ambientes sem Flet. Erros de instalação do Flet
    são reportados pela própria ``gui2.iniciar`` como ``SystemExit``.
    """
    from media_para_texto.gui2 import iniciar

    iniciar()
