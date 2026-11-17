"""
Utilitários de caminhos multiplataforma baseados em ``pathlib``.

Toda conversão entre ``Path`` e argumento de processo passa por aqui: o mesmo
código funciona no Linux (separador ``/``) e no Windows (separador ``\\`` e
unidades ``C:``), sem concatenar strings manualmente.
"""

from __future__ import annotations

import os
import re
import shutil
import unicodedata
from pathlib import Path

#: Caracteres proibidos em nomes de arquivo (controle + separadores + curingas
#: do Windows). Letras Unicode são preservadas para não mutilar nomes em PT-BR.
_CARACTERES_INSEGUROS = re.compile(r'[\x00-\x1f\x7f<>:"/\\|?*]')

#: Nomes reservados pelo Windows, que não podem ser usados como arquivo.
_NOMES_RESERVADOS_WINDOWS = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{indice}" for indice in range(1, 10)}
    | {f"lpt{indice}" for indice in range(1, 10)}
)

#: Limite padrão de caracteres de um nome de arquivo seguro.
_LIMITE_NOME_PADRAO = 120


class ErroCaminho(RuntimeError):
    """Caminho inválido, inacessível ou incompatível com o tipo esperado."""


def resolver_caminho(
    caminho: str | os.PathLike[str],
    *,
    base: str | os.PathLike[str] | None = None,
) -> Path:
    """
    Normaliza um caminho para ``Path`` absoluto, expandindo ``~``.

    Caminhos relativos são combinados com ``base`` quando informada; caso
    contrário, são resolvidos a partir do diretório atual do processo. A
    resolução não exige que o arquivo exista (``strict=False``), pois o
    caminho pode ser uma saída ainda a ser criada.

    Args:
        caminho (str | os.PathLike[str]): Caminho original (arquivo ou pasta).
        base (str | os.PathLike[str] | None): Diretório de referência para
            caminhos relativos. Padrão None (diretório atual).

    Returns:
        Path: Caminho absoluto e normalizado para o sistema operacional.

    Raises:
        ErroCaminho: Se o valor recebido não puder ser interpretado como caminho.
    """
    try:
        resultado = Path(caminho).expanduser()
        if base is not None and not resultado.is_absolute():
            resultado = Path(base).expanduser() / resultado
        return resultado.resolve(strict=False)
    except (TypeError, ValueError, OSError) as exc:
        raise ErroCaminho(f"Caminho inválido: {caminho!r} ({exc})") from exc


def preparar_diretorio(
    caminho: str | os.PathLike[str],
    *,
    descricao: str = "diretório",
) -> Path:
    """
    Garante que o caminho exista como diretório, criando as pastas necessárias.

    Args:
        caminho (str | os.PathLike[str]): Diretório a preparar.
        descricao (str): Rótulo usado na mensagem de erro (ex.: "saída").

    Returns:
        Path: Caminho absoluto do diretório pronto para uso.

    Raises:
        ErroCaminho: Se o caminho existir como arquivo ou não puder ser criado.
    """
    destino = resolver_caminho(caminho)
    if destino.exists() and not destino.is_dir():
        raise ErroCaminho(
            f"O caminho de {descricao} existe, mas não é um diretório: "
            f"'{destino}'."
        )
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErroCaminho(
            f"Não foi possível criar o {descricao} '{destino}': {exc}"
        ) from exc
    return destino


def caminho_para_argumento(caminho: str | os.PathLike[str]) -> str:
    """
    Converte um caminho no formato nativo aceito como argumento de processo.

    Args:
        caminho (str | os.PathLike[str]): Caminho a converter.

    Returns:
        str: Caminho com separadores do sistema operacional atual.

    Raises:
        ErroCaminho: Se o valor recebido não puder ser convertido em caminho.
    """
    try:
        return os.fspath(Path(caminho).expanduser())
    except (TypeError, ValueError, OSError) as exc:
        raise ErroCaminho(f"Caminho inválido: {caminho!r} ({exc})") from exc


def localizar_executavel(nome: str) -> str | None:
    """
    Localiza um executável no PATH, respeitando as extensões do sistema.

    Args:
        nome (str): Nome do executável (ex.: "ffmpeg", "yt-dlp").

    Returns:
        str | None: Caminho absoluto do executável, ou None se não encontrado.
    """
    return shutil.which(nome)


def nome_seguro(nome: str, *, limite: int = _LIMITE_NOME_PADRAO) -> str:
    """
    Higieniza um nome vindo de metadados ou do sistema de arquivos.

    Remove caracteres de controle, separadores de caminho e curingas do
    Windows, colapsa espaços repetidos e elimina pontos/espaços nas bordas
    (que criariam nomes ocultos ou inválidos). Letras Unicode são preservadas
    para manter nomes em português legíveis.

    Args:
        nome (str): Nome bruto (ex.: título de uma mídia baixada).
        limite (int): Tamanho máximo em caracteres. Padrão 120.

    Returns:
        str: Nome seguro, nunca vazio (usa "arquivo" como reserva).

    Raises:
        ValueError: Se ``limite`` não for positivo.
    """
    if limite <= 0:
        raise ValueError(f"Limite inválido para nome de arquivo: {limite}.")

    # NFC mantém acentos em uma única representação determinística; os
    # caracteres proibidos são substituídos (não removidos) para preservar a
    # legibilidade e evitar que duas entradas diferentes colidam silenciosamente.
    limpo = unicodedata.normalize("NFC", nome or "")
    limpo = _CARACTERES_INSEGUROS.sub("_", limpo)
    limpo = " ".join(limpo.split()).strip(" .")
    if not limpo:
        return "arquivo"

    if limpo.split(".", 1)[0].lower() in _NOMES_RESERVADOS_WINDOWS:
        limpo = f"_{limpo}"

    if len(limpo) > limite:
        sufixo = Path(limpo).suffix
        if sufixo and len(sufixo) < limite:
            base = limpo[: limite - len(sufixo)].rstrip(" .")
            limpo = f"{base}{sufixo}"
        else:
            limpo = limpo[:limite].rstrip(" .")

    return limpo or "arquivo"


def sanitizar_nome_arquivo(
    diretorio_destino: str | os.PathLike[str],
    nome_bruto: str,
    *,
    limite: int = _LIMITE_NOME_PADRAO,
) -> Path:
    """
    Converte um nome bruto em caminho seguro dentro da pasta de destino.

    Além de higienizar o nome, resolve o caminho resultante e confere a
    contenção: um nome que tente escapar da pasta (path traversal) ou um
    arquivo existente que seja link simbólico para fora são rejeitados.

    Args:
        diretorio_destino (str | os.PathLike[str]): Pasta onde o arquivo será
            gravado (não precisa existir ainda).
        nome_bruto (str): Nome vindo de metadados ou de outra fonte não confiável.
        limite (int): Tamanho máximo do nome em caracteres. Padrão 120.

    Returns:
        Path: Caminho absoluto e contido na pasta de destino.

    Raises:
        ErroCaminho: Se o destino for inválido ou o caminho escapar da pasta.
        ValueError: Se ``limite`` não for positivo.
    """
    raiz = resolver_caminho(diretorio_destino)
    candidato = (raiz / nome_seguro(nome_bruto, limite=limite)).resolve(strict=False)
    if not candidato.is_relative_to(raiz):
        raise ErroCaminho(
            f"Nome de arquivo bloqueado: '{nome_bruto}' escaparia da pasta "
            f"'{raiz}'."
        )
    return candidato
