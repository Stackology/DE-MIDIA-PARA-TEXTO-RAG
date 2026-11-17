"""
Motor de transcrição baseado em faster-whisper (CTranslate2).

Executa em GPU NVIDIA (CUDA, precisão float16) ou em CPU (quantização int8),
sendo o motor primário do sistema. O import da biblioteca é tardio para que o
resto do pacote funcione mesmo sem ela instalada (ex.: uso do whisper.cpp).
"""

from __future__ import annotations

import ctypes
import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from media_para_texto.transcricao.base import (
    ErroMotor,
    MotorTranscricao,
    ResultadoTranscricao,
    Segmento,
)
from media_para_texto.utils import truncar_texto

if TYPE_CHECKING:
    # Import apenas para verificação de tipos: o numpy é dependência do
    # próprio faster-whisper e só é carregado em tempo de execução.
    import numpy as np

# Tarefas aceitas pelo faster-whisper (API em inglês).
_TAREFAS = {"transcrever": "transcribe", "traduzir": "translate"}

#: Amostras lidas por bloco no WAV (262.144 = ~16 s a 16 kHz, ~1 MB float32).
_TAMANHO_BLOCO_AMOSTRAS = 1 << 18
#: Teto de amostras do array float32 (~2 GiB, ou ~9,3 h a 16 kHz). Acima disso
#: o processo arrisca estourar a RAM de notebooks; o usuário deve dividir o áudio.
_LIMITE_AMOSTRAS_WAV = (2 * 1024**3) // 4

# Caminhos padrão de instalação do CUDA no Linux, procurados quando a biblioteca
# de execução não está visível ao carregador dinâmico do sistema.
_CAMINHOS_PADRAO_CUDA = (
    Path("/usr/lib/x86_64-linux-gnu"),
    Path("/usr/lib64"),
    Path("/usr/lib"),
    Path("/usr/local/cuda/lib64"),
    Path("/opt/cuda/lib64"),
    Path("/opt/cuda/targets/x86_64-linux/lib"),
)


def _diretorios_candidatos_cuda() -> list[Path]:
    """
    Reúne, em ordem de prioridade, diretórios onde as bibliotecas CUDA podem estar.

    Ordem: pacotes pip nvidia-* do ambiente Python atual (portáteis, sem
    instalar nada no sistema), caminhos da variável LD_LIBRARY_PATH e por fim
    os diretórios padrão de instalação do CUDA.

    Returns:
        list[Path]: Diretórios existentes a inspecionar.
    """
    diretorios: list[Path] = []

    # Pacotes pip "nvidia-*": o pip instala as libs dentro do próprio ambiente
    # virtual, mas o carregador dinâmico não as enxerga sem LD_LIBRARY_PATH.
    try:
        import nvidia

        diretorios.extend(sorted(Path(nvidia.__path__[0]).glob("*/lib")))
    except Exception:
        pass

    for caminho in os.environ.get("LD_LIBRARY_PATH", "").split(os.pathsep):
        if caminho:
            diretorios.append(Path(caminho))

    diretorios.extend(_CAMINHOS_PADRAO_CUDA)
    return [d for d in diretorios if d.is_dir()]


