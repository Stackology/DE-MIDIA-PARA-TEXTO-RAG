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
(baixar_midia_apenas_audio, usado pela GUI para downloads mais leves). Ambos
aceitam o formato final (vídeo: mp4/mkv/webm/mov; áudio: mp3/wav/m4a/opus/
flac) e um callback opcional de progresso (fração 0..1), consumido pela barra
de progresso da GUI.

A escolha da pasta de destino é do orquestrador (CLI/pipeline/GUI): ele apenas
invoca baixar_midia() e recebe os caminhos de volta. O import da biblioteca é
adiado para dentro das funções — o restante do programa funciona mesmo sem
yt-dlp instalado (o diagnóstico reporta a ausência via versao_ytdlp()).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from media_para_texto.core.memoria import medir_memoria
from media_para_texto.utils import truncar_texto

# Variável de ambiente opcional com o caminho de um arquivo de cookies exportado
# do navegador (formato Netscape), para plataformas que exigem autenticação.
VARIAVEL_COOKIES = "YTDLP_COOKIES"

# Limite de caracteres do título no nome do arquivo: evita nomes extremamente
# longos que ultrapassem limites de sistemas de arquivos.
_LIMITE_TITULO = 80

# Formatos finais aceitos em cada modo (valores repassados ao yt-dlp/FFmpeg).
FORMATOS_VIDEO: tuple[str, ...] = ("mp4", "mkv", "webm", "mov")
FORMATOS_AUDIO: tuple[str, ...] = ("mp3", "wav", "m4a", "opus", "flac")

# Formatos de áudio com perda: recebem taxa de bits fixa na conversão.
_AUDIO_COM_PERDA = frozenset({"mp3", "m4a", "opus"})


class ErroDownload(RuntimeError):
    """Erro de download de mídia (yt-dlp ausente, URL inválida, falha de rede)."""


def _validar_url(url: str) -> str:
    """
    Valida a URL antes de entregá-la ao yt-dlp.

    Apenas HTTP/HTTPS com host são aceitos: esquemas locais (``file:``,
    ``data:``) e protocolos arbitrários poderiam fazer o yt-dlp ler arquivos
    locais ou acionar handlers inesperados. A validação é feita antes do
    import da biblioteca, para falhar cedo e sem rede.

    Args:
        url (str): Endereço informado pelo usuário.

    Returns:
        str: URL normalizada (sem espaços nas bordas).

    Raises:
        ErroDownload: Se a URL for vazia, não tiver host ou usar esquema
            diferente de http/https.
    """
    valor = (url or "").strip()
    if not valor:
        raise ErroDownload("URL vazia: informe um endereço http(s) válido.")
    partes = urlsplit(valor)
    if partes.scheme.lower() not in {"http", "https"} or not partes.netloc:
        raise ErroDownload(
            "URL inválida: apenas endereços http(s) são aceitos "
            f"(recebido: '{truncar_texto(valor, limite=120)}')."
        )
    return valor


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


