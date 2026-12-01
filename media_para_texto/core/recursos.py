"""
Localização de recursos empacotados (modo desenvolvimento e PyInstaller).

O programa não assume um diretório de trabalho fixo: quando roda a partir do
código-fonte, os recursos vivem na raiz do repositório; quando é congelado pelo
PyInstaller (onefile ou onedir), vivem no diretório exposto em ``sys._MEIPASS``.
Toda leitura de ícones, metadados ou outros arquivos de apoio deve passar por
``caminho_recurso`` para funcionar nos dois modos.

Nenhuma dependência externa: apenas ``pathlib`` e a biblioteca padrão.
"""

from __future__ import annotations

import sys
from pathlib import Path


def diretorio_recurso() -> Path:
    """
    Diretório-base onde os recursos do programa estão disponíveis.

    Em execução congelada (PyInstaller), respeita ``sys._MEIPASS`` — que aponta
    para a pasta temporária do onefile ou para a pasta ``_internal`` do onedir.
    Em desenvolvimento, devolve a raiz do repositório (dois níveis acima deste
    arquivo: ``core/`` -> pacote -> raiz).

    Returns:
        Path: Diretório absoluto usado como raiz para os recursos.
    """
    empacotado = getattr(sys, "_MEIPASS", None)
    if empacotado:
        return Path(empacotado).resolve()
    return Path(__file__).resolve().parents[2]


def caminho_recurso(*partes: str) -> Path:
    """
    Monta o caminho de um recurso empacotado ou do repositório.

    Args:
        *partes (str): Componentes relativos ao diretório-base
            (ex.: ``"assets"``, ``"media-para-texto.png"``).

    Returns:
        Path: Caminho absoluto do recurso (a existência não é verificada).
    """
    return diretorio_recurso().joinpath(*partes)
