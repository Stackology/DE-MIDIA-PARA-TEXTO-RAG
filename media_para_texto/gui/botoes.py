"""
Botões reutilizáveis da interface gráfica.

Fábrica única dos botões de atalho para as pastas de saída: a barra superior
e o painel avançado usam exatamente o mesmo estilo e a mesma ligação com o
utilitário multiplataforma gui.pastas, de modo que os atalhos se comportem
igual em qualquer lugar da interface.
"""

from __future__ import annotations

import tkinter
from collections.abc import Callable
from pathlib import Path

import customtkinter as ctk

#: Cor padrão dos atalhos (discretos, fora da ação principal).
COR_ATALHO = "#333333"
#: Cor de destaque do atalho quando é a ação principal de uma seção.
COR_ATALHO_DESTAQUE = "#1f6aa5"
#: Cor de foco (hover) correspondente a cada cor acima.
COR_ATALHO_HOVER = "#444444"
#: Cor de foco da variante em destaque.
COR_ATALHO_HOVER_DESTAQUE = "#144870"


def criar_botoo_pasta(
    mestre: tkinter.Misc,
    rotulo: str,
    pasta: Path,
    ao_abrir: Callable[[Path], None],
    *,
    largura: int | None = None,
    destaque: bool = False,
) -> ctk.CTkButton:
    """
    Cria um botão de atalho que abre uma pasta de saída.

    O botão não abre a pasta sozinho: chama ao_abrir(pasta), onde a janela
    trata a abertura (e exibe o caminho absoluto quando ela falha).

    Args:
        mestre (tkinter.Misc): Widget pai do botão.
        rotulo (str): Texto exibido no botão.
        pasta (Path): Pasta aberta ao clicar.
        ao_abrir (Callable[[Path], None]): Callback que recebe a pasta.
        largura (int | None): Largura fixa em pixels; None usa o padrão.
        destaque (bool): True usa a cor principal (azul) do tema.

    Returns:
        ctk.CTkButton: Botão pronto para ser posicionado na interface.
    """
    opcoes: dict[str, object] = {
        "text": rotulo,
        "height": 28,
        "fg_color": COR_ATALHO_DESTAQUE if destaque else COR_ATALHO,
        "hover_color": (
            COR_ATALHO_HOVER_DESTAQUE if destaque else COR_ATALHO_HOVER
        ),
        "command": lambda: ao_abrir(pasta),
    }
    if largura is not None:
        opcoes["width"] = largura
    return ctk.CTkButton(mestre, **opcoes)
