"""
Conversão de vídeo em GIF animado via FFmpeg.

Gera um GIF otimizado para compartilhamento (ex.: WhatsApp) mantendo o FPS
original do vídeo, reduzindo a largura para 320 px com reamostragem Lanczos e
aplicando a paleta de cores em duas passagens (palettegen/paletteuse). O
FFmpeg é executado via subprocess com argumentos determinísticos, sem
bibliotecas externas e sem shell.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from media_para_texto.utils import truncar_texto

#: Largura padrão do GIF (altura calculada proporcionalmente pelo FFmpeg).
LARGURA_PADRAO = 320


class ErroConversaoGif(RuntimeError):
    """Erro na conversão para GIF (FFmpeg ausente, entrada ilegível ou falha)."""


def _executar(comando: list[str], verbose: bool) -> None:
    """
    Executa um comando do FFmpeg e converte falhas em ErroConversaoGif.

    Args:
        comando (list[str]): Argumentos completos do FFmpeg.
        verbose (bool): Se True, encaminha o stderr do FFmpeg ao terminal.

    Raises:
        ErroConversaoGif: Se o executável não existir ou o comando falhar.
    """
    try:
        if verbose:
            resultado = subprocess.run(comando, check=False, stderr=None)
            stderr_texto = ""
        else:
            resultado = subprocess.run(
                comando,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            stderr_texto = resultado.stderr or ""
    except FileNotFoundError as exc:
        raise ErroConversaoGif(
            "Executável 'ffmpeg' não encontrado. Instale-o (ex.: 'sudo apt install ffmpeg') "
            "e certifique-se de que está no PATH."
        ) from exc

    if resultado.returncode != 0:
        if verbose:
            detalhe = "veja a saída do FFmpeg acima"
        else:
            detalhe = (
                truncar_texto(stderr_texto) or "sem detalhes (execute com --verbose)"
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
        ErroConversaoGif: Se a largura for inválida, o FFmpeg não existir ou a
            conversão falhar.
    """
    if largura <= 0:
        raise ErroConversaoGif(
            f"Largura inválida para o GIF: {largura} (deve ser maior que zero)."
        )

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
                "ffmpeg",
                "-nostdin",
                "-y",
                "-hide_banner",
                "-loglevel", "error",
                "-i", str(caminho_entrada),
                "-an",
                "-vf", f"{escala},palettegen=stats_mode=diff",
                "-frames:v", "1",
                str(paleta),
            ],
            verbose,
        )
        _executar(
            [
                "ffmpeg",
                "-nostdin",
                "-y",
                "-hide_banner",
                "-loglevel", "error",
                "-i", str(caminho_entrada),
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
