"""
Inspeção de mídias via ffprobe.

Mede propriedades dos arquivos de mídia (duração, presença de fluxo de
vídeo) sem decodificá-los por completo. Todas as consultas são tolerantes a
falhas: nunca lançam exceção, retornando None/False quando o arquivo ou o
ffprobe não cooperar (metadados são informativos, não críticos).
"""

from __future__ import annotations

from pathlib import Path

from media_para_texto.core import ErroComando, executar_ffprobe


def obter_duracao(caminho_midia: Path) -> float | None:
    """
    Mede a duração da mídia em segundos usando o ffprobe.

    Args:
        caminho_midia (Path): Caminho do arquivo de vídeo/áudio a inspecionar.

    Returns:
        float | None: Duração em segundos, ou None quando o ffprobe não conseguir
            determinar (arquivos de fluxo, por exemplo). Não lança exceção: a
            duração é apenas metadado informativo do relatório.
    """
    comando = [
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(caminho_midia),
    ]
    try:
        resultado = executar_ffprobe(
            comando,
            timeout=30,
            verificar=False,
        )
    except ErroComando:
        return None

    if resultado.returncode != 0:
        return None
    try:
        return float(resultado.stdout.strip())
    except ValueError:
        return None


def tem_fluxo_video(caminho_midia: Path) -> bool:
    """
    Verifica se a mídia possui fluxo de vídeo (necessário para queimar legendas).

    Args:
        caminho_midia (Path): Caminho do arquivo de vídeo/áudio a inspecionar.

    Returns:
        bool: True se houver ao menos um fluxo de vídeo decodificável;
        False para arquivos somente-áudio (mp3, wav, m4a...) ou ilegíveis.
    """
    comando = [
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=codec_type",
        "-of", "csv=p=0",
        str(caminho_midia),
    ]
    try:
        resultado = executar_ffprobe(
            comando,
            timeout=30,
            verificar=False,
        )
    except ErroComando:
        return False

    # Saída esperada quando existe vídeo: uma linha "video".
    return resultado.returncode == 0 and "video" in (resultado.stdout or "")
