"""
Contratos do subsistema de transcrição (Speech-to-Text).

Define a interface comum que todo motor STT deve implementar, permitindo trocar
faster-whisper por whisper.cpp (ou qualquer motor futuro) sem alterar o pipeline.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Segmento:
    """
    Trecho de fala transcrito com marcações temporais.

    Atributos:
        inicio (float): Início do segmento em segundos.
        fim (float): Fim do segmento em segundos.
        texto (str): Texto transcrito do segmento (já sem espaços das bordas).
    """

    inicio: float
    fim: float
    texto: str


@dataclass
class ResultadoTranscricao:
    """
    Saída completa de uma transcrição.

    Atributos:
        segmentos (list[Segmento]): Segmentos ordenados cronologicamente.
        idioma (str | None): Código ISO do idioma detectado, ou None se o motor
            não conseguiu detectar.
        confianca_idioma (float | None): Probabilidade da detecção (0 a 1), se informada.
        duracao_audio (float | None): Duração do áudio analisado em segundos, se informada.
    """

    segmentos: list[Segmento] = field(default_factory=list)
    idioma: str | None = None
    confianca_idioma: float | None = None
    duracao_audio: float | None = None


@dataclass
class OpcoesMotor:
    """
    Parâmetros de configuração para instanciar um motor de transcrição.

    Atributos:
        motor (str): Motor desejado: "auto", "faster-whisper" ou "whisper.cpp".
        modelo (str | None): Modelo a usar — nome de tamanho ("tiny", "base",
            "small", "medium", "large-v3") para faster-whisper ou caminho de um
            modelo GGML (.bin) para whisper.cpp. None aplica o recomendado ao hardware.
        dispositivo (str): "auto", "cuda" ou "cpu".
        tipo_computacao (str | None): Precisão de cálculo ("float16", "int8", etc.).
            None aplica o padrão do dispositivo.
        idioma (str | None): Código ISO forçado (ex.: "pt"). None detecta automaticamente.
        tarefa (str): "transcrever" (idioma original) ou "traduzir" (saída em inglês).
        threads (int | None): Núcleos de CPU a usar em motores CPU. None usa o padrão.
        caminho_whispercpp (str | None): Caminho explícito do binário do whisper.cpp.
        permitir_download_modelo (bool): Se True, o faster-whisper pode baixar
            o modelo do Hugging Face quando ele não estiver no cache local.
            Padrão False (Zero Trust): nada é baixado implicitamente; o erro
            orienta a usar ``--baixar-modelo``.
    """

    motor: str = "auto"
    modelo: str | None = None
    dispositivo: str = "auto"
    tipo_computacao: str | None = None
    idioma: str | None = None
    tarefa: str = "transcrever"
    threads: int | None = None
    caminho_whispercpp: str | None = None
    permitir_download_modelo: bool = False


class ErroMotor(RuntimeError):
    """Erro de criação ou execução do motor de transcrição (motor ausente, modelo inválido)."""


class MotorTranscricao(ABC):
    """
    Interface base de todo motor de transcrição STT local.

    Contrato: o motor é instanciado uma vez por lote (o modelo é carregado em
    memória/VRAM uma única vez) e chamado por arquivo de áudio WAV.
    """

    #: Nome curto do motor, exibido nos metadados da saída.
    nome: str = "motor"
    #: Modelo efetivamente carregado, exibido nos metadados da saída.
    modelo: str = ""
    #: Dispositivo de execução efetivo ("cuda" ou "cpu").
    dispositivo: str = "cpu"
    #: Tarefa configurada ("transcrever" ou "traduzir"), exibida nos metadados.
    tarefa: str = "transcrever"

    @abstractmethod
    def transcrever(
        self,
        caminho_wav: Path,
        ao_progresso: Callable[[float], None] | None = None,
    ) -> ResultadoTranscricao:
        """
        Transcreve um arquivo WAV mono 16 kHz em segmentos com timestamps.

        Args:
            caminho_wav (Path): Caminho do WAV normalizado gerado pela extração.
            ao_progresso (Callable[[float], None] | None): Callback opcional de
                progresso (fração de 0 a 1 conforme o áudio é consumido). Motores
                que não reportam progresso incremental simplesmente o ignoram.

        Returns:
            ResultadoTranscricao: Segmentos, idioma detectado e duração do áudio.

        Raises:
            ErroMotor: Se a transcrição falhar (áudio ilegível, modelo corrompido).
        """

    def fechar(self) -> None:
        """
        Libera recursos pesados (VRAM/memória) ao encerrar o lote.

        Implementação padrão: nada a liberar (motores gerenciados pelo GC).
        """
        return None