def _montar_opcoes(destino: Path, formato_video: str = "mp4") -> dict[str, Any]:
    """
    Monta as opções do yt-dlp para o download.

    Args de configuração:
        - outtmpl    -> nome do arquivo baseado no título da mídia (sanitizado
                        pelo próprio yt-dlp), limitado a 80 caracteres;
        - restrictfilenames / windowsfilenames -> o título vindo de metadados
                        é reduzido a ASCII seguro e a nomes portáveis, sem
                        separadores de caminho (defesa contra path traversal);
        - format     -> melhor vídeo+áudio combinados (necessário quando houver
                        queima de legendas; o áudio embutido serve à transcrição);
        - merge_output_format -> o resultado é unificado no formato de vídeo
                        pedido (mp4/mkv/webm/mov);
        - socket_timeout / retries / fragment_retries -> limites rígidos de
                        rede, para que uma conexão travada não bloqueie o
                        processo indefinidamente;
        - cookiefile -> cookies do navegador (quando YTDLP_COOKIES estiver
                        definida), para plataformas que exigem autenticação.

    Args:
        destino (Path): Pasta de destino dos arquivos baixados.
        formato_video (str): Formato final do vídeo (padrão "mp4").

    Returns:
        dict[str, Any]: Opções prontas para yt_dlp.YoutubeDL.

    Raises:
        ErroDownload: Se o arquivo de cookies configurado não existir ou o
            formato de vídeo pedido não for suportado.
    """
    if formato_video not in FORMATOS_VIDEO:
        raise ErroDownload(
            f"Formato de vídeo não suportado: '{formato_video}' "
            f"(aceitos: {', '.join(FORMATOS_VIDEO)})."
        )
    opcoes: dict[str, Any] = {
        # Nome determinístico e seguro derivado do título da mídia.
        "outtmpl": str(destino / f"%(title).{_LIMITE_TITULO}s.%(ext)s"),
        # Metadados não são confiáveis: força ASCII, sem espaços nem
        # separadores de caminho (path traversal via título malicioso).
        "restrictfilenames": True,
        "windowsfilenames": True,
        "format": "bv*+ba/b",
        "merge_output_format": formato_video,
        # Progresso do download exibido no terminal (feedback ao usuário).
        "quiet": False,
        "noprogress": False,
        "noplaylist": False,
        # Limites rígidos de rede: uma conexão morta não trava o processo.
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
    }

    cookies = _caminho_cookies()
    if cookies is not None:
        opcoes["cookiefile"] = str(cookies)

    return opcoes


def _criar_hook_progresso(
    ao_progresso: Callable[[float], None],
) -> Callable[[dict[str, Any]], None]:
    """
    Cria o hook de progresso do yt-dlp que reporta a fração baixada.

    O yt-dlp chama o hook repetidamente durante o download com um dicionário
    contendo status e bytes; a fração é calculada sobre o total conhecido
    (real ou estimado) e repassada ao callback — que roda no fio do próprio
    download (a GUI apenas enfileira a atualização de tela).

    Args:
        ao_progresso (Callable[[float], None]): Callback que recebe a fração
            baixada (0.0 a 1.0).

    Returns:
        Callable[[dict[str, Any]], None]: Hook no formato aceito por
            yt_dlp.YoutubeDL (chave "progress_hooks").
    """

    def _hook(dados: dict[str, Any]) -> None:
        if dados.get("status") != "downloading":
            return
        total = dados.get("total_bytes") or dados.get("total_bytes_estimate")
        baixado = dados.get("downloaded_bytes") or 0
        if total:
            ao_progresso(min(baixado / total, 1.0))

    return _hook


