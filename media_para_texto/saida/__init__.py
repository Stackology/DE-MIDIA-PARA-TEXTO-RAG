"""
Domínio de saída: os arquivos gerados a partir da transcrição.

Reúne as responsabilidades do domínio, cada uma em seu módulo:
    - timestamps: formatação de [MM:SS], durações e timestamps SRT;
    - blocos:     agrupamento de segmentos em blocos para RAG;
    - markdown:   documento .md com cabeçalho e blocos [MM:SS];
    - srt:        legendas .srt (uma entrada por segmento);
    - arquivos:   gravação em disco (UTF-8, LF — sempre determinística).

Fachada do domínio: importe sempre a partir daqui
(ex.: `from media_para_texto.saida import gerar_markdown`).
"""

from __future__ import annotations

from media_para_texto.saida.arquivos import gravar_arquivo_texto
from media_para_texto.saida.blocos import Bloco, agrupar_segmentos
from media_para_texto.saida.markdown import (
    MetadadosTranscricao,
    construir_metadados,
    gerar_markdown,
)
from media_para_texto.saida.srt import gerar_srt
from media_para_texto.saida.timestamps import (
    formatar_duracao,
    formatar_timestamp_mmss,
    formatar_timestamp_srt,
)

__all__ = [
    "Bloco",
    "MetadadosTranscricao",
    "agrupar_segmentos",
    "construir_metadados",
    "formatar_duracao",
    "formatar_timestamp_mmss",
    "formatar_timestamp_srt",
    "gerar_markdown",
    "gerar_srt",
    "gravar_arquivo_texto",
]
