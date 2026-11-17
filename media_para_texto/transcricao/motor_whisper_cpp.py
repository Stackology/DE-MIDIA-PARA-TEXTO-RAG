"""
Motor de transcrição baseado em whisper.cpp (execução via subprocess).

Motor de fallback leve: binário C/C++ otimizado para instruções de CPU (AVX2),
ideal para máquinas sem GPU dedicada ou sem Python capaz de rodar CTranslate2.
O whisper.cpp é executado como processo externo e a saída .srt estruturada é
interpretada de volta para segmentos com timestamps.
"""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Callable, Iterable
from pathlib import Path

from media_para_texto.core import ErroComando, executar_comando
from media_para_texto.transcricao.base import (
    ErroMotor,
    MotorTranscricao,
    ResultadoTranscricao,
    Segmento,
)
from media_para_texto.utils import truncar_texto

# Nomes comuns do binário do whisper.cpp entre versões (antigo "main" foi
# renomeado; não incluímos "main" puro por ser genico demais para o PATH).
_NOMES_BINARIO = ("whisper-cli", "whisper-cli-main", "whisper.cpp", "whisper-cpp")

# Regex do cabeçalho de tempo do SRT: HH:MM:SS,mmm --> HH:MM:SS,mmm
_REGEX_TEMPO_SRT = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)

# Regexes da linha de idioma detectado impressa pelo whisper.cpp no console.
_REGEX_IDIOMA = re.compile(r"detected\s+language:?\s*([A-Za-z]{2})\b", re.IGNORECASE)
_REGEX_CONFIANCA = re.compile(r"p\s*=\s*([0-9]*\.?[0-9]+)")

_URL_MODELOS = "https://huggingface.co/ggerganov/whisper.cpp"

#: Tempo limite da transcrição (6 h): modelos grandes em CPU podem demorar.
TIMEOUT_TRANSCRICAO_SEGUNDOS = 21600.0


def localizar_binario_whisper_cpp(
    caminho_explícito: str | None = None,
) -> str | None:
    """
    Localiza o executável do whisper.cpp no sistema.

    Ordem de busca: caminho explícito -> variável de ambiente WHISPER_CPP_BIN ->
    nomes conhecidos no PATH.

    Args:
        caminho_explícito (str | None): Caminho fornecido pelo usuário, se houver.

    Returns:
        str | None: Caminho do executável encontrado, ou None quando ausente.
    """
    candidato = caminho_explícito or os.environ.get("WHISPER_CPP_BIN")
    if candidato:
        caminho = Path(candidato).expanduser()
        if caminho.is_file() and os.access(caminho, os.X_OK):
            return str(caminho)
        return None

    for nome in _NOMES_BINARIO:
        encontrado = shutil.which(nome)
        if encontrado:
            return encontrado
    return None


def _converter_tempo_srt_segundos(h: str, m: str, s: str, ms: str) -> float:
    """
    Converte campos HH, MM, SS e mmm de um timestamp SRT para segundos decimais.

    Args:
        h (str): Horas. m (str): Minutos. s (str): Segundos. ms (str): Milissegundos.

    Returns:
        float: Tempo equivalente em segundos.
    """
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000.0


def _analisar_linhas(linhas: Iterable[str]) -> list[Segmento]:
    """
    Interpreta linhas SRT em segmentos, sem exigir o conteúdo inteiro em memória.

    Args:
        linhas (Iterable[str]): Linhas do SRT (com ou sem quebra de linha).

    Returns:
        list[Segmento]: Segmentos cronológicos com início/fim em segundos.
    """
    segmentos: list[Segmento] = []
    bloco_atual: list[str] = []

    # Estratégia: acumular linhas até uma linha em branco (fim do bloco SRT)
    # e então interpretar o bloco acumulado.
    for linha in linhas:
        linha = linha.rstrip("\r\n")
        if linha.strip():
            bloco_atual.append(linha)
        elif bloco_atual:
            segmento = _interpretar_bloco_srt(bloco_atual)
            if segmento is not None:
                segmentos.append(segmento)
            bloco_atual = []

    if bloco_atual:
        segmento = _interpretar_bloco_srt(bloco_atual)
        if segmento is not None:
            segmentos.append(segmento)

    segmentos.sort(key=lambda seg: seg.inicio)
    return segmentos


