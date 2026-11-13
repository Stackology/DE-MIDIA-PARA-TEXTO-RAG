"""
Atalhos de execução para as ferramentas externas do projeto.

Os wrappers apenas montam a lista de argumentos com o executável correto e
delegam toda a mecânica de subprocesso para ``executar_comando``. Assim, FFmpeg
e yt-dlp compartilham o mesmo tratamento de UTF-8, códigos de saída e caminhos
multiplataforma.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from collections.abc import Sequence
from typing import Any

from media_para_texto.core.caminhos import localizar_executavel
from media_para_texto.core.excecoes import (
    ErroComandoInvalido,
    ErroExecutavelNaoEncontrado,
)
from media_para_texto.core.processos import ResultadoComando, executar_comando

#: Nomes dos executáveis procurados no PATH.
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"
YTDLP = "yt-dlp"


def _validar_argumentos(
    argumentos: Sequence[str | os.PathLike[str]],
) -> list[str | os.PathLike[str]]:
    """
    Garante que os argumentos da ferramenta formem uma lista, não uma string.

    Args:
        argumentos (Sequence[str | os.PathLike[str]]): Argumentos após o nome
            do executável.

    Returns:
        list[str | os.PathLike[str]]: Lista pronta para concatenação.

    Raises:
        ErroComandoInvalido: Se uma string solta for passada por engano.
    """
    if isinstance(argumentos, (str, bytes, os.PathLike)):
        raise ErroComandoInvalido(
            "Os argumentos devem ser uma lista de itens, não uma string única."
        )
    return list(argumentos)


def executar_ffmpeg(
    argumentos: Sequence[str | os.PathLike[str]],
    **opcoes: Any,
) -> ResultadoComando:
    """
    Executa o FFmpeg com os argumentos informados (sem shell).

    Args:
        argumentos (Sequence[str | os.PathLike[str]]): Argumentos do FFmpeg,
            sem o nome do executável.
        **opcoes: Repassadas a ``executar_comando`` (timeout, cwd, callbacks,
            verbose, verificar etc.); ``descricao`` assume "FFmpeg" por padrão.

    Returns:
        ResultadoComando: Código de saída e saídas completas em UTF-8.

    Raises:
        ErroExecutavelNaoEncontrado: Se o FFmpeg não estiver no PATH.
        ErroComandoFalhou: Se o FFmpeg terminar com código diferente de zero.
        ErroTempoEsgotado: Se o tempo limite for excedido.
    """
    opcoes.setdefault("descricao", "FFmpeg")
    return executar_comando(
        [FFMPEG, *_validar_argumentos(argumentos)],
        **opcoes,
    )


def executar_ffprobe(
    argumentos: Sequence[str | os.PathLike[str]],
    **opcoes: Any,
) -> ResultadoComando:
    """
    Executa o ffprobe com os argumentos informados (sem shell).

    Args:
        argumentos (Sequence[str | os.PathLike[str]]): Argumentos do ffprobe,
            sem o nome do executável.
        **opcoes: Repassadas a ``executar_comando``; ``descricao`` assume
            "ffprobe" por padrão.

    Returns:
        ResultadoComando: Código de saída e saídas completas em UTF-8.

    Raises:
        ErroExecutavelNaoEncontrado: Se o ffprobe não estiver no PATH.
        ErroComandoFalhou: Se o ffprobe terminar com código diferente de zero.
        ErroTempoEsgotado: Se o tempo limite for excedido.
    """
    opcoes.setdefault("descricao", "ffprobe")
    return executar_comando(
        [FFPROBE, *_validar_argumentos(argumentos)],
        **opcoes,
    )


def _comando_ytdlp() -> list[str]:
    """
    Resolve como executar o yt-dlp neste ambiente.

    Ordem de preferência:
        1. binário ``yt-dlp`` no PATH (instalação via pipx/venv);
        2. módulo ``yt_dlp`` no interpretador atual (``python -m yt_dlp``),
           garantindo o mesmo ambiente Python do restante do programa.

    Returns:
        list[str]: Prefixo do comando (executável ou interpretador + módulo).

    Raises:
        ErroExecutavelNaoEncontrado: Se nem o binário nem o módulo existirem.
    """
    caminho = localizar_executavel(YTDLP)
    if caminho:
        return [caminho]

    try:
        modulo_disponivel = importlib.util.find_spec("yt_dlp") is not None
    except (ImportError, AttributeError, ValueError):
        modulo_disponivel = False

    if modulo_disponivel:
        return [sys.executable, "-m", "yt_dlp"]

    raise ErroExecutavelNaoEncontrado(
        YTDLP,
        "yt-dlp não encontrado. Instale com 'pip install yt-dlp' ou garanta "
        "que o executável esteja no PATH.",
    )


def executar_ytdlp(
    argumentos: Sequence[str | os.PathLike[str]],
    **opcoes: Any,
) -> ResultadoComando:
    """
    Executa o yt-dlp (binário ou módulo Python) com os argumentos informados.

    Args:
        argumentos (Sequence[str | os.PathLike[str]]): Argumentos do yt-dlp,
            sem o nome do executável (ex.: ["--version"]).
        **opcoes: Repassadas a ``executar_comando``; ``descricao`` assume
            "yt-dlp" por padrão.

    Returns:
        ResultadoComando: Código de saída e saídas completas em UTF-8.

    Raises:
        ErroExecutavelNaoEncontrado: Se o yt-dlp não estiver disponível.
        ErroComandoFalhou: Se o yt-dlp terminar com código diferente de zero.
        ErroTempoEsgotado: Se o tempo limite for excedido.
    """
    opcoes.setdefault("descricao", "yt-dlp")
    return executar_comando(
        [*_comando_ytdlp(), *_validar_argumentos(argumentos)],
        **opcoes,
    )
