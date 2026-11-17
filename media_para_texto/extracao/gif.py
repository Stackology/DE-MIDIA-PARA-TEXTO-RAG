"""
Conversão de vídeo em GIF animado via FFmpeg.

Gera um GIF otimizado para compartilhamento (ex.: WhatsApp) mantendo o FPS
original do vídeo, reduzindo a largura para 320 px com reamostragem Lanczos e
aplicando a paleta de cores em duas passagens (palettegen/paletteuse). O
FFmpeg é executado via subprocess com argumentos determinísticos, sem
bibliotecas externas e sem shell.
"""

from __future__ import annotations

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

#: Largura padrão do GIF (altura calculada proporcionalmente pelo FFmpeg).
LARGURA_PADRAO = 320

#: Tempo limite da conversão (1 h): GIFs longos podem demorar, mas não infinito.
TIMEOUT_CONVERSAO_GIF_SEGUNDOS = 3600.0


class ErroConversaoGif(RuntimeError):
    """Erro na conversão para GIF (FFmpeg ausente, entrada ilegível ou falha)."""


def _executar(comando: list[str], verbose: bool) -> None:
    """
    Executa um comando do FFmpeg e converte falhas em ErroConversaoGif.

    Args:
        comando (list[str]): Argumentos do FFmpeg (sem o nome do executável).
        verbose (bool): Se True, encaminha o stderr do FFmpeg ao terminal.

    Raises:
        ErroConversaoGif: Se o executável não existir ou o comando falhar.
    """
    try:
        resultado = executar_ffmpeg(
            comando,
            timeout=TIMEOUT_CONVERSAO_GIF_SEGUNDOS,
            verbose=verbose,
            verificar=False,
        )
    except ErroExecutavelNaoEncontrado as exc:
        raise ErroConversaoGif(
            "Executável 'ffmpeg' não encontrado. Instale-o (ex.: 'sudo apt install ffmpeg') "
            "e certifique-se de que está no PATH."
        ) from exc
    except ErroComando as exc:
        raise ErroConversaoGif(f"Falha ao executar o FFmpeg: {exc}") from exc

    if resultado.returncode != 0:
        detalhe = (
            truncar_texto(resultado.stderr or resultado.stdout)
            or "sem detalhes (execute com --verbose)"
        )
        raise ErroConversaoGif(f"Falha ao converter vídeo em GIF: {detalhe}")


def converter_para_gif(
    caminho_entrada: Path,
    caminho_saida: Path,
    largura: int = LARGURA_PADRAO,
    verbose: bool = False,
) -> Path:
    """
    Converte um vídeo em GIF animado otimizado com paleta de cores.

    O FPS original é preservado (nenhum filtro de taxa de quadros é aplicado).
    A conversão usa duas passagens do FFmpeg:
        1. palettegen -> extrai a paleta representativa do vídeo inteiro;
        2. paletteuse -> aplica a paleta ao vídeo redimensionado, com dithering
           Bayer e atualização apenas das regiões alteradas (GIF menor).

    Args:
        caminho_entrada (Path): Vídeo de origem (mp4, mkv, webm, mov...).
        caminho_saida (Path): Arquivo .gif a gerar (a pasta é criada).
        largura (int): Largura final em pixels (padrão 320); a altura mantém a
            proporção original (scale=largura:-1:flags=lanczos).
        verbose (bool): Se True, encaminha o stderr do FFmpeg ao terminal.

    Returns:
        Path: Caminho do GIF gerado.

    Raises:
        ErroConversaoGif: Se a largura for inválida, a entrada não passar pela
            barreira de ingestão, o FFmpeg não existir ou a conversão falhar.
    """
    if largura <= 0:
        raise ErroConversaoGif(
            f"Largura inválida para o GIF: {largura} (deve ser maior que zero)."
        )

    try:
        entrada = validar_arquivo(
            caminho_entrada,
            limite_bytes=limite_midia_bytes(),
        )
    except ErroIngestao as exc:
        raise ErroConversaoGif(str(exc)) from exc

    caminho_saida = caminho_saida.expanduser()
    try:
        caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErroConversaoGif(
            f"Pasta de saída inacessível: '{caminho_saida.parent}' ({exc})"
        ) from exc

    escala = f"scale={largura}:-1:flags=lanczos"
    with tempfile.TemporaryDirectory(prefix="gif_paleta_") as pasta_temporaria:
        paleta = Path(pasta_temporaria) / "paleta.png"
        _executar(
            [
                "-nostdin",
                "-y",
                "-hide_banner",
                "-loglevel", "error",
                "-i", str(entrada),
                "-an",
                "-vf", f"{escala},palettegen=stats_mode=diff",
                "-frames:v", "1",
                str(paleta),
            ],
            verbose,
        )
        _executar(
            [
                "-nostdin",
                "-y",
                "-hide_banner",
                "-loglevel", "error",
                "-i", str(entrada),
                "-i", str(paleta),
                "-an",
                "-filter_complex",
                (
                    f"{escala}[x];"
                    "[x][1:v]paletteuse="
                    "dither=bayer:bayer_scale=5:diff_mode=rectangle"
                ),
                "-loop", "0",
                str(caminho_saida),
            ],
            verbose,
        )

    return caminho_saida
