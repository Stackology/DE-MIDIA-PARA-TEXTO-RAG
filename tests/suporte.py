"""
Fixtures compartilhadas da suíte de testes.

Gera mídias reais (WAV e MP4) via filtros lavfi do próprio FFmpeg, mantendo
os testes herméticos: nenhum binário externo é necessário no repositório.
Importado pelos testes dos domínios que precisam de mídia de verdade.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

FFMPEG_DISPONIVEL = shutil.which("ffmpeg") is not None


def gerar_wav_teste(caminho: Path, duracao_segundos: float = 1.0) -> None:
    """
    Gera um WAV mono 16 kHz com tom senoidal para os testes.

    Args:
        caminho (Path): Caminho do WAV a criar.
        duracao_segundos (float): Duração do tom. Padrão 1.0.
    """
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"sine=frequency=440:duration={duracao_segundos}",
            "-ar", "16000",
            "-ac", "1",
            "-c:a", "pcm_s16le",
            str(caminho),
        ],
        check=True,
    )


def gerar_video_teste(caminho: Path, duracao_segundos: float = 3.0) -> None:
    """
    Gera um MP4 de teste (imagem azul + tom senoidal) com faixa de áudio.

    Args:
        caminho (Path): Caminho do vídeo a criar (extensão .mp4).
        duracao_segundos (float): Duração em segundos. Padrão 3.
    """
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"color=c=blue:s=320x240:d={duracao_segundos}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duracao_segundos}",
            "-shortest",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-c:a", "aac",
            str(caminho),
        ],
        check=True,
    )
