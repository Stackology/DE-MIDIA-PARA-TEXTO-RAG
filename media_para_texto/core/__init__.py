"""
Camada de chamadas de sistema do projeto (subprocess seguro).

Único ponto do programa que cria processos externos: FFmpeg, ffprobe, yt-dlp e
whisper.cpp. Reúne execução síncrona/assíncrona, leitura de saída em UTF-8 em
tempo real, exceções personalizadas e utilitários de caminhos multiplataforma.

Também abriga o processamento de PDFs (``pdf_processor``): extração de texto e
exportação para .txt/.md, 100% local e sem interface gráfica, e a auditoria de
memória (``memoria``): medição de RAM por função/módulo com ``tracemalloc``.

Fachada do domínio: importe sempre a partir daqui
(ex.: `from media_para_texto.core import executar_ffmpeg`).
"""

from __future__ import annotations

from media_para_texto.core.caminhos import (
    ErroCaminho,
    caminho_para_argumento,
    localizar_executavel,
    nome_seguro,
    preparar_diretorio,
    resolver_caminho,
    sanitizar_nome_arquivo,
)
from media_para_texto.core.escrita import abrir_texto_atomico, gravar_texto_atomico
from media_para_texto.core.excecoes import (
    ErroComando,
    ErroComandoFalhou,
    ErroComandoInvalido,
    ErroExecutavelNaoEncontrado,
    ErroTempoEsgotado,
)
from media_para_texto.core.ingestao import (
    ASSINATURAS_POR_EXTENSAO,
    Assinatura,
    ErroIngestao,
    limite_midia_bytes,
    limite_pdf_bytes,
    validar_arquivo,
    validar_assinatura,
)
from media_para_texto.core.executaveis import (
    FFMPEG,
    FFPROBE,
    YTDLP,
    executar_ffmpeg,
    executar_ffprobe,
    executar_ytdlp,
)
from media_para_texto.core.memoria import (
    FLAG_AUDITORIA_MEMORIA,
    AlocacaoMemoria,
    MedicaoMemoria,
    RelatorioMemoria,
    auditoria_ativa,
    auditoria_memoria,
    deve_auditar_memoria,
    formatar_bytes,
    medir_memoria,
    medidor_memoria,
    memoria_rss,
    pico_rss,
)
from media_para_texto.core.pdf_processor import (
    FORMATO_MD,
    FORMATO_TXT,
    FORMATOS_PDF,
    STATUS_ERRO,
    STATUS_OK,
    STATUS_PULADO,
    STATUS_SEM_TEXTO,
    ErroProcessamentoPdf,
    ExtracaoPdf,
    PaginaPdf,
    ResultadoPdf,
    extrair_paginas,
    iterar_paginas,
    motor_pdf_disponivel,
    processar_pdf,
    texto_para_markdown,
    texto_para_txt,
)
from media_para_texto.core.processos import (
    CODIFICACAO_SAIDA,
    TIMEOUT_PADRAO_SEGUNDOS,
    ResultadoComando,
    executar_comando,
    executar_comando_async,
)
from media_para_texto.core.recursos import caminho_recurso, diretorio_recurso

__all__ = [
    "ASSINATURAS_POR_EXTENSAO",
    "CODIFICACAO_SAIDA",
    "FFMPEG",
    "FFPROBE",
    "FLAG_AUDITORIA_MEMORIA",
    "FORMATO_MD",
    "FORMATO_TXT",
    "FORMATOS_PDF",
    "STATUS_ERRO",
    "STATUS_OK",
    "STATUS_PULADO",
    "STATUS_SEM_TEXTO",
    "TIMEOUT_PADRAO_SEGUNDOS",
    "YTDLP",
    "AlocacaoMemoria",
    "Assinatura",
    "ErroCaminho",
    "ErroComando",
    "ErroComandoFalhou",
    "ErroComandoInvalido",
    "ErroExecutavelNaoEncontrado",
    "ErroIngestao",
    "ErroProcessamentoPdf",
    "ErroTempoEsgotado",
    "ExtracaoPdf",
    "MedicaoMemoria",
    "PaginaPdf",
    "RelatorioMemoria",
    "ResultadoComando",
    "ResultadoPdf",
    "abrir_texto_atomico",
    "auditoria_ativa",
    "auditoria_memoria",
    "caminho_para_argumento",
    "caminho_recurso",
    "deve_auditar_memoria",
    "diretorio_recurso",
    "executar_comando",
    "executar_comando_async",
    "executar_ffmpeg",
    "executar_ffprobe",
    "executar_ytdlp",
    "extrair_paginas",
    "formatar_bytes",
    "gravar_texto_atomico",
    "iterar_paginas",
    "limite_midia_bytes",
    "limite_pdf_bytes",
    "localizar_executavel",
    "medidor_memoria",
    "medir_memoria",
    "memoria_rss",
    "motor_pdf_disponivel",
    "nome_seguro",
    "pico_rss",
    "preparar_diretorio",
    "processar_pdf",
    "resolver_caminho",
    "sanitizar_nome_arquivo",
    "texto_para_markdown",
    "texto_para_txt",
    "validar_arquivo",
    "validar_assinatura",
]
