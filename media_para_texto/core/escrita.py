"""
Escrita atômica de arquivos de texto.

Um arquivo de saída nunca deve existir pela metade: se o processo for
interrompido (Ctrl+C, falta de energia, erro do leitor de PDF), o usuário
precisa continuar vendo o conteúdo anterior ou nenhum arquivo — jamais um
Markdown truncado. A estratégia é sempre a mesma:

    1. cria um arquivo temporário exclusivo no MESMO diretório do destino;
    2. escreve tudo nele (UTF-8, quebras LF) e força a descida para o disco;
    3. promove o temporário ao nome final com ``os.replace`` (atômico no
       mesmo sistema de arquivos);
    4. em qualquer falha, remove o temporário e propaga o erro original.

O diretório precisa existir: a criação de pastas é responsabilidade do
chamador (``core.caminhos.preparar_diretorio``). Nenhum conteúdo é mantido em
memória além do que o chamador já tem — o módulo serve tanto para strings
completas quanto para escrita incremental (streaming).
"""

from __future__ import annotations

import os
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

#: Tentativas de nome temporário antes de desistir (colisão é praticamente
#: impossível, mas o laço evita depender de sorte).
_TENTATIVAS_NOME = 100


def _criar_temporario(destino: Path) -> tuple[int, Path]:
    """
    Cria um arquivo temporário exclusivo ao lado do destino.

    O modo ``0o666`` é aplicado pelo kernel com a máscara ``umask`` do
    processo, reproduzindo as permissões de um ``open(..., "w")`` comum — sem
    alterar a ``umask`` global (o que seria inseguro em ambiente com threads).

    Args:
        destino (Path): Caminho final desejado (o diretório precisa existir).

    Returns:
        tuple[int, Path]: Descritor aberto para escrita e caminho temporário.

    Raises:
        OSError: Se não for possível criar um nome exclusivo no diretório.
    """
    for _ in range(_TENTATIVAS_NOME):
        temporario = destino.parent / f".{destino.name}.{secrets.token_hex(8)}.tmp"
        try:
            descritor = os.open(
                temporario,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o666,
            )
        except FileExistsError:
            continue
        return descritor, temporario
    raise OSError(
        f"Não foi possível criar arquivo temporário para '{destino}' "
        f"após {_TENTATIVAS_NOME} tentativas."
    )


@contextmanager
def abrir_texto_atomico(destino: Path) -> Iterator[TextIO]:
    """
    Abre um arquivo de texto temporário e o promove atomicamente ao final.

    Uso::

        with abrir_texto_atomico(destino) as arquivo:
            arquivo.write("...")

    Se o bloco levantar qualquer exceção, o temporário é removido e o destino
    permanece intacto. O arquivo é fechado (e sincronizado) antes do
    ``os.replace``, portanto leitores concorrentes nunca veem conteúdo parcial.

    Args:
        destino (Path): Caminho final do arquivo de texto.

    Yields:
        TextIO: Arquivo aberto em UTF-8 com quebras de linha LF.

    Raises:
        OSError: Se o temporário não puder ser criado, escrito ou promovido.
    """
    descritor, temporario = _criar_temporario(destino)
    try:
        with os.fdopen(descritor, "w", encoding="utf-8", newline="\n") as arquivo:
            yield arquivo
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, destino)
    except BaseException:
        temporario.unlink(missing_ok=True)
        raise


def gravar_texto_atomico(destino: Path, conteudo: str) -> None:
    """
    Grava um conteúdo completo de texto de forma atômica.

    Args:
        destino (Path): Caminho final do arquivo.
        conteudo (str): Texto integral a gravar.

    Raises:
        OSError: Se o arquivo não puder ser escrito ou promovido.
    """
    with abrir_texto_atomico(destino) as arquivo:
        arquivo.write(conteudo)
