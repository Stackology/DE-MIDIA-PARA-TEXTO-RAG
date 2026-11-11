"""
Detecção e inspeção de hardware para seleção automática de motor e modelo.

Responsável por identificar a presença de GPU NVIDIA com suporte CUDA utilizável
(via CTranslate2, a biblioteca que sustenta o faster-whisper) e caracterizar a CPU,
decidindo de forma determinística a configuração recomendada de transcrição.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass

# Limiar de VRAM (em MB) acima do qual o modelo "medium" é seguro na GPU.
# "medium" em float16 consome aproximadamente 3 GB; o limiar deixa folga para
# o beam search e para outros processos que possam ocupar a GPU.
LIMIAR_VRAM_MEDIUM_MB = 8192

# Número mínimo de núcleos lógicos para considerar o modelo "base" viável em CPU.
# Abaixo disso (netbooks, SoCs antigos), usa-se "tiny" para manter a execução fluida.
NUCLEOS_MINIMOS_MODELO_BASE = 4


@dataclass(frozen=True)
class AmbienteHardware:
    """
    Fotografia do hardware e da configuração de transcrição recomendada.

    Atributos:
        dispositivo (str): Dispositivo de execução recomendado ("cuda" ou "cpu").
        motor (str): Motor STT recomendado ("faster-whisper" ou "whisper.cpp").
        modelo_recomendado (str): Tamanho de modelo recomendado ("medium", "small", "base" ou "tiny").
        tipo_computacao (str): Precisão de cálculo recomendada ("float16" em GPU, "int8" em CPU).
        nucleos_cpu (int): Quantidade de núcleos lógicos da CPU.
        gpus (tuple[tuple[str, int], ...]): GPUs NVIDIA (nome, VRAM em MB).
        nome_gpu (str | None): Nome da primeira GPU (dispositivo cuda:0 típico), se houver.
        vram_total_mb (int | None): Maior VRAM do sistema (em MB), que orienta a escolha do modelo.
        cuda_utilizavel (bool): True se o CTranslate2 consegue executar em CUDA agora.
        gpu_fisica_detectada (bool): True se há GPU NVIDIA fisicamente presente (driver visível).
    """

    dispositivo: str
    motor: str
    modelo_recomendado: str
    tipo_computacao: str
    nucleos_cpu: int
    gpus: tuple[tuple[str, int], ...]
    nome_gpu: str | None
    vram_total_mb: int | None
    cuda_utilizavel: bool
    gpu_fisica_detectada: bool


def _consultar_nvidia_smi() -> list[tuple[str, int]]:
    """
    Consulta o utilitário nvidia-smi para listar GPUs NVIDIA e suas VRAMs.

    Returns:
        list[tuple[str, int]]: Lista de pares (nome da GPU, VRAM total em MB).
            Lista vazia quando o utilitário não existir ou falhar (ex.: sem driver NVIDIA).
    """
    comando = [
        "nvidia-smi",
        "--query-gpu=name,memory.total",
        "--format=csv,noheader,nounits",
    ]
    try:
        resultado = subprocess.run(
            comando,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return []

    if resultado.returncode != 0:
        return []

    gpus: list[tuple[str, int]] = []
    for linha in resultado.stdout.strip().splitlines():
        partes = [p.strip() for p in linha.split(",")]
        if len(partes) != 2:
            continue
        nome, vram_txt = partes
        try:
            gpus.append((nome, int(vram_txt)))
        except ValueError:
            continue
    return gpus


def _contar_dispositivos_cuda() -> int:
    """
    Conta os dispositivos CUDA utilizáveis pelo CTranslate2 (backend do faster-whisper).

    Esta é a verificação autoritativa: uma GPU pode existir fisicamente, mas se a
    biblioteca instalada não tiver suporte CUDA compilado, a transcrição em GPU
    falharia em tempo de execução.

    Returns:
        int: Número de dispositivos CUDA utilizáveis (0 se indisponível ou não instalado).
    """
    try:
        import ctranslate2  # Import tardio: só é exigido ao usar faster-whisper.
    except Exception:
        return 0
    try:
        return int(ctranslate2.get_cuda_device_count())
    except Exception:
        return 0


def _motor_disponivel(nome: str) -> bool:
    """
    Verifica se um motor de transcrição está instalado no ambiente.

    Args:
        nome (str): Identificador do motor ("faster-whisper" ou "whisper.cpp").

    Returns:
        bool: True se o motor puder ser instanciado neste ambiente.
    """
    if nome == "faster-whisper":
        # find_spec verifica a presença sem executar o módulo (sem efeitos colaterais).
        import importlib.util

        return importlib.util.find_spec("faster_whisper") is not None
    if nome == "whisper.cpp":
        from media_para_texto.transcricao.motor_whisper_cpp import (
            localizar_binario_whisper_cpp,
        )

        return localizar_binario_whisper_cpp() is not None
    return False


def detectar_ambiente() -> AmbienteHardware:
    """
    Executa a inspeção completa do hardware e deriva a configuração recomendada.

    Estratégia de decisão (determinística):
        1. CUDA utilizável (CTranslate2 enxerga a GPU) -> dispositivo "cuda",
           modelo "medium" quando a maior VRAM >= 8 GB (ex.: RTX 3060 de 12 GB),
           senão "small"; precisão "float16".
        2. Sem CUDA utilizável -> dispositivo "cpu", modelo "base" quando a CPU
           tiver >= 4 núcleos, senão "tiny"; precisão "int8" (quantização leve).

    Returns:
        AmbienteHardware: Ambiente detectado com motor, modelo e precisão recomendados.
    """
    nucleos_cpu = os.cpu_count() or 1
    gpus = tuple(_consultar_nvidia_smi())
    nome_gpu = gpus[0][0] if gpus else None
    vram_total_mb = max((vram for _, vram in gpus), default=None)
    gpu_fisica_detectada = bool(gpus)
    cuda_utilizavel = _contar_dispositivos_cuda() > 0

    if cuda_utilizavel:
        dispositivo = "cuda"
        tipo_computacao = "float16"
        # Modelos maiores são mais precisos, mas consomem mais VRAM: a escolha
        # considera a GPU com mais memória disponível no sistema.
        if vram_total_mb is not None and vram_total_mb >= LIMIAR_VRAM_MEDIUM_MB:
            modelo_recomendado = "medium"
        else:
            modelo_recomendado = "small"
    else:
        dispositivo = "cpu"
        tipo_computacao = "int8"
        modelo_recomendado = "base" if nucleos_cpu >= NUCLEOS_MINIMOS_MODELO_BASE else "tiny"

    # Preferência de motor: faster-whisper quando instalado (pip), senão whisper.cpp.
    motor = "faster-whisper" if _motor_disponivel("faster-whisper") else "whisper.cpp"

    return AmbienteHardware(
        dispositivo=dispositivo,
        motor=motor,
        modelo_recomendado=modelo_recomendado,
        tipo_computacao=tipo_computacao,
        nucleos_cpu=nucleos_cpu,
        gpus=gpus,
        nome_gpu=nome_gpu,
        vram_total_mb=vram_total_mb,
        cuda_utilizavel=cuda_utilizavel,
        gpu_fisica_detectada=gpu_fisica_detectada,
    )
