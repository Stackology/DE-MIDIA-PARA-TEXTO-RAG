"""
Botões reutilizáveis da interface gráfica em Flet.

Fábrica única dos atalhos para as pastas de saída: a barra superior e o painel
avançado usam exatamente o mesmo componente e a mesma ligação com o utilitário
multiplataforma ``gui2.pastas``. Nenhum botão abre a pasta diretamente — todos
chamam o callback da janela, que concentra o tratamento de erro e a mensagem
com o caminho absoluto.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import flet as ft


def criar_botao_pasta(
    rotulo: str,
    pasta: Path,
    ao_abrir: Callable[[Path], None],
    *,
    largura: int | None = None,
    destaque: bool = False,
) -> ft.OutlinedButton:
    """
    Cria um botão de atalho que abre uma pasta de saída.

    Args:
        rotulo (str): Texto exibido no botão.
        pasta (Path): Pasta aberta ao clicar.
        ao_abrir (Callable[[Path], None]): Callback que recebe a pasta.
        largura (int | None): Largura fixa em pixels; None usa o tamanho
            natural do conteúdo.
        destaque (bool): True usa o estilo preenchido tonal (ação principal de
            uma seção); False usa o estilo contornado discreto.

    Returns:
        ft.OutlinedButton: Botão pronto para ser posicionado na interface.
    """
    # O ícone comunica a ação sem depender do texto completo em janelas
    # estreitas; o callback preserva a mesma assinatura da GUI anterior.
    tipo = ft.FilledTonalButton if destaque else ft.OutlinedButton
    opcoes: dict[str, object] = {
        "content": rotulo,
        "icon": ft.Icons.FOLDER_OPEN,
        "on_click": lambda _evento: ao_abrir(pasta),
    }
    if largura is not None:
        opcoes["width"] = largura
    return tipo(**opcoes)
