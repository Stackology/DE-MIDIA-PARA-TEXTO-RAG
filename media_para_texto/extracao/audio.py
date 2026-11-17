"""
Extração de áudio via FFmpeg.

Converte contêineres de vídeo/áudio (mp4, mkv, mp3, wav, etc.) em arquivos
WAV padronizados para STT. O FFmpeg é executado via subprocess com argumentos
determinísticos, sem leitores específicos por extensão.
"""

from __future__ import annotations

from pathlib import Path

from media_para_texto.core import (
    ErroComando,
    ErroExecutavelNaoEncontrado,
    executar_ffmpeg,
)
from media_para_texto.core.ingestao import (
    ErroIngestao,
    limite_midia_bytes,
    validar_arquivo,
)
from media_para_texto.utils import truncar_texto

#: Tempo limite da extração (2 h): cobre mídias longas e impede que um FFmpeg
#: travado bloqueie a execução para sempre.
TIMEOUT_EXTRACAO_AUDIO_SEGUNDOS = 7200.0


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
        ErroExtracao: Se o arquivo não passar pela barreira de ingestão (vazio,
            acima do teto, assinatura inválida ou link externo), se o
            executável FFmpeg não for encontrado ou se a conversão falhar.
    """
    # Barreira Zero Trust: chamadores diretos (CLI/GUI) também são protegidos,
    # não apenas o pipeline. O caminho resolvido é o usado no comando.
    try:
        entrada = validar_arquivo(
            caminho_entrada,
            limite_bytes=limite_midia_bytes(),
        )
    except ErroIngestao as exc:
        raise ErroExtracao(
            f"Não foi possível processar '{caminho_entrada.name}': {exc}"
        ) from exc

    comando = [
        "-nostdin",
        "-y",
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(entrada),
        "-vn",
        "-map", "0:a:0",
        "-ar", "16000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        str(caminho_saida),
    ]

    try:
        # O verbose reproduz o stderr em tempo real; a saída completa continua
        # disponível no resultado para compor a mensagem de erro.
        resultado = executar_ffmpeg(
            comando,
            timeout=TIMEOUT_EXTRACAO_AUDIO_SEGUNDOS,
            verbose=verbose,
            verificar=False,
        )
    except ErroExecutavelNaoEncontrado as exc:
        raise ErroExtracao(
            "Executável 'ffmpeg' não encontrado. Instale-o (ex.: 'sudo apt install ffmpeg') "
            "e certifique-se de que está no PATH."
        ) from exc
    except ErroComando as exc:
        raise ErroExtracao(f"Falha ao executar o FFmpeg: {exc}") from exc

    if resultado.returncode != 0:
        detalhe = (
            truncar_texto(resultado.stderr or resultado.stdout)
            or "sem detalhes (execute com --verbose)"
        )
        raise ErroExtracao(
            f"Falha ao extrair áudio de '{caminho_entrada.name}': {detalhe}"
        )
