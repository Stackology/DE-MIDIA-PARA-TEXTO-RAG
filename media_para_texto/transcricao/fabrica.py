"""
Fábrica de motores de transcrição (Speech-to-Text).

Decide, a partir das opções do usuário e do hardware detectado, qual motor
instanciar (faster-whisper ou whisper.cpp), o dispositivo (CUDA/CPU), o
modelo e a precisão de cálculo. Novos motores são registrados aqui e nos
contratos de transcricao.base.
"""

from __future__ import annotations

from pathlib import Path

from media_para_texto.hardware import AmbienteHardware, detectar_ambiente
from media_para_texto.transcricao.base import (
    ErroMotor,
    MotorTranscricao,
    OpcoesMotor,
)
from media_para_texto.transcricao.motor_faster_whisper import MotorFasterWhisper
from media_para_texto.transcricao.motor_whisper_cpp import MotorWhisperCpp

_ALIASES_MOTOR = {
    "auto": "auto",
    "faster-whisper": "faster-whisper",
    "faster_whisper": "faster-whisper",
    "fasterwhisper": "faster-whisper",
    "whisper.cpp": "whisper.cpp",
    "whispercpp": "whisper.cpp",
    "whisper-cpp": "whisper.cpp",
    "whisper_cpp": "whisper.cpp",
}


def _resolver_motor(nome: str) -> str:
    """
    Normaliza o identificador do motor, aceitando variações de escrita.

    Args:
        nome (str): Valor informado pelo usuário.

    Returns:
        str: Identificador canônico ("auto", "faster-whisper" ou "whisper.cpp").

    Raises:
        ErroMotor: Se o identificador não for reconhecido.
    """
    canonico = _ALIASES_MOTOR.get(nome.strip().lower())
    if not canonico:
        raise ErroMotor(
            f"Motor desconhecido: '{nome}'. Valores aceitos: auto, faster-whisper, whisper.cpp."
        )
    return canonico


def _resolver_modelo_faster_whisper(
    opcoes: OpcoesMotor, ambiente: AmbienteHardware
) -> str:
    """
    Resolve o modelo do faster-whisper a partir das opções e do hardware.

    Args:
        opcoes (OpcoesMotor): Opções do usuário (modelo pode ser None, nome ou caminho).
        ambiente (AmbienteHardware): Ambiente detectado (fornece o modelo recomendado).

    Returns:
        str: Nome do tamanho do modelo ou caminho local de modelo convertido.
    """
    if not opcoes.modelo:
        return ambiente.modelo_recomendado

    caminho = Path(opcoes.modelo).expanduser()
    if caminho.exists():
        # Caminho local: modelo já convertido/baixado pelo usuário (uso offline).
        return str(caminho)
    # Nome de tamanho ("tiny", "base", ...): o faster-whisper baixa e converte
    # automaticamente no primeiro uso e depois reutiliza o cache local.
    return opcoes.modelo


def criar_motor(
    opcoes: OpcoesMotor,
    ambiente: AmbienteHardware | None = None,
) -> MotorTranscricao:
    """
    Instancia o motor de transcrição conforme opções do usuário e hardware.

    Regras de resolução:
        motor: "auto" usa o melhor motor instalado (faster-whisper preferido);
        dispositivo: "auto" segue o hardware (CUDA quando utilizável);
        modelo: None aplica o recomendado ao hardware (GPU: small/medium em
            float16; CPU: tiny/base em int8); caminho existente é tratado como
            modelo local;
        tipo_computacao: None aplica float16 em CUDA e int8 em CPU;
        permitir_download_modelo: False (padrão) exige o modelo no cache local;
            True autoriza o faster-whisper a baixá-lo do Hugging Face.

    Args:
        opcoes (OpcoesMotor): Configurações solicitadas pelo usuário.
        ambiente (AmbienteHardware | None): Ambiente pré-detectado (evita
            reexecutar a inspeção quando o chamador já a possui). None detecta agora.

    Returns:
        MotorTranscricao: Motor pronto para transcrever arquivos WAV.

    Raises:
        ErroMotor: Se algum parâmetro for inválido, o motor não estiver
            instalado ou o modelo não puder ser carregado.
    """
    if ambiente is None:
        ambiente = detectar_ambiente()

    motor = _resolver_motor(opcoes.motor)
    if motor == "auto":
        motor = ambiente.motor

    dispositivo = opcoes.dispositivo.strip().lower()
    if dispositivo not in ("auto", "cuda", "cpu"):
        raise ErroMotor(
            f"Dispositivo desconhecido: '{opcoes.dispositivo}'. Use auto, cuda ou cpu."
        )
    if dispositivo == "auto":
        dispositivo = ambiente.dispositivo

    if motor == "faster-whisper":
        modelo = _resolver_modelo_faster_whisper(opcoes, ambiente)
        tipo_computacao = opcoes.tipo_computacao or (
            "float16" if dispositivo == "cuda" else "int8"
        )
        return MotorFasterWhisper(
            modelo=modelo,
            dispositivo=dispositivo,
            tipo_computacao=tipo_computacao,
            idioma=opcoes.idioma,
            tarefa=opcoes.tarefa,
            threads=opcoes.threads,
            permitir_download_modelo=opcoes.permitir_download_modelo,
        )

    # whisper.cpp exige caminho explícito de modelo GGML (sem download automático).
    if not opcoes.modelo:
        raise ErroMotor(
            "O motor whisper.cpp exige um modelo GGML local. Informe com --modelo "
            "o caminho do arquivo (ex.: ~/modelos/ggml-base.bin). Baixe em "
            "https://huggingface.co/ggerganov/whisper.cpp"
        )

    # O whisper.cpp decide internamente o uso de GPU conforme a compilação;
    # a estratégia padrão assume binário compilado para CPU (fallback leve).
    threads = opcoes.threads or min(8, ambiente.nucleos_cpu)
    return MotorWhisperCpp(
        caminho_modelo=opcoes.modelo,
        caminho_binario=opcoes.caminho_whispercpp,
        idioma=opcoes.idioma,
        tarefa=opcoes.tarefa,
        threads=threads,
    )
