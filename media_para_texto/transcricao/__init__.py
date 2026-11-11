"""
Subsistema de transcrição (Speech-to-Text) plugável.

Fachada do domínio: contratos (base), fábrica de motores (fabrica) e as
implementações concretas (motor_faster_whisper, motor_whisper_cpp).
Importe sempre a partir daqui
(ex.: `from media_para_texto.transcricao import criar_motor`).
"""

from __future__ import annotations

from media_para_texto.transcricao.base import (
    ErroMotor,
    MotorTranscricao,
    OpcoesMotor,
    ResultadoTranscricao,
    Segmento,
)
from media_para_texto.transcricao.fabrica import criar_motor
from media_para_texto.transcricao.motor_faster_whisper import MotorFasterWhisper
from media_para_texto.transcricao.motor_whisper_cpp import MotorWhisperCpp

__all__ = [
    "ErroMotor",
    "MotorFasterWhisper",
    "MotorTranscricao",
    "MotorWhisperCpp",
    "OpcoesMotor",
    "ResultadoTranscricao",
    "Segmento",
    "criar_motor",
]