def pre_carregar_bibliotecas_cuda() -> None:
    """
    Torna as bibliotecas de execução CUDA visíveis ao CTranslate2 no processo.

    Por quê: o CTranslate2 carrega "libcublas.so.12" via dlopen em tempo de
    execução. Em máquinas com apenas o driver NVIDIA (sem toolkit), a biblioteca
    não existe no sistema; quando o usuário instala os pacotes pip
    "nvidia-cublas-cu12", as libs ficam dentro do ambiente Python e fora do
    caminho de busca do carregador. O pré-carregamento com ctypes as registra
    no processo (escopo global), permitindo que o dlopen posterior as encontre.

    Raises:
        ErroMotor: Se nenhuma libcublas.so.12 utilizável for localizada.
    """
    nome_biblioteca = "libcublas.so.12"

    # 1) Tentativa direta: a biblioteca já está visível (toolkit no sistema).
    try:
        ctypes.CDLL(nome_biblioteca, mode=ctypes.RTLD_GLOBAL)
        return
    except OSError:
        pass

    # 2) Varredura dos diretórios candidatos e pré-carregamento explícito.
    for diretorio in _diretorios_candidatos_cuda():
        candidato = diretorio / nome_biblioteca
        if not candidato.is_file():
            continue
        try:
            ctypes.CDLL(str(candidato), mode=ctypes.RTLD_GLOBAL)
            return
        except OSError:
            continue

    raise ErroMotor(
        "Biblioteca de execução CUDA 'libcublas.so.12' não encontrada.\n"
        "Soluções possíveis:\n"
        "  1. Instale o pacote pip no ambiente: pip install nvidia-cublas-cu12\n"
        "  2. Ou instale o CUDA Toolkit no sistema\n"
        "  3. Ou rode em CPU: --dispositivo cpu"
    )


def ler_wav_mono_16k(caminho_wav: Path) -> np.ndarray:
    """
    Lê um WAV PCM 16 bits mono 16 kHz como array float32 [-1, 1] (padrão Whisper).

    Por que não usar o decodificador interno do faster-whisper (PyAV): quebras de
    compatibilidade entre versões do PyAV já impediram a execução (ex.: av 19
    removeu o argumento usado pelo faster-whisper). Como o contrato do pipeline
    garante WAV pcm_s16le/mono/16 kHz produzido pelo FFmpeg, a leitura com o
    módulo 'wave' da biblioteca padrão é suficiente, determinística e sem
    dependências extras de decodificação.

    Args:
        caminho_wav (Path): WAV normalizado (mono, 16 kHz, 16 bits little-endian).

    Returns:
        np.ndarray: Amostras float32 no intervalo [-1, 1].

    Raises:
        ErroMotor: Se o arquivo não estiver no padrão exigido, for ilegível,
            estiver truncado ou exceder o teto de ~9,3 h de áudio (array
            float32 de ~2 GiB).
    """
    import wave

    import numpy as np

    try:
        with wave.open(str(caminho_wav), "rb") as arquivo_wav:
            canais = arquivo_wav.getnchannels()
            largura_amostra = arquivo_wav.getsampwidth()
            taxa = arquivo_wav.getframerate()
            total_amostras = arquivo_wav.getnframes()

            if canais != 1 or largura_amostra != 2 or taxa != 16000:
                raise ErroMotor(
                    f"WAV fora do padrão exigido (esperado mono/16 kHz/16 bits; "
                    f"encontrado {canais} canal(is), {largura_amostra * 8} bits, "
                    f"{taxa} Hz): '{caminho_wav.name}'."
                )
            if total_amostras > _LIMITE_AMOSTRAS_WAV:
                raise ErroMotor(
                    f"WAV longo demais para transcrição em memória: "
                    f"'{caminho_wav.name}' tem {total_amostras / taxa / 3600:.1f} h "
                    f"(limite ~{_LIMITE_AMOSTRAS_WAV / taxa / 3600:.1f} h a 16 kHz). "
                    "Divida o áudio em partes menores."
                )

            # Array final pré-alocado: o arquivo inteiro NUNCA vira uma cópia
            # intermediária de bytes/int16. Cada bloco é convertido no lugar.
            amostras = np.empty(total_amostras, dtype=np.float32)
            lidas = 0
            while lidas < total_amostras:
                restantes = total_amostras - lidas
                bloco = arquivo_wav.readframes(
                    min(_TAMANHO_BLOCO_AMOSTRAS, restantes)
                )
                if not bloco:
                    break
                quantidade = len(bloco) // 2
                destino = amostras[lidas : lidas + quantidade]
                destino[:] = np.frombuffer(bloco, dtype="<i2")
                destino /= 32768.0
                lidas += quantidade
    except ErroMotor:
        raise
    except (wave.Error, EOFError, OSError) as exc:
        raise ErroMotor(f"WAV ilegível: '{caminho_wav.name}' ({exc})") from exc

    if lidas != total_amostras:
        raise ErroMotor(
            f"WAV truncado: '{caminho_wav.name}' declara {total_amostras} "
            f"amostras, mas apenas {lidas} puderam ser lidas."
        )

    return amostras


