"""
Gravação determinística de arquivos de texto.

Único ponto do domínio de saída que toca o disco: fixa UTF-8 e quebras de
linha LF para que a mesma transcrição gere bytes idênticos em qualquer
sistema operacional.
"""

from __future__ import annotations

from pathlib import Path


def gravar_arquivo_texto(caminho: Path, conteudo: str) -> None:
    """
    Grava um arquivo de texto em UTF-8 com quebras de linha LF.

    A codificação e o fim de linha são fixados para garantir saída determinística
    e idêntica em qualquer sistema operacional (requisito do projeto).

    Args:
        caminho (Path): Caminho do arquivo a gravar (diretório já existente).
        conteudo (str): Conteúdo integral do arquivo.

    Raises:
        OSError: Se o caminho não puder ser escrito (permissões, disco cheio).
    """
    with open(caminho, "w", encoding="utf-8", newline="\n") as arquivo:
        arquivo.write(conteudo)
