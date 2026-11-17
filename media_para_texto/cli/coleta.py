"""
Coleta das origens de mídia e validação do idioma.

Resolve a entrada escolhida pelo usuário — URL (download delegado ao módulo
media_para_texto.download), arquivo local, pasta ou caminho posicional — em
uma lista de mídias a processar, aplicando as validações de uso (exclusão
mútua de entradas). Nenhum detalhe do yt-dlp vive aqui: a CLI apenas
informa a pasta de destino e recebe os caminhos de volta.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

from media_para_texto.cli.codigos_saida import EXIT_FALHA, EXIT_USO
from media_para_texto.download import baixar_midia
from media_para_texto.extracao import descobrir_midias, e_midia_suportada

# Pasta padrão onde a CLI grava os downloads (relativa ao diretório de
# execução), conforme o fluxo definido no projeto. A escolha do destino é
# daqui — o módulo de download apenas recebe o diretório e devolve os caminhos.
PASTA_DOWNLOADS = Path("temp_downloads")

#: Variável de ambiente que sobrescreve a pasta padrão de downloads.
VARIAVEL_PASTA_DOWNLOADS = "MEDIA_PARA_TEXTO_DOWNLOADS"


def resolver_pasta_downloads() -> Path:
    """
    Resolve a pasta de downloads da CLI.

    O padrão do projeto é ``temp_downloads`` ao lado do diretório de execução,
    mas o usuário pode apontar outro local (ex.: disco com mais espaço) via
    ``MEDIA_PARA_TEXTO_DOWNLOADS``, sem editar código.

    Returns:
        Path: Pasta de destino, com ``~`` expandido.
    """
    valor = os.environ.get(VARIAVEL_PASTA_DOWNLOADS)
    return Path(valor).expanduser() if valor else PASTA_DOWNLOADS


def normalizar_idioma(valor: str, parser: argparse.ArgumentParser) -> str | None:
    """
    Valida e converte o idioma informado para o formato do motor.

    Args:
        valor (str): Valor informado (ex.: "pt", "PT" ou "auto").
        parser (argparse.ArgumentParser): Parser para reportar erro de uso.

    Returns:
        str | None: Código ISO minúsculo, ou None quando "auto" (detecção automática).
    """
    valor = valor.strip().lower()
    if valor == "auto":
        return None
    if not re.fullmatch(r"[a-z]{2}", valor):
        parser.error(
            "--idioma deve ser um código ISO de 2 letras (ex.: pt, en) ou 'auto'."
        )
    return valor


def coletar_midias(
    argumentos: argparse.Namespace,
    parser: argparse.ArgumentParser,
) -> tuple[list[Path], bool]:
    """
    Resolve as origens de mídia conforme os argumentos de entrada.

    Aceita exatamente uma das entradas: --url (download via yt-dlp), --arquivo
    ou o caminho posicional (arquivo/pasta local).

    Args:
        argumentos (argparse.Namespace): Argumentos já validados.
        parser (argparse.ArgumentParser): Parser para reportar erro de uso.

    Returns:
        tuple[list[Path], bool]: Par (lista de mídias a processar, vieram_de_download).

    Raises:
        ErroDownload: Quando o download da URL falhar (propagada ao chamador).
        SystemExit: Quando a entrada for inválida ou inexistente (códigos 1/2,
            mesmo comportamento do parser.error do argparse).
    """
    entradas_informadas = [
        bool(argumentos.url),
        bool(argumentos.arquivo),
        bool(argumentos.origem),
    ]
    if sum(entradas_informadas) > 1:
        parser.error("informe apenas uma entrada: --url, --arquivo ou o caminho posicional.")
    if not any(entradas_informadas):
        parser.error("informe uma entrada: --url LINK, --arquivo CAMINHO (ou use --diagnostico).")

    if argumentos.url:
        print(f"Baixando mídia de: {argumentos.url}")
        midias = baixar_midia(argumentos.url, resolver_pasta_downloads())
        for caminho in midias:
            print(f"  baixado: {caminho}")
        return midias, True

    origem = (argumentos.arquivo or argumentos.origem).expanduser()
    if not origem.exists():
        print(f"Erro: origem não encontrada: '{origem}'", file=sys.stderr)
        raise SystemExit(EXIT_USO)

    if origem.is_dir():
        midias = descobrir_midias(origem, recursivo=argumentos.recursivo)
        if not midias:
            print(
                f"Nenhuma mídia suportada encontrada em '{origem}'"
                + (" (varredura recursiva)" if argumentos.recursivo else "")
                + ".",
                file=sys.stderr,
            )
            raise SystemExit(EXIT_FALHA)
        return midias, False

    if not e_midia_suportada(origem):
        print(
            f"Erro: arquivo não suportado: '{origem.name}'. "
            "Formatos: vídeo (mp4, mkv, mov, avi, webm...) e áudio (mp3, wav, flac, m4a...).",
            file=sys.stderr,
        )
        raise SystemExit(EXIT_USO)
    return [origem], False
