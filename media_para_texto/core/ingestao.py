"""
Barreira de ingestão Zero Trust para arquivos locais.

Todo arquivo que entra no programa — mídia, PDF ou legenda — é tratado como
potencialmente malicioso até passar por aqui. A validação é centralizada para
que pipeline, CLI, GUI e download compartilhem exatamente as mesmas regras:

    1. contenção de caminho: o alvo resolvido precisa ficar dentro da raiz
       permitida; links simbólicos que apontam para fora são bloqueados;
    2. existência e tipo: precisa ser um arquivo regular (nunca diretório,
       dispositivo ou FIFO);
    3. tamanho: rejeita arquivo vazio e arquivo acima do teto configurado;
    4. extensão: quando o chamador informa a família aceita;
    5. assinatura binária (magic bytes): o conteúdo precisa corresponder ao
       formato declarado pela extensão, impedindo que um `.mp4` seja, na
       verdade, um executável ou um PDF malformado.

Os tetos são lidos do ambiente a cada chamada (sem estado global mutável):

    MEDIA_PARA_TEXTO_LIMITE_MIDIA_MB  -> padrão 8192 MB (8 GiB)
    MEDIA_PARA_TEXTO_LIMITE_PDF_MB    -> padrão 512 MB

A leitura de assinatura é feita em um único ``read`` de 64 bytes; nenhum
arquivo é carregado por inteiro nesta camada.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

from media_para_texto.core.caminhos import ErroCaminho, resolver_caminho

#: Variável de ambiente com o teto de mídias em megabytes.
VARIAVEL_LIMITE_MIDIA_MB = "MEDIA_PARA_TEXTO_LIMITE_MIDIA_MB"
#: Variável de ambiente com o teto de PDFs em megabytes.
VARIAVEL_LIMITE_PDF_MB = "MEDIA_PARA_TEXTO_LIMITE_PDF_MB"

#: Teto padrão para mídias (8 GiB): cobre aulas longas sem aceitar lixo infinito.
LIMITE_MIDIA_MB_PADRAO = 8 * 1024
#: Teto padrão para PDFs (512 MiB): documentos escaneados raramente passam disso.
LIMITE_PDF_MB_PADRAO = 512

_BYTES_POR_MB = 1024 * 1024
#: Quantidade de bytes lida para conferir a assinatura binária.
_BYTES_CABECALHO = 64


class ErroIngestao(RuntimeError):
    """Arquivo rejeitado pela barreira de ingestão (caminho, tamanho ou assinatura)."""


@dataclass(frozen=True)
class Assinatura:
    """
    Assinatura binária esperada no início de um arquivo.

    Cada parte é um par ``(deslocamento, alternativas)``: o trecho que começa
    no deslocamento precisa ser igual a uma das alternativas. Todas as partes
    precisam casar (útil para formatos com dois marcadores, como RIFF/WAVE).
    Um predicado opcional cobre formatos cujo cabeçalho não é um literal fixo
    (por exemplo, MP3 sem tag ID3, identificado pela sincronia de quadro).

    Atributos:
        descricao (str): Nome legível do formato (usado em mensagens de erro).
        partes (tuple[tuple[int, tuple[bytes, ...]], ...]): Verificações
            posicionais obrigatórias.
        predicado (Callable[[bytes], bool] | None): Verificação adicional
            sobre o cabeçalho completo; None quando não se aplica.
    """

    descricao: str
    partes: tuple[tuple[int, tuple[bytes, ...]], ...]
    predicado: Callable[[bytes], bool] | None = None

    def corresponde(self, cabecalho: bytes) -> bool:
        """
        Informa se um cabeçalho satisfaz a assinatura.

        Args:
            cabecalho (bytes): Primeiros bytes do arquivo (até 64).

        Returns:
            bool: True quando todas as partes e o predicado casam.
        """
        for deslocamento, alternativas in self.partes:
            if not any(
                cabecalho[deslocamento : deslocamento + len(alternativa)]
                == alternativa
                for alternativa in alternativas
            ):
                return False
        if self.predicado is not None and not self.predicado(cabecalho):
            return False
        return True


def _e_mp3(cabecalho: bytes) -> bool:
    """Reconhece MP3 com tag ID3 ou com sincronia de quadro MPEG (0xFFE...)."""
    if cabecalho.startswith(b"ID3"):
        return True
    return len(cabecalho) >= 2 and cabecalho[0] == 0xFF and (cabecalho[1] & 0xE0) == 0xE0


def _e_aac(cabecalho: bytes) -> bool:
    """Reconhece AAC em contêiner ADIF ou em fluxo ADTS (sincronia 0xFFF)."""
    if cabecalho.startswith(b"ADIF"):
        return True
    return len(cabecalho) >= 2 and cabecalho[0] == 0xFF and (cabecalho[1] & 0xF6) == 0xF0


#: Assinaturas por extensão (minúscula, com ponto). Extensões ausentes da
#: tabela não têm assinatura confiável e são validadas apenas por tamanho.
ASSINATURAS_POR_EXTENSAO: dict[str, tuple[Assinatura, ...]] = {
    # Documentos
    ".pdf": (Assinatura("%PDF-", ((0, (b"%PDF-",)),)),),
    # Família MP4/QuickTime (o cabeçalho de tamanho ocupa os 4 primeiros bytes)
    ".mp4": (
        Assinatura(
            "MP4/QuickTime",
            ((4, (b"ftyp", b"moov", b"mdat", b"wide")),),
        ),
    ),
    ".m4v": (
        Assinatura("MP4/QuickTime", ((4, (b"ftyp", b"moov", b"mdat", b"wide")),)),
    ),
    ".m4a": (Assinatura("MP4/M4A", ((4, (b"ftyp", b"moov", b"mdat")),)),),
    ".mov": (
        Assinatura("QuickTime", ((4, (b"ftyp", b"moov", b"mdat", b"wide")),)),
    ),
    ".3gp": (Assinatura("3GPP", ((4, (b"ftyp",)),)),),
    ".3g2": (Assinatura("3GPP2", ((4, (b"ftyp",)),)),),
    # Matroska / WebM (EBML)
    ".mkv": (Assinatura("Matroska", ((0, (b"\x1a\x45\xdf\xa3",)),)),),
    ".webm": (Assinatura("WebM", ((0, (b"\x1a\x45\xdf\xa3",)),)),),
    # AVI (RIFF + tipo "AVI ")
    ".avi": (
        Assinatura(
            "AVI",
            ((0, (b"RIFF",)), (8, (b"AVI ",))),
        ),
    ),
    # WAV (RIFF + tipo "WAVE")
    ".wav": (
        Assinatura(
            "WAV",
            ((0, (b"RIFF",)), (8, (b"WAVE",))),
        ),
    ),
    # Áudio
    ".mp3": (Assinatura("MP3", (), predicado=_e_mp3),),
    ".flac": (Assinatura("FLAC", ((0, (b"fLaC",)),)),),
    ".ogg": (Assinatura("Ogg", ((0, (b"OggS",)),)),),
    ".oga": (Assinatura("Ogg", ((0, (b"OggS",)),)),),
    ".ogv": (Assinatura("Ogg", ((0, (b"OggS",)),)),),
    ".opus": (Assinatura("Ogg/Opus", ((0, (b"OggS",)),)),),
    ".aac": (Assinatura("AAC", (), predicado=_e_aac),),
    ".wma": (
        Assinatura("ASF/WMA", ((0, (b"\x30\x26\xb2\x75\x8e\x66\xcf\x11",)),)),
    ),
    ".wmv": (
        Assinatura("ASF/WMV", ((0, (b"\x30\x26\xb2\x75\x8e\x66\xcf\x11",)),)),
    ),
    ".aiff": (
        Assinatura("AIFF", ((0, (b"FORM",)), (8, (b"AIFF", b"AIFC")))),
    ),
    ".aif": (
        Assinatura("AIFF", ((0, (b"FORM",)), (8, (b"AIFF", b"AIFC")))),
    ),
    ".amr": (Assinatura("AMR", ((0, (b"#!AMR",)),)),),
    ".ape": (Assinatura("Monkey's Audio", ((0, (b"MAC ",)),)),),
    ".wv": (Assinatura("WavPack", ((0, (b"wvpk",)),)),),
    ".dsf": (Assinatura("DSF", ((0, (b"DSD ",)),)),),
    # Vídeo legado
    ".mpg": (
        Assinatura("MPEG-PS", ((0, (b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3")),)),
    ),
    ".mpeg": (
        Assinatura("MPEG-PS", ((0, (b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3")),)),
    ),
    ".flv": (Assinatura("FLV", ((0, (b"FLV",)),)),),
}


def _limite_configurado(variavel: str, padrao_mb: int) -> int:
    """
    Lê um teto em MB do ambiente, validando o valor.

    Args:
        variavel (str): Nome da variável de ambiente.
        padrao_mb (int): Valor padrão em megabytes quando a variável não existe.

    Returns:
        int: Teto em bytes.

    Raises:
        ErroIngestao: Se o valor configurado não for um inteiro positivo.
    """
    valor = os.environ.get(variavel)
    if valor is None or not valor.strip():
        return padrao_mb * _BYTES_POR_MB
    try:
        megabytes = int(valor)
    except ValueError as exc:
        raise ErroIngestao(
            f"{variavel}='{valor}' inválida: informe um número inteiro de megabytes."
        ) from exc
    if megabytes <= 0:
        raise ErroIngestao(
            f"{variavel}='{valor}' inválida: o limite precisa ser maior que zero."
        )
    return megabytes * _BYTES_POR_MB


def limite_midia_bytes() -> int:
    """
    Teto de tamanho para mídias (vídeo/áudio) em bytes.

    Returns:
        int: Limite configurado por ``MEDIA_PARA_TEXTO_LIMITE_MIDIA_MB`` ou o
            padrão de 8 GiB.

    Raises:
        ErroIngestao: Se a variável de ambiente estiver malformada.
    """
    return _limite_configurado(VARIAVEL_LIMITE_MIDIA_MB, LIMITE_MIDIA_MB_PADRAO)


def limite_pdf_bytes() -> int:
    """
    Teto de tamanho para PDFs em bytes.

    Returns:
        int: Limite configurado por ``MEDIA_PARA_TEXTO_LIMITE_PDF_MB`` ou o
            padrão de 512 MiB.

    Raises:
        ErroIngestao: Se a variável de ambiente estiver malformada.
    """
    return _limite_configurado(VARIAVEL_LIMITE_PDF_MB, LIMITE_PDF_MB_PADRAO)


def _formatar_mb(tamanho_bytes: int) -> str:
    """Formata um tamanho em bytes como megabytes com uma casa decimal."""
    return f"{tamanho_bytes / _BYTES_POR_MB:.1f} MB"


def _conter_na_raiz(caminho: Path, raiz: Path, original: Path) -> None:
    """
    Garante que o caminho resolvido não escapa da raiz permitida.

    Args:
        caminho (Path): Caminho já resolvido.
        raiz (Path): Raiz resolvida permitida.
        original (Path): Caminho informado pelo usuário (para a mensagem).

    Raises:
        ErroIngestao: Se o caminho estiver fora da raiz (path traversal ou
            link simbólico externo).
    """
    if caminho.is_relative_to(raiz):
        return
    raise ErroIngestao(
        f"Caminho bloqueado: '{original}' resolve para '{caminho}', "
        f"fora da pasta permitida '{raiz}'."
    )


def _validar_extensao(extensao: str, extensoes: Collection[str] | None) -> None:
    """
    Confere se a extensão pertence à família aceita pelo chamador.

    Args:
        extensao (str): Extensão do arquivo (minúscula, com ponto).
        extensoes (Collection[str] | None): Extensões aceitas; None aceita todas.

    Raises:
        ErroIngestao: Se a extensão não estiver na coleção informada.
    """
    if extensoes is None:
        return
    aceitas = {
        item.lower() if item.startswith(".") else f".{item.lower()}"
        for item in extensoes
    }
    if extensao not in aceitas:
        raise ErroIngestao(
            f"Extensão não suportada: '{extensao or '(sem extensão)'}' "
            f"(aceitas: {', '.join(sorted(aceitas))})."
        )


def validar_assinatura(caminho: Path, extensao: str | None = None) -> None:
    """
    Confere os magic bytes do arquivo contra a assinatura da extensão.

    A leitura é limitada a 64 bytes; o restante do arquivo nunca é carregado.
    Extensões sem assinatura conhecida são aceitas (a validação de tamanho e
    de caminho continua valendo).

    Args:
        caminho (Path): Arquivo regular a validar.
        extensao (str | None): Extensão a usar; None deriva de ``caminho``.

    Raises:
        ErroIngestao: Se o cabeçalho não corresponder ao formato declarado ou
            se o arquivo não puder ser lido.
    """
    extensao_normalizada = (extensao or caminho.suffix).lower()
    assinaturas = ASSINATURAS_POR_EXTENSAO.get(extensao_normalizada)
    if not assinaturas:
        return
    try:
        with open(caminho, "rb") as arquivo:
            cabecalho = arquivo.read(_BYTES_CABECALHO)
    except OSError as exc:
        raise ErroIngestao(
            f"Não foi possível ler o cabeçalho de '{caminho.name}': {exc}"
        ) from exc
    if any(assinatura.corresponde(cabecalho) for assinatura in assinaturas):
        return
    descricoes = " ou ".join(assinatura.descricao for assinatura in assinaturas)
    raise ErroIngestao(
        f"Assinatura inválida para '{caminho.name}': o conteúdo não corresponde "
        f"a um arquivo {descricoes} ({extensao_normalizada})."
    )


def validar_arquivo(
    caminho: str | os.PathLike[str],
    *,
    raiz: str | os.PathLike[str] | None = None,
    extensoes: Collection[str] | None = None,
    limite_bytes: int | None = None,
    exigir_assinatura: bool = True,
    bloquear_symlink_externo: bool = True,
) -> Path:
    """
    Aplica a barreira Zero Trust completa a um arquivo de entrada.

    Args:
        caminho (str | os.PathLike[str]): Arquivo informado pelo usuário.
        raiz (str | os.PathLike[str] | None): Pasta permitida. None usa a pasta
            do próprio arquivo como raiz (bloqueia links simbólicos externos).
        extensoes (Collection[str] | None): Extensões aceitas (com ou sem
            ponto); None aceita qualquer extensão.
        limite_bytes (int | None): Teto de tamanho em bytes. None usa o teto
            de mídia configurado (``limite_midia_bytes``).
        exigir_assinatura (bool): Se True (padrão), confere os magic bytes.
        bloquear_symlink_externo (bool): Se True (padrão), rejeita links
            simbólicos cujo alvo resolvido saia da raiz permitida.

    Returns:
        Path: Caminho absoluto, resolvido e validado, pronto para uso.

    Raises:
        ErroIngestao: Se o caminho não existir, não for arquivo regular, estiver
            vazio, exceder o teto, tiver extensão não aceita, apontar para fora
            da raiz ou não corresponder à assinatura do formato.
    """
    original = Path(caminho).expanduser()
    try:
        resolvido = resolver_caminho(original)
    except ErroCaminho as exc:
        raise ErroIngestao(str(exc)) from exc

    # Raiz de confiança: explícita quando o chamador informa; caso contrário, a
    # pasta do próprio arquivo. Assim, um symlink que aponte para fora dela é
    # rejeitado mesmo quando o usuário passou um caminho avulso.
    if raiz is not None:
        try:
            raiz_resolvida = resolver_caminho(raiz)
        except ErroCaminho as exc:
            raise ErroIngestao(str(exc)) from exc
        _conter_na_raiz(resolvido, raiz_resolvida, original)
    elif bloquear_symlink_externo and original.is_symlink():
        raiz_do_arquivo = resolver_caminho(original.parent)
        _conter_na_raiz(resolvido, raiz_do_arquivo, original)

    if not resolvido.exists():
        raise ErroIngestao(f"Arquivo não encontrado: '{original}'.")
    if not resolvido.is_file():
        raise ErroIngestao(f"Não é um arquivo regular: '{original}'.")

    extensao = resolvido.suffix.lower()
    _validar_extensao(extensao, extensoes)

    try:
        tamanho = resolvido.stat().st_size
    except OSError as exc:
        raise ErroIngestao(
            f"Não foi possível consultar o tamanho de '{original}': {exc}"
        ) from exc
    if tamanho <= 0:
        raise ErroIngestao(f"Arquivo vazio: '{resolvido.name}'.")
    teto = limite_midia_bytes() if limite_bytes is None else limite_bytes
    if tamanho > teto:
        raise ErroIngestao(
            f"Arquivo acima do limite: '{resolvido.name}' tem "
            f"{_formatar_mb(tamanho)} (teto: {_formatar_mb(teto)})."
        )

    if exigir_assinatura:
        validar_assinatura(resolvido, extensao)

    return resolvido
