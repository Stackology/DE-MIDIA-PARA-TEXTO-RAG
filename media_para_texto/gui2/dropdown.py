"""
Seletor suspenso reutilizável da interface em Flet.

Na GUI anterior este módulo existia para contornar os menus nativos do Tk, que
invertiam o cursor. No Flet o ``Dropdown`` já é um componente Material moderno;
este módulo apenas centraliza a fábrica, para que todos os seletores da janela e
do painel avançado tenham exatamente o mesmo comportamento: opções fechadas,
rótulo como chave e callback opcional de seleção.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

import flet as ft


def criar_dropdown(
    opcoes: Iterable[str],
    valor: str,
    ao_selecionar: Callable[[object], None] | None = None,
    *,
    largura: int | None = None,
) -> ft.Dropdown:
    """
    Cria um seletor fechado com as opções informadas.

    Args:
        opcoes (Iterable[str]): Rótulos exibidos, na ordem desejada.
        valor (str): Rótulo inicialmente selecionado.
        ao_selecionar (Callable[[object], None] | None): Callback chamado a
            cada seleção do usuário; recebe o evento do Flet.
        largura (int | None): Largura fixa em pixels; None usa o padrão do Flet.

    Returns:
        ft.Dropdown: Seletor pronto para a interface.

    Raises:
        ValueError: Se a lista de opções estiver vazia.
    """
    rotulos = list(opcoes)
    if not rotulos:
        raise ValueError("O seletor precisa de pelo menos uma opção.")
    argumentos: dict[str, object] = {
        "value": valor,
        "options": [
            ft.DropdownOption(key=rotulo, text=rotulo) for rotulo in rotulos
        ],
    }
    if largura is not None:
        argumentos["width"] = largura
    if ao_selecionar is not None:
        argumentos["on_select"] = ao_selecionar
    return ft.Dropdown(**argumentos)