@medir_memoria
def baixar_midia(
    url: str,
    destino: Path,
    formato_video: str = "mp4",
    *,
    ao_progresso: Callable[[float], None] | None = None,
) -> list[Path]:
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
        formato_video (str): Formato final do vídeo (mp4, mkv, webm ou mov;
            padrão "mp4").
        ao_progresso (Callable[[float], None] | None): Callback opcional de
            progresso (fração baixada de 0 a 1). Padrão None (sem notificações).

    Returns:
        list[Path]: Caminhos dos arquivos baixados (um por mídia da URL).

    Raises:
        ErroDownload: Se o yt-dlp não estiver instalado, a pasta de destino for
            inacessível, a URL não for http(s) ou o download falhar (rede,
            restrição da plataforma, etc.).
    """
    url = _validar_url(url)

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
    opcoes = _montar_opcoes(destino, formato_video)
    if ao_progresso is not None:
        opcoes["progress_hooks"] = [_criar_hook_progresso(ao_progresso)]

    try:
        with yt_dlp.YoutubeDL(opcoes) as downloader:
            informacao = downloader.extract_info(url, download=True)
    except Exception as exc:
        raise ErroDownload(
            f"Falha ao baixar '{truncar_texto(url, limite=120)}': "
            f"{truncar_texto(str(exc), limite=400)}"
        ) from exc

    return extrair_caminhos_baixados(informacao, destino)


def _montar_opcoes_apenas_audio(
    destino: Path, formato_audio: str = "mp3"
) -> dict[str, Any]:
    """
    Monta as opções do yt-dlp para o download apenas de áudio.

    Parte das opções comuns (nome do arquivo, cookies) e troca apenas o que é
    específico do tipo de mídia, mantendo os dois modos coerentes entre si:
        - format         -> melhor faixa de áudio disponível (sem vídeo);
        - postprocessors -> extração/conversão para o formato pedido
                            (mp3, wav, m4a, opus ou flac) via FFmpeg. Formatos
                            com perda recebem taxa de bits fixa (192 kbps);
                            os sem perda (wav/flac) preservam a qualidade.

    Args:
        destino (Path): Pasta de destino dos arquivos baixados.
        formato_audio (str): Formato final do áudio (padrão "mp3").

    Returns:
        dict[str, Any]: Opções prontas para yt_dlp.YoutubeDL.

    Raises:
        ErroDownload: Se o arquivo de cookies configurado não existir ou o
            formato de áudio pedido não for suportado.
    """
    if formato_audio not in FORMATOS_AUDIO:
        raise ErroDownload(
            f"Formato de áudio não suportado: '{formato_audio}' "
            f"(aceitos: {', '.join(FORMATOS_AUDIO)})."
        )
    opcoes = _montar_opcoes(destino)
    opcoes["format"] = "ba/b"
    opcoes.pop("merge_output_format", None)  # Sem vídeo: nada a unificar.
    postprocessador: dict[str, Any] = {
        "key": "FFmpegExtractAudio",
        "preferredcodec": formato_audio,
    }
    if formato_audio in _AUDIO_COM_PERDA:
        postprocessador["preferredquality"] = "192"
    opcoes["postprocessors"] = [postprocessador]
    return opcoes


def baixar_midia_apenas_audio(
    url: str,
    destino: Path,
    formato_audio: str = "mp3",
    *,
    ao_progresso: Callable[[float], None] | None = None,
) -> list[Path]:
    """
    Baixa apenas a faixa de áudio da mídia, convertida para o formato pedido.

    Mesmo contrato de baixar_midia — recebe a URL e o diretório de destino,
    devolve os caminhos gravados, encapsulando toda a integração com o
    yt-dlp — mudando apenas a seleção de formato: a melhor faixa de áudio é
    baixada e convertida (MP3, WAV, M4A, OPUS ou FLAC; download bem mais leve,
    sem vídeo), o que basta para a transcrição.

    Args:
        url (str): URL da mídia (YouTube, Instagram, etc.).
        destino (Path): Diretório de destino (criado quando não existir; a
            escolha da pasta cabe ao orquestrador).
        formato_audio (str): Formato final do áudio (padrão "mp3").
        ao_progresso (Callable[[float], None] | None): Callback opcional de
            progresso (fração baixada de 0 a 1). Padrão None (sem notificações).

    Returns:
        list[Path]: Caminhos dos arquivos de áudio baixados (um por mídia da URL).

    Raises:
        ErroDownload: Se o yt-dlp não estiver instalado, a pasta de destino
            for inacessível, a URL não for http(s) ou o download falhar.
    """
    url = _validar_url(url)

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
    opcoes = _montar_opcoes_apenas_audio(destino, formato_audio)
    if ao_progresso is not None:
        opcoes["progress_hooks"] = [_criar_hook_progresso(ao_progresso)]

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
        ErroDownload: Se nenhum arquivo tiver sido baixado ou se o yt-dlp
            declarar um caminho que escape da pasta de destino (metadados
            maliciosos ou comportamento inesperado da biblioteca).
    """
    destino_resolvido = destino.expanduser().resolve(strict=False)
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
            if not caminho.is_file():
                continue
            # Zero Trust: mesmo que o yt-dlp seja confiável, o caminho que ele
            # declara vem de metadados remotos. Só aceita o que está contido.
            if not caminho.resolve(strict=False).is_relative_to(destino_resolvido):
                raise ErroDownload(
                    "Download recusado: o yt-dlp declarou um arquivo fora da "
                    f"pasta de destino ('{caminho}')."
                )
            if caminho not in caminhos:
                caminhos.append(caminho)

    if not caminhos:
        raise ErroDownload(
            "O download concluiu, mas nenhum arquivo foi localizado em "
            f"'{destino}'."
        )
    return caminhos
