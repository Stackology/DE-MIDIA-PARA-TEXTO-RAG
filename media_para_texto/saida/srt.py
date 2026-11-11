"""
Geração de legendas SRT.

Compõe o conteúdo do arquivo .srt (uma entrada por segmento transcrito)
no padrão amplamente suportado por tocadores e editores de vídeo.
"""

from __future__ import annotations

from media_para_texto.saida.timestamps import formatar_timestamp_srt
from media_para_texto.transcricao.base import Segmento


def gerar_srt(segmentos: list[Segmento]) -> str:
    """
    Compõe o conteúdo do arquivo de legendas SRT a partir dos segmentos.

    Args:
        segmentos (list[Segmento]): Segmentos transcritos (um por entrada de legenda).

    Returns:
        str: Conteúdo SRT em UTF-8 (vazio quando não houver segmentos).
    """
    entradas: list[str] = []
    for indice, segmento in enumerate(segmentos, start=1):
        tempo = (
            f"{formatar_timestamp_srt(segmento.inicio)} --> "
            f"{formatar_timestamp_srt(segmento.fim)}"
        )
        entradas.append(f"{indice}\n{tempo}\n{segmento.texto}")

    # Entradas separadas por linha em branco; arquivo finalizado com quebra de linha.
    return "\n\n".join(entradas) + "\n" if entradas else ""
