"""
Descoberta de mídias no sistema de arquivos.

Varre pastas em busca de arquivos com extensão suportada (vídeo ou áudio),
em ordem alfabética determinística. Responsabilidade exclusivamente de
sistema de arquivos — nenhuma chamada ao FFmpeg acontece aqui.
"""

from __future__ import annotations

from pathlib import Path

# Extensões de mídia aceitas na entrada (vídeo e áudio comuns).
# A conversão é universal: qualquer formato que o FFmpeg suportar funciona,
# mas a lista evita processar arquivos irrelevantes em varreduras de pasta.
EXTENSOES_SUPORTADAS: frozenset[str] = frozenset(
    {
        # Vídeo
        ".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".mpg",
        ".mpeg", ".m4v", ".ts", ".3gp", ".3g2", ".ogv",
        # Áudio
        ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus",
        ".wma", ".aiff", ".aif", ".amr", ".ape", ".dsf", ".wv",
    }
)


def _symlink_externo(caminho: Path, raiz_resolvida: Path) -> bool:
    """
    Informa se um link simbólico aponta para fora da pasta varrida.

    A varredura trata a pasta informada como fronteira de confiança: um link
    que resolve para fora dela poderia trazer conteúdo arbitrário do sistema
    para o lote. Links internos (atalhos dentro da própria árvore) continuam
    válidos.

    Args:
        caminho (Path): Candidato encontrado na varredura.
        raiz_resolvida (Path): Pasta varrida, já resolvida.

    Returns:
        bool: True quando é um symlink cujo alvo sai da raiz (deve ser ignorado).
    """
    if not caminho.is_symlink():
        return False
    try:
        return not caminho.resolve(strict=False).is_relative_to(raiz_resolvida)
    except OSError:
        return True


def descobrir_midias(pasta: Path, recursivo: bool = False) -> list[Path]:
    """
    Descobre arquivos de mídia suportados dentro de uma pasta.

    A listagem é apenas por extensão (barata e determinística); a validação
    profunda — magic bytes, tamanho e contenção — acontece na entrada do
    pipeline (``core.ingestao``). Links simbólicos que apontam para fora da
    pasta varrida são ignorados (Zero Trust).

    Args:
        pasta (Path): Pasta de origem a varrer.
        recursivo (bool): Se True, varre também as subpastas. Padrão False.

    Returns:
        list[Path]: Caminhos ordenados alfabeticamente (ordem determinística
            para lotes) contendo apenas arquivos com extensão suportada.
    """
    if not pasta.is_dir():
        return []

    raiz_resolvida = pasta.resolve(strict=False)
    candidatos = pasta.rglob("*") if recursivo else pasta.iterdir()
    midias = [
        caminho
        for caminho in candidatos
        if caminho.is_file()
        and caminho.suffix.lower() in EXTENSOES_SUPORTADAS
        and not _symlink_externo(caminho, raiz_resolvida)
    ]
    return sorted(midias, key=lambda c: str(c).lower())


def e_midia_suportada(caminho: Path) -> bool:
    """
    Verifica se um caminho é um arquivo de mídia suportado.

    Args:
        caminho (Path): Caminho a verificar.

    Returns:
        bool: True se for um arquivo regular com extensão suportada.
    """
    return caminho.is_file() and caminho.suffix.lower() in EXTENSOES_SUPORTADAS
