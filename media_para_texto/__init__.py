"""
Conversor de Mídia para Texto & Downloader (RAG) — pacote principal.

Fachada pública do programa: importa e reexporta a API estável dos domínios
para que aplicações, GUIs e scripts consumam um único ponto de entrada
(ex.: `from media_para_texto import processar_lote`).

Organização por domínio (detalhes no README):
    cli/         -> interface de linha de comando;
    configuracao -> parâmetros finos de motor/dispositivo/precisão;
    core/        -> chamadas de sistema (subprocess), UTF-8 e caminhos;
    download     -> download de mídias por URL (yt-dlp);
    extracao/    -> descoberta, extração de áudio (FFmpeg) e inspeção (ffprobe);
    gui/         -> interface gráfica (customtkinter), camada de visualização;
    gui2/        -> nova interface gráfica (Flet), em migração;
    transcricao/ -> motores STT plugáveis (faster-whisper, whisper.cpp);
    saida/       -> Markdown, SRT, blocos RAG e gravação de arquivos;
    legenda      -> queima de legendas no vídeo (FFmpeg/libass);
    hardware     -> detecção de GPU/CUDA e CPU;
    pipeline     -> orquestração do fluxo completo;
    preferencias -> persistência das escolhas de hardware do painel avançado.
"""

from media_para_texto.configuracao import ConfiguracaoAvancada
from media_para_texto.core import (
    ErroComando,
    ErroComandoFalhou,
    ErroComandoInvalido,
    ErroExecutavelNaoEncontrado,
    ErroTempoEsgotado,
    ResultadoComando,
    executar_comando,
    executar_comando_async,
    executar_ffmpeg,
    executar_ffprobe,
    executar_ytdlp,
)
from media_para_texto.download import (
    ErroDownload,
    baixar_midia,
    baixar_midia_apenas_audio,
    versao_ytdlp,
)
from media_para_texto.extracao import (
    descobrir_midias,
    extrair_audio,
    obter_duracao,
    tem_fluxo_video,
)
from media_para_texto.hardware import AmbienteHardware, detectar_ambiente
from media_para_texto.legenda import ErroLegenda, queimar_legendas
from media_para_texto.pipeline import OpcoesSaida, processar_arquivo, processar_lote
from media_para_texto.saida import Bloco, gerar_markdown, gerar_srt
from media_para_texto.transcricao import (
    MotorTranscricao,
    OpcoesMotor,
    ResultadoTranscricao,
    Segmento,
    criar_motor,
)
from media_para_texto.versao import __versao__

__all__ = [
    "AmbienteHardware",
    "Bloco",
    "ConfiguracaoAvancada",
    "ErroComando",
    "ErroComandoFalhou",
    "ErroComandoInvalido",
    "ErroDownload",
    "ErroExecutavelNaoEncontrado",
    "ErroLegenda",
    "ErroTempoEsgotado",
    "MotorTranscricao",
    "OpcoesMotor",
    "OpcoesSaida",
    "ResultadoComando",
    "ResultadoTranscricao",
    "Segmento",
    "__versao__",
    "baixar_midia",
    "baixar_midia_apenas_audio",
    "criar_motor",
    "descobrir_midias",
    "detectar_ambiente",
    "executar_comando",
    "executar_comando_async",
    "executar_ffmpeg",
    "executar_ffprobe",
    "executar_ytdlp",
    "extrair_audio",
    "gerar_markdown",
    "gerar_srt",
    "obter_duracao",
    "processar_arquivo",
    "processar_lote",
    "queimar_legendas",
    "tem_fluxo_video",
    "versao_ytdlp",
]