def _exigir_modelo_em_cache(modelo: str) -> None:
    """
    Garante que o modelo esteja disponível localmente, sem acessar a rede.

    O faster-whisper baixa modelos do Hugging Face automaticamente quando o
    nome não está no cache. Este projeto adota Zero Trust: download só acontece
    com opt-in explícito (``--baixar-modelo`` ou caixa no painel avançado).
    A checagem usa ``download_model(..., local_files_only=True)``, que consulta
    apenas o cache local e nunca abre conexão.

    Args:
        modelo (str): Nome do tamanho ("tiny" a "large-v3") ou caminho local.

    Raises:
        ErroMotor: Se o modelo não estiver no cache local, com instruções para
            autorizar o download ou informar um caminho manual.
    """
    # Caminho local já convertido: nada a baixar (o carregador valida depois).
    if Path(modelo).expanduser().is_dir():
        return

    try:
        from faster_whisper.utils import download_model
    except ImportError as exc:  # pragma: no cover - importado antes na classe
        raise ErroMotor(
            "Biblioteca 'faster-whisper' não instalada. Instale com:\n"
            "    pip install faster-whisper"
        ) from exc

    try:
        download_model(modelo, local_files_only=True)
    except Exception as exc:
        raise ErroMotor(
            f"O modelo '{modelo}' não está no cache local e o download "
            "automático está desativado (padrão Zero Trust).\n"
            "Para baixá-lo agora:\n"
            "  - CLI: use --baixar-modelo\n"
            "  - GUI: marque 'Permitir download de modelos' no painel avançado\n"
            "Ou baixe manualmente e informe o caminho local em --modelo.\n"
            f"Detalhe: {exc}"
        ) from exc


