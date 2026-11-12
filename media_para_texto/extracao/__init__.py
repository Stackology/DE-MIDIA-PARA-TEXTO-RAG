"""
Domínio de extração e inspeção de mídias.

Reúne as responsabilidades do domínio, cada uma em seu módulo:
    - descoberta: varredura de pastas e validação de extensões;
    - audio:     extração de áudio padronizado (WAV mono 16 kHz) via FFmpeg;
    - gif:       conversão de vídeo em GIF animado otimizado via FFmpeg;
    - inspecao:  medição de propriedades (duração, fluxo de vídeo) via ffprobe.

Fachada do domínio: importe sempre a partir daqui
(ex.: `from media_para_texto.extracao import extrair_audio`).
"""

from __future__ import annotations

from media_para_texto.extracao.audio import ErroExtracao, extrair_audio
from media_para_texto.extracao.descoberta import (
    EXTENSOES_SUPORTADAS,
    descobrir_midias,
    e_midia_suportada,
)
from media_para_texto.extracao.gif import (
    LARGURA_PADRAO,
    ErroConversaoGif,
    converter_para_gif,
)
from media_para_texto.extracao.inspecao import obter_duracao, tem_fluxo_video

__all__ = [
    "EXTENSOES_SUPORTADAS",
    "LARGURA_PADRAO",
    "ErroConversaoGif",
    "ErroExtracao",
    "converter_para_gif",
    "descobrir_midias",
    "e_midia_suportada",
    "extrair_audio",
    "obter_duracao",
    "tem_fluxo_video",
]
