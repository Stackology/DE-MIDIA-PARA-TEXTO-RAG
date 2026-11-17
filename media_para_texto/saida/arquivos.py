"""
Gravação determinística de arquivos de texto.

Único ponto do domínio de saída que toca o disco: fixa UTF-8 e quebras de
linha LF para que a mesma transcrição gere bytes idênticos em qualquer
sistema operacional. A gravação é atômica (temporário + ``os.replace``):
uma interrupção no meio do processo não deixa um arquivo truncado no destino.
"""

from __future__ import annotations

from pathlib import Path

from media_para_texto.core.escrita import gravar_texto_atomico


def gravar_arquivo_texto(caminho: Path, conteudo: str) -> None:
    """
    Grava um arquivo de texto em UTF-8 com quebras de linha LF.

    A codificação e o fim de linha são fixados para garantir saída determinística
    e idêntica em qualquer sistema operacional (requisito do projeto). A escrita
    passa por um arquivo temporário no mesmo diretório e só aparece no caminho
    final quando está completa.

    Args:
        caminho (Path): Caminho do arquivo a gravar (diretório já existente).
        conteudo (str): Conteúdo integral do arquivo.

    Raises:
        OSError: Se o caminho não puder ser escrito (permissões, disco cheio).
    """
    gravar_texto_atomico(caminho, conteudo)