class MotorFasterWhisper(MotorTranscricao):
    """
    Motor STT via faster-whisper, carregado uma única vez por lote.

    A transcrição usa parâmetros fixos e determinísticos:
        beam_size=5     -> decodificação por feixe (mais estável que greedy);
        vad_filter=True -> filtra silêncios com VAD Silero local, melhorando a
                           segmentação e evitando alucinações em trechos mudos.
    """

    nome = "faster-whisper"

    def __init__(
        self,
        modelo: str,
        dispositivo: str,
        tipo_computacao: str,
        idioma: str | None,
        tarefa: str = "transcrever",
        threads: int | None = None,
        permitir_download_modelo: bool = False,
    ) -> None:
        """
        Carrega o modelo Whisper convertido para CTranslate2.

        Args:
            modelo (str): Nome do tamanho ("tiny" a "large-v3") ou caminho local
                de um modelo já convertido.
            dispositivo (str): "cuda" ou "cpu".
            tipo_computacao (str): Precisão de cálculo ("float16" em GPU, "int8" em CPU).
            idioma (str | None): Código ISO forçado; None detecta automaticamente por arquivo.
            tarefa (str): "transcrever" ou "traduzir" (saída em inglês).
            threads (int | None): Threads de CPU a usar quando dispositivo="cpu".
            permitir_download_modelo (bool): Se True, autoriza o download do
                modelo quando ele não estiver no cache local. Padrão False:
                a execução falha com instruções, sem acesso à rede.

        Raises:
            ErroMotor: Se a biblioteca faster-whisper não estiver instalada, se o
                dispositivo CUDA não estiver disponível, se o modelo não estiver
                no cache local (sem opt-in) ou se não puder ser carregado.
        """
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ErroMotor(
                "Biblioteca 'faster-whisper' não instalada. Instale com:\n"
                "    pip install faster-whisper\n"
                "ou utilize o motor whisper.cpp (--motor whisper.cpp)."
            ) from exc

        # Validação antecipada: falhar aqui evita mensagens crípticas do CTranslate2.
        if dispositivo == "cuda":
            # Torna libcublas localizável ANTES de o CTranslate2 tentar usá-la.
            pre_carregar_bibliotecas_cuda()
            try:
                import ctranslate2

                if ctranslate2.get_cuda_device_count() < 1:
                    raise ErroMotor(
                        "Dispositivo CUDA solicitado, mas o CTranslate2 não encontra "
                        "GPU utilizável. Verifique o driver NVIDIA ou use --dispositivo cpu."
                    )
            except ErroMotor:
                raise
            except Exception as exc:
                raise ErroMotor(f"Falha ao consultar suporte CUDA: {exc}") from exc

        # Zero Trust: sem opt-in, o modelo precisa já estar no cache local.
        if not permitir_download_modelo:
            _exigir_modelo_em_cache(modelo)

        # Em CPU, limitar threads evita sobrecarga de contexto em máquinas modestas.
        argumentos_extra: dict[str, int] = {}
        if dispositivo == "cpu" and threads:
            argumentos_extra["cpu_threads"] = threads

        try:
            self._modelo_whisper = WhisperModel(
                modelo,
                device=dispositivo,
                compute_type=tipo_computacao,
                local_files_only=not permitir_download_modelo,
                **argumentos_extra,
            )
        except Exception as exc:
            raise ErroMotor(
                f"Falha ao carregar o modelo '{modelo}' (dispositivo={dispositivo}, "
                f"precisão={tipo_computacao}): {exc}"
            ) from exc

        self.modelo = modelo
        self.dispositivo = dispositivo
        self.tarefa = tarefa
        self._idioma = idioma
        self._tarefa = _TAREFAS.get(tarefa, "transcribe")
        self._permitir_download_modelo = permitir_download_modelo

    def transcrever(
        self,
        caminho_wav: Path,
        ao_progresso: Callable[[float], None] | None = None,
    ) -> ResultadoTranscricao:
        """
        Transcreve o WAV com timestamps por segmento.

        O áudio é decodificado localmente (ler_wav_mono_16k) e passado ao motor
        como array de amostras, evitando o decodificador PyAV do faster-whisper.
        O callback de progresso (opcional) é chamado a cada segmento produzido,
        com a fração do áudio já consumida (fim do segmento / duração).

        Args:
            caminho_wav (Path): WAV mono 16 kHz gerado pela extração FFmpeg.
            ao_progresso (Callable[[float], None] | None): Callback opcional de
                progresso (0 a 1). Padrão None (sem notificações).

        Returns:
            ResultadoTranscricao: Segmentos cronológicos, idioma detectado e duração.

        Raises:
            ErroMotor: Se a leitura do áudio ou a inferência falharem.
        """
        try:
            audio = ler_wav_mono_16k(caminho_wav)
            gerador_segmentos, info = self._modelo_whisper.transcribe(
                audio,
                language=self._idioma,
                task=self._tarefa,
                beam_size=5,
                vad_filter=True,
            )
            # O faster-whisper é preguiçoso: os segmentos só são produzidos ao
            # consumir o gerador, por isso a coleta é feita aqui mesmo.
            segmentos: list[Segmento] = []
            duracao = info.duration or 0.0
            for seg in gerador_segmentos:
                if seg.text.strip():
                    segmentos.append(
                        Segmento(inicio=seg.start, fim=seg.end, texto=seg.text.strip())
                    )
                if ao_progresso is not None and duracao > 0:
                    ao_progresso(min(seg.end / duracao, 1.0))
        except Exception as exc:
            raise ErroMotor(
                f"Falha ao transcrever '{caminho_wav.name}': {truncar_texto(str(exc))}"
            ) from exc

        if ao_progresso is not None:
            ao_progresso(1.0)

        return ResultadoTranscricao(
            segmentos=segmentos,
            idioma=info.language,
            confianca_idioma=info.language_probability,
            duracao_audio=info.duration,
        )
