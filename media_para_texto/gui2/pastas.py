"""
Abertura segura de pastas de saída no gerenciador de arquivos do sistema.

Utilitário da interface gráfica, sem dependência de widgets: cria a pasta
quando necessário e delega a abertura ao comando nativo de cada plataforma
(os.startfile no Windows, "open" no macOS e "xdg-open" no Linux). Os comandos
são executados via subprocess com lista de argumentos (sem shell); qualquer
falha vira ErroAberturaPasta com o caminho absoluto para o usuário.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


class ErroAberturaPasta(RuntimeError):
    """Erro ao criar ou abrir uma pasta no gerenciador de arquivos."""


def abrir_pasta(pasta: Path) -> Path:
    """
    Cria (se preciso) e abre uma pasta no gerenciador de arquivos nativo.

    Args:
        pasta (Path): Pasta a abrir; pode ser relativa ao diretório de
            execução (é resolvida para caminho absoluto).

    Returns:
        Path: Caminho absoluto da pasta aberta.

    Raises:
        ErroAberturaPasta: Se a pasta não puder ser criada ou nenhum comando
            nativo estiver disponível para abri-la.
    """
    caminho = pasta.expanduser()
    try:
        caminho.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErroAberturaPasta(
            f"Não foi possível criar a pasta '{caminho}': {exc}"
        ) from exc

    absoluto = caminho.resolve()
    try:
        if sys.platform == "win32":
            iniciar_arquivo = getattr(os, "startfile", None)
            if iniciar_arquivo is not None:
                iniciar_arquivo(str(absoluto))
            else:
                subprocess.Popen(
                    ["explorer", str(absoluto)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        elif sys.platform == "darwin":
            subprocess.Popen(
                ["open", str(absoluto)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            subprocess.Popen(
                ["xdg-open", str(absoluto)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except (OSError, AttributeError) as exc:
        raise ErroAberturaPasta(
            f"Não foi possível abrir a pasta '{absoluto}': {exc}"
        ) from exc

    return absoluto
