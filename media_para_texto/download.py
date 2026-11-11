"""
Download de mídias da internet via yt-dlp.

Único ponto do programa que conhece o yt-dlp: nenhum outro módulo importa a
biblioteca ou lida com seus detalhes (formatos, cookies, metadados extraídos
da URL, resolução dos caminhos pós-mescla). O módulo é autônomo e encapsulado:

    entrada  -> URL da mídia e diretório de destino;
    saída    -> caminhos (Path) dos arquivos gravados em disco;
    erros    -> ErroDownload, com mensagens claras e acionáveis.

Dois modos de download: mídia completa em vídeo (baixar_midia, o padrão da
CLI) ou apenas a faixa de áudio convertida para MP3
(baixar_midia_apenas_audio, usado pela GUI para downloads mais leves).

A escolha da pasta de destino é do orquestrador (CLI/pipeline/GUI): ele apenas
invoca baixar_midia() e recebe os caminhos de volta. O import da biblioteca é
adiado para dentro das funções — o restante do programa funciona mesmo sem
yt-dlp instalado (o diagnóstico reporta a ausência via versao_ytdlp()).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from media_para_texto.utils import truncar_texto

# Variável de ambiente opcional com o caminho de um arquivo de cookies exportado
# do navegador (formato Netscape), para plataformas que exigem autenticação.
VARIAVEL_COOKIES = "YTDLP_COOKIES"

# Limite de caracteres do título no nome do arquivo: evita nomes extremamente
# longos que ultrapassem limites de sistemas de arquivos.
_LIMITE_TITULO = 80


class ErroDownload(RuntimeError):
    """Erro de download de mídia (yt-dlp ausente, URL inválida, falha de rede)."""


def versao_ytdlp() -> str | None:
    """
    Informa a versão da biblioteca yt-dlp instalada.

    Único ponto de consulta à biblioteca fora do download em si (usado pelo
    diagnóstico da CLI); tolera a ausência de instalação devolvendo None.

    Returns:
        str | None: Versão instalada (ex.: "2026.10.26"), ou None quando a
            biblioteca não estiver disponível.
    """
    try:
        import yt_dlp
    except ImportError:
        return None
    try:
        return str(yt_dlp.version.__version__)
    except AttributeError:
        return None


def _caminho_cookies() -> Path | None:
    """
    Resolve o arquivo de cookies configurado pela variável YTDLP_COOKIES.

    Returns:
        Path | None: Caminho do arquivo de cookies (formato Netscape) quando a
            variável estiver definida; None caso contrário.

    Raises:
        ErroDownload: Se a variável estiver definida mas o arquivo não existir
            (falha cedo, com mensagem clara, em vez de erro confuso do yt-dlp).
    """
    valor = os.environ.get(VARIAVEL_COOKIES)
    if not valor:
        return None
    caminho = Path(valor).expanduser()
    if not caminho.is_file():
        raise ErroDownload(
            f"{VARIAVEL_COOKIES}='{valor}' não aponta para um arquivo existente. "
            "Exporte os cookies do navegador (formato Netscape) e informe o caminho."
        )
    return caminho


def _montar_opcoes(destino: Path) -> dict[str, Any]:
    """
    Monta as opções do yt-dlp para o download.

    Args de configuração:
        - outtmpl    -> nome do arquivo baseado no título da mídia (sanitizado
                        pelo próprio yt-dlp), limitado a 80 caracteres;
        - format     -> melhor vídeo+áudio combinados (necessário quando houver
                        queima de legendas; o áudio embutido serve à transcrição);
        - merge_output_format -> o resultado é unificado em .mp4, formato
                        compatível com a etapa de queima de legendas;
        - cookiefile -> cookies do navegador (quando YTDLP_COOKIES estiver
                        definida), para plataformas que exigem autenticação.

    Args:
        destino (Path): Pasta de destino dos arquivos baixados.

    Returns:
        dict[str, Any]: Opções prontas para yt_dlp.YoutubeDL.

    Raises:
        ErroDownload: Se o arquivo de cookies configurado não existir.
    """
    opcoes: dict[str, Any] = {
        # Nome determinístico e seguro derivado do título da mídia.
        "outtmpl": str(destino / f"%(title).{_LIMITE_TITULO}s.%(ext)s"),
        "format": "bv*+ba/b",
        "merge_output_format": "mp4",
        # Progresso do download exibido no terminal (feedback ao usuário).
        "quiet": False,
        "noprogress": False,
        "noplaylist": False,
    }

    cookies = _caminho_cookies()
    if cookies is not None:
        opcoes["cookiefile"] = str(cookies)

    return opcoes


def baixar_midia(url: str, destino: Path) -> list[Path]:
    """
    Baixa a mídia de uma URL usando o yt-dlp (Python API, sem shell).

    Encapsula toda a integração: recebe apenas a URL e o diretório de destino,
    cria a pasta quando necessário, resolve formatos e cookies e devolve os
    caminhos dos arquivos gravados — nada além disso vaza para o chamador.
    Uma única URL pode produzir vários arquivos (playlists).

    Args:
        url (str): URL da mídia (YouTube, Instagram, etc.).
        destino (Path): Diretório de destino dos arquivos baixados (criado
            quando não existir; a escolha da pasta cabe ao orquestrador).

    Returns:
        list[Path]: Caminhos dos arquivos baixados (um por mídia da URL).

    Raises:
        ErroDownload: Se o yt-dlp não estiver instalado, a pasta de destino for
            inacessível, a URL for inválida ou o download falhar (rede,
            restrição da plataforma, etc.).
    """
    try:
        import yt_dlp
    except ImportError as exc:
        raise ErroDownload(
            "Biblioteca 'yt-dlp' não instalada. Instale com:\n"
            "    pip install yt-dlp"
        ) from exc

    destino = destino.expanduser()
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErroDownload(
            f"Pasta de downloads inacessível: '{destino}' ({exc})"
        ) from exc

    # Fora do try do download: falhas de configuração (ex.: cookies ausentes)
    # preservam a mensagem original, sem virar "Falha ao baixar".
    opcoes = _montar_opcoes(destino)

    try:
        with yt_dlp.YoutubeDL(opcoes) as downloader:
            informacao = downloader.extract_info(url, download=True)
    except Exception as exc:
        raise ErroDownload(
            f"Falha ao baixar '{truncar_texto(url, limite=120)}': "
            f"{truncar_texto(str(exc), limite=400)}"
        ) from exc

    return extrair_caminhos_baixados(informacao, destino)


def _montar_opcoes_apenas_audio(destino: Path) -> dict[str, Any]:
    """
    Monta as opções do yt-dlp para o download apenas de áudio (MP3).

    Parte das opções comuns (nome do arquivo, cookies) e troca apenas o que é
    específico do tipo de mídia, mantendo os dois modos coerentes entre si:
        - format         -> melhor faixa de áudio disponível (sem vídeo);
        - postprocessors -> extração/conversão para MP3 via FFmpeg.

    Args:
        destino (Path): Pasta de destino dos arquivos baixados.

    Returns:
        dict[str, Any]: Opções prontas para yt_dlp.YoutubeDL.

    Raises:
        ErroDownload: Se o arquivo de cookies configurado não existir.
    """
    opcoes = _montar_opcoes(destino)
    opcoes["format"] = "ba/b"
    opcoes.pop("merge_output_format", None)  # Sem vídeo: nada a unificar.
    opcoes["postprocessors"] = [
        {
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }
    ]
    return opcoes


def baixar_midia_apenas_audio(url: str, destino: Path) -> list[Path]:
    """
    Baixa apenas a faixa de áudio da mídia, convertida para MP3.

    Mesmo contrato de baixar_midia — recebe a URL e o diretório de destino,
    devolve os caminhos gravados, encapsulando toda a integração com o
    yt-dlp — mudando apenas a seleção de formato: a melhor faixa de áudio é
    baixada e convertida para MP3 (download bem mais leve, sem vídeo), o que
    basta para a transcrição.

    Args:
        url (str): URL da mídia (YouTube, Instagram, etc.).
        destino (Path): Diretório de destino (criado quando não existir; a
            escolha da pasta cabe ao orquestrador).

    Returns:
        list[Path]: Caminhos dos arquivos MP3 baixados (um por mídia da URL).

    Raises:
        ErroDownload: Se o yt-dlp não estiver instalado, a pasta de destino
            for inacessível, a URL for inválida ou o download falhar.
    """
    try:
        import yt_dlp
    except ImportError as exc:
        raise ErroDownload(
            "Biblioteca 'yt-dlp' não instalada. Instale com:\n"
            "    pip install yt-dlp"
        ) from exc

    destino = destino.expanduser()
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ErroDownload(
            f"Pasta de downloads inacessível: '{destino}' ({exc})"
        ) from exc

    # Fora do try do download: falhas de configuração (ex.: cookies ausentes)
    # preservam a mensagem original, sem virar "Falha ao baixar".
    opcoes = _montar_opcoes_apenas_audio(destino)

    try:
        with yt_dlp.YoutubeDL(opcoes) as downloader:
            informacao = downloader.extract_info(url, download=True)
    except Exception as exc:
        raise ErroDownload(
            f"Falha ao baixar '{truncar_texto(url, limite=120)}': "
            f"{truncar_texto(str(exc), limite=400)}"
        ) from exc

    return extrair_caminhos_baixados(informacao, destino)


def _caminhos_declarados(entrada: dict[str, Any]) -> list[str]:
    """
    Coleta os caminhos de arquivos declarados por uma entrada do yt-dlp.

    Ordem de consulta (versões recentes primeiro):
        1. requested_downloads[].filepath -> caminho FINAL, já com merge de
           formatos aplicado (estrutura usada pelas versões atuais);
        2. filepath/_filename/filename da própria entrada -> formas usadas por
           versões mais antigas ou downloads sem pós-processamento.

    Args:
        entrada (dict[str, Any]): Dicionário de uma mídia retornada pelo yt-dlp.

    Returns:
        list[str]: Caminhos declarados (pode ser vazia).
    """
    caminhos: list[str] = []

    for download in entrada.get("requested_downloads") or []:
        for chave in ("filepath", "filename", "_filename"):
            valor = download.get(chave)
            if valor:
                caminhos.append(valor)
                break

    if not caminhos:
        for chave in ("filepath", "_filename", "filename"):
            valor = entrada.get(chave)
            if valor:
                caminhos.append(valor)
                break

    return caminhos


def extrair_caminhos_baixados(informacao: dict[str, Any], destino: Path) -> list[Path]:
    """
    Extrai da estrutura de resposta do yt-dlp os caminhos dos arquivos baixados.

    Trata ambos os casos: mídia única e playlist (múltiplas entradas). Os
    caminhos retornados são sempre de arquivos existentes em disco.

    Args:
        informacao (dict[str, Any]): Dicionário retornado por extract_info(download=True).
        destino (Path): Pasta onde os arquivos foram gravados (usada para
            resolver caminhos relativos informados pelo yt-dlp).

    Returns:
        list[Path]: Caminhos existentes dos arquivos baixados.

    Raises:
        ErroDownload: Se nenhum arquivo tiver sido baixado.
    """
    entradas = informacao.get("entries") or [informacao]

    caminhos: list[Path] = []
    for entrada in entradas:
        if not entrada:
            continue  # Entradas falhas em playlists são ignoradas.
        for caminho_str in _caminhos_declarados(entrada):
            caminho = Path(caminho_str)
            if not caminho.is_file():
                # Caminho relativo ou pré-merge: resolve pelo nome na pasta de destino.
                candidato = destino / caminho.name
                if candidato.is_file():
                    caminho = candidato
            if caminho.is_file() and caminho not in caminhos:
                caminhos.append(caminho)

    if not caminhos:
        raise ErroDownload(
            "O download concluiu, mas nenhum arquivo foi localizado em "
            f"'{destino}'."
        )
    return caminhos
