"""
Extração de áudio via FFmpeg.

Converte contêineres de vídeo/áudio (mp4, mkv, mp3, wav, etc.) em arquivos
WAV padronizados para STT. O FFmpeg é executado via subprocess com argumentos
determinísticos, sem leitores específicos por extensão.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from media_para_texto.utils import truncar_texto


class ErroExtracao(RuntimeError):
    """Erro de extração de áudio (arquivo ilegível, sem fluxo de áudio, FFmpeg ausente)."""


def extrair_audio(
    caminho_entrada: Path,
    caminho_saida: Path,
    verbose: bool = False,
) -> None:
    """
    Executa o FFmpeg para isolar e padronizar o áudio da mídia de entrada.

    Args do FFmpeg (por que cada um existe):
        -nostdin      -> impede que o FFmpeg consuma o stdin do processo pai;
        -vn           -> descarta fluxos de vídeo (interessa apenas o áudio);
        -map 0:a:0    -> seleciona explicitamente o primeiro fluxo de áudio
                         (determinístico em arquivos com múltiplas trilhas);
        -ar 16000     -> 16 kHz, taxa esperada pelos modelos Whisper;
        -ac 1         -> mono, misturando canais estéreo/5.1 em um único canal;
        -c:a pcm_s16le-> PCM de 16 bits little-endian, decodificação sem perdas.

    Args:
        caminho_entrada (Path): Caminho para o arquivo de vídeo/áudio original.
        caminho_saida (Path): Caminho onde o áudio WAV mono 16 kHz será salvo.
        verbose (bool): Se True, encaminha o stderr do FFmpeg ao terminal (depuração).

    Raises:
        ErroExtracao: Se o executável FFmpeg não for encontrado ou a conversão falhar.
    """
    comando = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(caminho_entrada),
        "-vn",
        "-map", "0:a:0",
        "-ar", "16000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        str(caminho_saida),
    ]

    try:
        if verbose:
            # Modo depuração: mostra mensagens do FFmpeg no terminal em tempo real.
            resultado = subprocess.run(comando, check=False, stderr=None)
            stderr_texto = ""
        else:
            resultado = subprocess.run(
                comando,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            stderr_texto = resultado.stderr or ""
    except FileNotFoundError as exc:
        raise ErroExtracao(
            "Executável 'ffmpeg' não encontrado. Instale-o (ex.: 'sudo apt install ffmpeg') "
            "e certifique-se de que está no PATH."
        ) from exc

    if resultado.returncode != 0:
        detalhe = truncar_texto(stderr_texto) or "sem detalhes (execute com --verbose)"
        raise ErroExtracao(
            f"Falha ao extrair áudio de '{caminho_entrada.name}': {detalhe}"
        )
