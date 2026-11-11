"""
Relatório de diagnóstico da CLI (--diagnostico).

Inspeção de hardware e ferramentas externas (FFmpeg, ffprobe, whisper.cpp,
yt-dlp) exibida no terminal, sem executar transcrição alguma.
"""

from __future__ import annotations

import shutil
import subprocess

from media_para_texto.download import versao_ytdlp
from media_para_texto.hardware import AmbienteHardware


def versao_ffmpeg() -> str | None:
    """
    Obtém a versão do FFmpeg instalado.

    Returns:
        str | None: Primeira linha do 'ffmpeg -version' (ex.: "ffmpeg version 6.1.1")
            ou None quando não disponível.
    """
    try:
        resultado = subprocess.run(
            ["ffmpeg", "-version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if resultado.returncode != 0:
        return None
    primeira_linha = resultado.stdout.strip().splitlines()[0] if resultado.stdout else ""
    return primeira_linha or None


def imprimir_diagnostico(ambiente: AmbienteHardware) -> None:
    """
    Imprime o relatório de inspeção de hardware e ferramentas.

    Args:
        ambiente (AmbienteHardware): Ambiente detectado a exibir.
    """
    print("=== DIAGNÓSTICO DE HARDWARE ===")
    print(f"CPU: {ambiente.nucleos_cpu} núcleos lógicos")
    if ambiente.gpu_fisica_detectada:
        for nome, vram in ambiente.gpus:
            print(f"GPU NVIDIA: {nome} ({vram} MB de VRAM)")
        if ambiente.cuda_utilizavel:
            print("CUDA utilizável pelo CTranslate2: sim")
        else:
            print(
                "CUDA utilizável pelo CTranslate2: NÃO "
                "(GPU presente, mas sem suporte utilizável; a transcrição usará CPU)"
            )
        print(
            "Nota: a escolha do modelo considera a maior VRAM disponível "
            f"({ambiente.vram_total_mb} MB); use CUDA_VISIBLE_DEVICES para fixar a GPU."
        )
    else:
        print("GPU NVIDIA: não detectada (transcrição em CPU)")
    print(f"Motor selecionado: {ambiente.motor}")
    print(
        f"Dispositivo: {ambiente.dispositivo} | Modelo recomendado: "
        f"{ambiente.modelo_recomendado} | Precisão: {ambiente.tipo_computacao}"
    )
    print("Ferramentas externas:")
    ffmpeg = versao_ffmpeg()
    print(f"  ffmpeg: {ffmpeg or 'NÃO ENCONTRADO (instale-o antes de usar)'}")
    print(f"  ffprobe: {'ok' if shutil.which('ffprobe') else 'NÃO ENCONTRADO'}")
    from media_para_texto.transcricao.motor_whisper_cpp import (
        localizar_binario_whisper_cpp,
    )

    whispercpp = localizar_binario_whisper_cpp()
    print(f"  whisper.cpp: {whispercpp or 'não encontrado (motor opcional)'}")
    # A versão do yt-dlp é consultada via download.py — único ponto que
    # conhece a biblioteca (nenhum import direto de yt_dlp aqui).
    versao_ytdlp_ = versao_ytdlp()
    print(f"  yt-dlp: {versao_ytdlp_ or 'NÃO ENCONTRADO (pip install yt-dlp)'}")
