"""
Módulo de queima de legendas ("burn-in") em vídeo via FFmpeg.

Responsável por compor o vídeo legendado: renderiza o arquivo .srt sobre a
imagem usando o filtro "subtitles" (libass) e re-codifica o resultado em MP4
(H.264 + AAC), compatível com praticamente qualquer tocador.
"""

from __future__ import annotations

import shutil
import tempfile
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

# Extensão e sufixo padrão do vídeo legendado gerado.
SUFIXO_VIDEO_LEGENDADO = "_legendado"
EXTENSAO_VIDEO_SAIDA = ".mp4"

#: Teto para o arquivo de legendas (texto): 64 MiB é folgado para qualquer SRT.
LIMITE_LEGENDA_BYTES = 64 * 1024 * 1024

#: Tempo limite da queima (6 h): re-codificação de vídeos longos é demorada.
TIMEOUT_QUEIMA_LEGENDA_SEGUNDOS = 21600.0


class ErroLegenda(RuntimeError):
    """Erro de queima de legenda (FFmpeg ausente, filtro indisponível, falha de codificação)."""


def _comando_queima(
    caminho_video: Path,
    nome_srt_relativo: str,
    caminho_saida: Path,
) -> list[str]:
    """
    Monta o comando FFmpeg que renderiza a legenda sobre o vídeo.

    Args do FFmpeg (por que cada um existe):
        -vf subtitles=legendas.srt
            -> filtro libass que desenha o texto do SRT sobre cada quadro;
        -c:v libx264 -preset veryfast -crf 23
            -> re-codificação de vídeo H.264 (obrigatória: o filtro altera os
               quadros); "veryfast" equilibra velocidade e tamanho, e o CRF 23
               mantém qualidade visual com arquivo compacto;
        -c:a aac -b:a 192k
            -> áudio re-codificado em AAC (compatível com MP4 em qualquer fonte);
        -movflags +faststart
            -> move o índice para o início do arquivo (início de reprodução
               imediato em streaming/na web).

    Args:
        caminho_video (Path): Vídeo de origem (caminho absoluto).
        nome_srt_relativo (str): Nome do SRT no diretório de trabalho do processo
            (evita escapamento de caminhos com espaços/acentos no filtro).
        caminho_saida (Path): Caminho absoluto do MP4 legendado de saída.

    Returns:
        list[str]: Comando FFmpeg montado.
    """
    return [
        "-nostdin",
        "-y",
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(caminho_video),
        "-vf", f"subtitles={nome_srt_relativo}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(caminho_saida),
    ]


def queimar_legendas(
    caminho_video: Path,
    caminho_srt: Path,
    caminho_saida: Path | None = None,
    verbose: bool = False,
) -> Path:
    """
    Renderiza ("queima") o arquivo de legendas SRT sobre o vídeo.

    Estratégia de escapamento: o filtro "subtitles" do FFmpeg interpreta
    caracteres como ':' e ',' como separadores de opções, o que quebraria
    caminhos comuns (ex.: pastas com acentos ou "C:\\..."). Para evitar isso, o
    SRT é copiado para um diretório temporário com nome fixo e seguro, e o
    FFmpeg é executado com esse diretório como cwd, usando apenas o nome
    relativo no filtro.

    Args:
        caminho_video (Path): Vídeo de origem com fluxo de imagem.
        caminho_srt (Path): Arquivo de legendas .srt já gerado.
        caminho_saida (Path | None): Saída do MP4 legendado; None deriva do
            vídeo de origem (nome + "_legendado.mp4").
        verbose (bool): Se True, repassa o stderr do FFmpeg ao terminal.

    Returns:
        Path: Caminho do vídeo legendado gerado.

    Raises:
        ErroLegenda: Se o FFmpeg não existir, o vídeo ou o SRT não passarem
            pela barreira de ingestão (vazio, acima do teto, assinatura
            inválida ou link externo) ou a codificação falhar.
    """
    if shutil.which("ffmpeg") is None:
        raise ErroLegenda(
            "Executável 'ffmpeg' não encontrado. Instale-o (ex.: 'sudo apt install ffmpeg')."
        )

    try:
        video = validar_arquivo(
            caminho_video,
            limite_bytes=limite_midia_bytes(),
        )
        # SRT é texto puro: não há magic bytes, mas tamanho e contenção valem.
        validar_arquivo(
            caminho_srt,
            extensoes={".srt"},
            limite_bytes=LIMITE_LEGENDA_BYTES,
            exigir_assinatura=False,
        )
    except ErroIngestao as exc:
        raise ErroLegenda(str(exc)) from exc

    destino = caminho_saida or video.with_name(
        video.stem + SUFIXO_VIDEO_LEGENDADO + EXTENSAO_VIDEO_SAIDA
    )
    destino.parent.mkdir(parents=True, exist_ok=True)

    # A codificação pode demorar em vídeos longos; o trabalho pesado é feito em
    # diretório temporário para não deixar resíduos ao lado dos arquivos do usuário.
    with tempfile.TemporaryDirectory(prefix="media_para_texto_legenda_") as pasta_temporaria:
        # Nome fixo e seguro: sem espaços, acentos ou caracteres especiais.
        srt_temporario = Path(pasta_temporaria) / "legendas.srt"
        shutil.copyfile(caminho_srt, srt_temporario)

        comando = _comando_queima(
            video,
            srt_temporario.name,
            destino.resolve(),
        )
        try:
            resultado = executar_ffmpeg(
                comando,
                cwd=pasta_temporaria,
                timeout=TIMEOUT_QUEIMA_LEGENDA_SEGUNDOS,
                verbose=verbose,
                verificar=False,
            )
        except ErroExecutavelNaoEncontrado as exc:
            raise ErroLegenda(
                "Executável 'ffmpeg' não encontrado. Instale-o "
                "(ex.: 'sudo apt install ffmpeg')."
            ) from exc
        except ErroComando as exc:
            raise ErroLegenda(f"Falha ao executar o FFmpeg: {exc}") from exc

        if resultado.returncode != 0 or not destino.is_file():
            detalhe = (
                truncar_texto(resultado.stderr or resultado.stdout)
                or "sem detalhes (execute com --verbose)"
            )
            raise ErroLegenda(
                f"Falha ao queimar legendas em '{caminho_video.name}': {detalhe}"
            )

    return destino
