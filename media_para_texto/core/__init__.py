"""
Camada de chamadas de sistema do projeto (subprocess seguro).

Único ponto do programa que cria processos externos: FFmpeg, ffprobe, yt-dlp e
whisper.cpp. Reúne execução síncrona/assíncrona, leitura de saída em UTF-8 em
tempo real, exceções personalizadas e utilitários de caminhos multiplataforma.

Fachada do domínio: importe sempre a partir daqui
(ex.: `from media_para_texto.core import executar_ffmpeg`).
"""

from __future__ import annotations

from media_para_texto.core.caminhos import (
    ErroCaminho,
    caminho_para_argumento,
    localizar_executavel,
    preparar_diretorio,
    resolver_caminho,
)
from media_para_texto.core.excecoes import (
    ErroComando,
    ErroComandoFalhou,
    ErroComandoInvalido,
    ErroExecutavelNaoEncontrado,
    ErroTempoEsgotado,
)
from media_para_texto.core.executaveis import (
    FFMPEG,
    FFPROBE,
    YTDLP,
    executar_ffmpeg,
    executar_ffprobe,
    executar_ytdlp,
)
from media_para_texto.core.processos import (
    CODIFICACAO_SAIDA,
    ResultadoComando,
    executar_comando,
    executar_comando_async,
)

__all__ = [
    "CODIFICACAO_SAIDA",
    "FFMPEG",
    "FFPROBE",
    "YTDLP",
    "ErroCaminho",
    "ErroComando",
    "ErroComandoFalhou",
    "ErroComandoInvalido",
    "ErroExecutavelNaoEncontrado",
    "ErroTempoEsgotado",
    "ResultadoComando",
    "caminho_para_argumento",
    "executar_comando",
    "executar_comando_async",
    "executar_ffmpeg",
    "executar_ffprobe",
    "executar_ytdlp",
    "localizar_executavel",
    "preparar_diretorio",
    "resolver_caminho",
]
