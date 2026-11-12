"""
Conversão de mídias em GIF animado (modo --gif da CLI).

Orquestra o backend isolado media_para_texto.extracao.gif para cada mídia
coletada, resolvendo o caminho de saída com sufixos determinísticos em caso de
colisão (_2, _3...) e devolvendo um relatório por arquivo. O módulo não
conhece argparse nem widgets: recebe caminhos e opções já validadas.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from media_para_texto.extracao import (
    LARGURA_PADRAO,
    ErroConversaoGif,
    converter_para_gif,
)

#: Pasta padrão dos GIFs quando --pasta-saida não é informado.
PASTA_GIF_PADRAO = Path("midias")


@dataclass(frozen=True)
class RelatorioGif:
    """
    Resultado da conversão de uma mídia em GIF.

    Atributos:
        origem (Path): Mídia de entrada.
        destino (Path): Caminho do .gif pretendido (mesmo em caso de erro).
        status (str): "ok", "pulado" ou "erro".
        erro (str | None): Mensagem quando status == "erro".
    """

    origem: Path
    destino: Path
    status: str
    erro: str | None = None


def caminho_gif_livre(
    destino: Path,
    origem: Path,
    reservados: set[Path],
) -> Path:
    """
    Calcula o caminho .gif de uma origem, evitando colisões no lote.

    Regra idêntica à do pipeline de transcrição: nome base = nome do arquivo
    sem extensão; quando outro arquivo do mesmo lote já reservou o nome
    (ex.: "video.mp4" e "video.mkv"), anexa sufixos determinísticos (_2, _3...).

    Args:
        destino (Path): Pasta de saída dos GIFs.
        origem (Path): Mídia de entrada.
        reservados (set[Path]): Caminhos já reservados neste lote.

    Returns:
        Path: Caminho .gif livre para a origem.
    """
    caminho = destino / f"{origem.stem}.gif"
    sufixo = 1
    while caminho in reservados:
        sufixo += 1
        caminho = destino / f"{origem.stem}_{sufixo}.gif"
    return caminho


def converter_midia_em_gif(
    origem: Path,
    pasta_saida: Path,
    largura: int = LARGURA_PADRAO,
    sobrescrever: bool = False,
    verbose: bool = False,
    reservados: set[Path] | None = None,
) -> RelatorioGif:
    """
    Converte uma única mídia em GIF, com as regras de lote da CLI.

    A pasta de saída é criada pelo backend de conversão. Quando o .gif já
    existe e sobrescrever é False, a mídia é pulada; colisões entre
    arquivos do mesmo lote recebem sufixo numérico.

    Args:
        origem (Path): Mídia de entrada (vídeo).
        pasta_saida (Path): Pasta onde o .gif será gravado.
        largura (int): Largura final em pixels (padrão 320).
        sobrescrever (bool): Se True, reconverte GIFs existentes.
        verbose (bool): Se True, repassa o stderr do FFmpeg ao terminal.
        reservados (set[Path] | None): Caminhos já reservados no lote; um set
            novo é criado quando None.

    Returns:
        RelatorioGif: Status, caminho pretendido e erro (quando houver).
    """
    reservados = reservados if reservados is not None else set()
    pasta_saida = pasta_saida.expanduser()
    destino = caminho_gif_livre(pasta_saida, origem, reservados)
    reservados.add(destino)

    if destino.exists() and not sobrescrever:
        return RelatorioGif(origem, destino, "pulado")

    try:
        converter_para_gif(origem, destino, largura=largura, verbose=verbose)
    except ErroConversaoGif as exc:
        return RelatorioGif(origem, destino, "erro", str(exc))
    return RelatorioGif(origem, destino, "ok")
