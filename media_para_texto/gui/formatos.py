"""
Formatos de mídia oferecidos pelo seletor da interface gráfica.

Cada opção do seletor corresponde a um formato final: vídeo completo (mp4,
mkv, webm, mov), GIF animado (convertido a partir do vídeo baixado) ou apenas
a faixa de áudio (mp3, wav, m4a, opus, flac). O módulo é puro (sem widgets): a
janela exibe os rótulos e o trabalhador consome tipo/extensão para escolher a
função de download/conversão e o formato repassado ao backend.
"""

from __future__ import annotations

from dataclasses import dataclass

# Tipos de mídia reconhecidos pelo trabalhador (selecionam a função de
# download correspondente: baixar_midia, baixar_midia_apenas_audio ou a
# conversão do vídeo baixado em GIF animado).
TIPO_VIDEO = "video"
TIPO_AUDIO = "audio"
TIPO_GIF = "gif"


@dataclass(frozen=True)
class FormatoMidia:
    """
    Opção do seletor de tipo de mídia.

    Atributos:
        rotulo (str): Texto exibido no seletor (ex.: "Apenas Áudio (WAV)").
        tipo (str): "video" (mídia completa), "audio" (apenas a faixa de áudio)
            ou "gif" (vídeo convertido em GIF animado).
        extensao (str): Formato final do arquivo (ex.: "mp4", "wav", "gif").
    """

    rotulo: str
    tipo: str
    extensao: str


# Ordem de exibição: vídeo primeiro (padrão do rascunho) e depois os áudios,
# com os formatos mais usados no topo.
FORMATOS: tuple[FormatoMidia, ...] = (
    FormatoMidia("Vídeo Completo (MP4)", TIPO_VIDEO, "mp4"),
    FormatoMidia("Vídeo Completo (MKV)", TIPO_VIDEO, "mkv"),
    FormatoMidia("Vídeo Completo (WEBM)", TIPO_VIDEO, "webm"),
    FormatoMidia("Vídeo Completo (MOV)", TIPO_VIDEO, "mov"),
    FormatoMidia("GIF Animado (WhatsApp)", TIPO_GIF, "gif"),
    FormatoMidia("Apenas Áudio (MP3)", TIPO_AUDIO, "mp3"),
    FormatoMidia("Apenas Áudio (WAV)", TIPO_AUDIO, "wav"),
    FormatoMidia("Apenas Áudio (M4A)", TIPO_AUDIO, "m4a"),
    FormatoMidia("Apenas Áudio (OPUS)", TIPO_AUDIO, "opus"),
    FormatoMidia("Apenas Áudio (FLAC)", TIPO_AUDIO, "flac"),
)

#: Opção inicial do seletor (mantém o comportamento padrão da CLI/GUI: MP4).
FORMATO_PADRAO = FORMATOS[0]


def formato_por_rotulo(rotulo: str) -> FormatoMidia:
    """
    Resolve a opção do seletor a partir do rótulo exibido.

    Args:
        rotulo (str): Texto da opção (ex.: "Apenas Áudio (WAV)").

    Returns:
        FormatoMidia: Opção correspondente.

    Raises:
        ValueError: Se o rótulo não corresponder a nenhum formato conhecido.
    """
    for formato in FORMATOS:
        if formato.rotulo == rotulo:
            return formato
    raise ValueError(f"Formato de mídia desconhecido: '{rotulo}'.")