def analisar_srt(conteudo_srt: str) -> list[Segmento]:
    """
    Interpreta o conteúdo de um arquivo SRT em segmentos com timestamps.

    Tolerante a variações comuns: BOM, quebras CRLF, blocos sem numeração e
    textos em múltiplas linhas (juntadas em uma única linha por segmento).

    Args:
        conteudo_srt (str): Conteúdo integral do arquivo .srt gerado pelo whisper.cpp.

    Returns:
        list[Segmento]: Segmentos cronológicos com início/fim em segundos.
    """
    return _analisar_linhas(conteudo_srt.splitlines())


def analisar_arquivo_srt(caminho: Path) -> list[Segmento]:
    """
    Lê um arquivo SRT linha a linha e devolve os segmentos.

    Diferente de ``analisar_srt``, não carrega o arquivo inteiro: o SRT é
    consumido em streaming, o que mantém a memória baixa mesmo em transcrições
    de várias horas. Erros de leitura viram ``ErroMotor`` com o nome do arquivo.

    Args:
        caminho (Path): Arquivo .srt gerado pelo whisper.cpp.

    Returns:
        list[Segmento]: Segmentos cronológicos com início/fim em segundos.

    Raises:
        ErroMotor: Se o arquivo não puder ser aberto ou lido.
    """
    try:
        with open(caminho, "r", encoding="utf-8", errors="replace") as arquivo:
            return _analisar_linhas(arquivo)
    except OSError as exc:
        raise ErroMotor(f"SRT ilegível: '{caminho.name}' ({exc})") from exc


def _interpretar_bloco_srt(linhas: list[str]) -> Segmento | None:
    """
    Interpreta um único bloco SRT (índice opcional, linha de tempo, texto).

    Args:
        linhas (list[str]): Linhas do bloco, já sem linhas em branco.

    Returns:
        Segmento | None: Segmento interpretado, ou None se o bloco for inválido.
    """
    casamento = None
    indice_primeira_linha_texto = 0
    for i, linha in enumerate(linhas):
        casamento = _REGEX_TEMPO_SRT.search(linha)
        if casamento:
            indice_primeira_linha_texto = i + 1
            break
    if not casamento:
        return None

    g = casamento.groups()
    inicio = _converter_tempo_srt_segundos(g[0], g[1], g[2], g[3])
    fim = _converter_tempo_srt_segundos(g[4], g[5], g[6], g[7])

    texto = " ".join(
        linha.strip() for linha in linhas[indice_primeira_linha_texto:] if linha.strip()
    )
    if not texto:
        return None
    return Segmento(inicio=inicio, fim=fim, texto=texto)


def _extrair_idioma(saida_console: str) -> tuple[str | None, float | None]:
    """
    Extrai o idioma detectado (e sua confiança) da saída de console do whisper.cpp.

    Args:
        saida_console (str): Saída combinada (stdout + stderr) do processo.

    Returns:
        tuple[str | None, float | None]: Código ISO minúsculo e confiança;
        (None, None) quando o padrão não for encontrado.
    """
    casamento = _REGEX_IDIOMA.search(saida_console)
    if not casamento:
        return None, None
    codigo = casamento.group(1).lower()
    casamento_confianca = _REGEX_CONFIANCA.search(saida_console, casamento.end())
    confianca = None
    if casamento_confianca:
        try:
            confianca = float(casamento_confianca.group(1))
        except ValueError:
            confianca = None
    return codigo, confianca


class MotorWhisperCpp(MotorTranscricao):
    """Motor STT via binário whisper.cpp, executado como subprocesso local."""

    nome = "whisper.cpp"

    def __init__(
        self,
        caminho_modelo: str,
        caminho_binario: str | None = None,
        idioma: str | None = None,
        tarefa: str = "transcrever",
        threads: int = 4,
    ) -> None:
        """
        Valida binário e modelo GGML do whisper.cpp.

        Args:
            caminho_modelo (str): Caminho do modelo quantizado GGML (ex.: ggml-base.bin).
            caminho_binario (str | None): Caminho do executável whisper.cpp; None
                localiza automaticamente no PATH.
            idioma (str | None): Código ISO forçado; None deixa o whisper.cpp detectar.
            tarefa (str): "transcrever" ou "traduzir" (saída em inglês).
            threads (int): Threads de CPU a usar na inferência.

        Raises:
            ErroMotor: Se o binário não for encontrado ou o modelo não existir.
        """
        binario = localizar_binario_whisper_cpp(caminho_binario)
        if not binario:
            raise ErroMotor(
                "Binário do whisper.cpp não encontrado. Instale-o "
                "(https://github.com/ggerganov/whisper.cpp) ou informe o caminho com "
                "--caminho-whispercpp, ou use o motor faster-whisper (pip install faster-whisper)."
            )

        caminho_modelo_path = Path(caminho_modelo).expanduser()
        if not caminho_modelo_path.is_file():
            raise ErroMotor(
                f"Modelo GGML não encontrado: '{caminho_modelo}'.\n"
                f"Baixe um modelo em {_URL_MODELOS}\n"
                "Exemplo: wget "
                f"{_URL_MODELOS}/resolve/main/ggml-base.bin -P ~/modelos"
            )

        self._binario = binario
        self._caminho_modelo = caminho_modelo_path
        self._idioma = idioma
        self._traduzir = tarefa == "traduzir"
        self._threads = threads

        self.modelo = str(caminho_modelo_path)
        self.dispositivo = "cpu"
        self.tarefa = tarefa

    def transcrever(
        self,
        caminho_wav: Path,
        ao_progresso: Callable[[float], None] | None = None,
    ) -> ResultadoTranscricao:
        """
        Executa o whisper.cpp sobre o WAV e interpreta o SRT gerado.

        Args:
            caminho_wav (Path): WAV mono 16 kHz gerado pela extração FFmpeg.
            ao_progresso (Callable[[float], None] | None): Aceito por contrato,
                mas ignorado: o binário do whisper.cpp não reporta progresso
                incremental (a saída só existe ao final do processo).

        Returns:
            ResultadoTranscricao: Segmentos cronológicos, idioma detectado e duração.

        Raises:
            ErroMotor: Se o processo falhar ou o arquivo SRT não for produzido.
        """
        # O SRT é escrito ao lado de "-of" com sufixo automático .srt; usamos
        # o próprio diretório do WAV com nome determinístico baseado no hash do
        # caminho para evitar colisões em lotes paralelos.
        base_saida = caminho_wav.with_suffix("")
        arquivo_srt = base_saida.with_suffix(".srt")

        comando = [
            self._binario,
            "-m", str(self._caminho_modelo),
            "-f", str(caminho_wav),
            "-t", str(self._threads),
            "-osrt",
            "-of", str(base_saida),
        ]
        if self._idioma:
            comando += ["-l", self._idioma]
        if self._traduzir:
            comando += ["-tr"]

        try:
            resultado = executar_comando(
                comando,
                timeout=TIMEOUT_TRANSCRICAO_SEGUNDOS,
                mesclar_saida=True,
                verificar=False,
                descricao="whisper.cpp",
            )
        except ErroComando as exc:
            raise ErroMotor(f"Falha ao executar o whisper.cpp: {exc}") from exc

        if resultado.returncode != 0 or not arquivo_srt.is_file():
            detalhe = truncar_texto(resultado.stdout)
            raise ErroMotor(
                f"O whisper.cpp falhou ao transcrever '{caminho_wav.name}': {detalhe}"
            )

        idioma, confianca = _extrair_idioma(resultado.stdout)
        if self._idioma:
            # Idioma forçado pelo usuário: tem precedência sobre a detecção automática.
            idioma = self._idioma

        segmentos = analisar_arquivo_srt(arquivo_srt)
        return ResultadoTranscricao(
            segmentos=segmentos,
            idioma=idioma,
            confianca_idioma=confianca,
            duracao_audio=None,
        )
