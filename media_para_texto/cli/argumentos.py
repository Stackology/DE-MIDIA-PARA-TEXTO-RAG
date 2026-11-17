"""
Definição dos argumentos da linha de comando (argparse).

Único lugar onde flags nascem: para adicionar uma opção nova ao programa,
adicione-a aqui (no grupo temático apropriado) e a consuma em
cli/principal.py. Nenhuma lógica de execução vive neste módulo.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from media_para_texto.extracao import LARGURA_PADRAO
from media_para_texto.versao import __versao__


def montar_parser() -> argparse.ArgumentParser:
    """
    Constrói o parser de argumentos da CLI.

    Returns:
        argparse.ArgumentParser: Parser configurado com todos os argumentos.
    """
    parser = argparse.ArgumentParser(
        prog="media-para-texto",
        description=(
            "Conversor local e determinístico de mídia (vídeo/áudio) para texto,\n"
            "com downloader integrado. Baixa mídias via URL (yt-dlp), extrai o áudio\n"
            "com FFmpeg, transcreve com IA local e gera Markdown (.md) com timestamps\n"
            "[MM:SS] e legendas (.srt) para uso em RAG. Opcionalmente queima a legenda\n"
            "no vídeo (--legendar), converte o vídeo em GIF animado (--gif) ou\n"
            "extrai o texto de PDFs (--pdf).\n"
            "100% offline: nenhuma API em nuvem."
        ),
        epilog=(
            "Exemplos:\n"
            "  python main.py --url https://youtu.be/xxxx --pasta-saida ./saida\n"
            "  python main.py --arquivo aula.mp4 --legendar\n"
            "  python main.py --arquivo aula.mp4 --gif\n"
            "  python main.py --url https://youtu.be/xxxx --gif --gif-largura 480\n"
            "  python main.py --pdf documento.pdf --format md --output-dir ./notas\n"
            "  python main.py --arquivo ./gravacoes --pasta-saida ./transcricoes --recursivo\n"
            "  python main.py --url https://youtu.be/xxxx --idioma pt --modelo medium\n"
            "  python main.py --diagnostico\n"
            "  python main.py                        (interface gráfica atual)\n"
            "  python main.py --gui2                 (nova interface em Flet)\n"
            "\n"
            "Uso por pasta (fluxo entrada/transcricoes): ./converter.sh"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    entrada = parser.add_argument_group("entrada (escolha uma)")
    entrada.add_argument(
        "--url",
        default=None,
        metavar="LINK",
        help=(
            "URL da mídia a baixar (YouTube, Instagram, etc. via yt-dlp). "
            "O arquivo é salvo em ./temp_downloads e processado em seguida."
        ),
    )
    entrada.add_argument(
        "--arquivo",
        type=Path,
        default=None,
        metavar="CAMINHO",
        help="Arquivo de mídia local, ou pasta com mídias, a processar.",
    )
    entrada.add_argument(
        "origem",
        nargs="?",
        default=None,
        type=Path,
        metavar="CAMINHO",
        help="Alternativa posicional ao --arquivo (arquivo ou pasta).",
    )

    saida = parser.add_argument_group("saída")
    saida.add_argument(
        "--pasta-saida",
        "-o",
        "--saida",
        "--output-dir",
        dest="pasta_saida",
        type=Path,
        default=None,
        metavar="PASTA",
        help=(
            "Pasta de destino dos arquivos gerados (padrão: ao lado da origem; "
            "no modo --gif: ./midias; no modo --pdf: a pasta do próprio PDF)."
        ),
    )
    saida.add_argument(
        "--legendar",
        action="store_true",
        help=(
            "Queimar a legenda no vídeo via FFmpeg (gera nomedovideo_legendado.mp4). "
            "Requer mídia com vídeo; o .srt também é gravado."
        ),
    )

    gif = parser.add_argument_group("GIF animado")
    gif.add_argument(
        "--gif",
        action="store_true",
        help=(
            "Converter a mídia em GIF animado em vez de transcrever: mantém o FPS "
            "original, aplica largura de 320 px (ajustável) e paleta otimizada. "
            "Saída em ./midias (ou --pasta-saida)."
        ),
    )
    gif.add_argument(
        "--gif-largura",
        type=int,
        default=LARGURA_PADRAO,
        metavar="PX",
        help=f"Largura do GIF em pixels (padrão: {LARGURA_PADRAO}).",
    )

    pdf = parser.add_argument_group("PDF")
    pdf.add_argument(
        "--pdf",
        type=Path,
        default=None,
        metavar="CAMINHO",
        help=(
            "Processar um PDF (texto) em .txt ou .md, em vez de transcrever "
            "mídia. Aceita um arquivo ou uma pasta de PDFs (use --recursivo "
            "para varrer as subpastas)."
        ),
    )
    pdf.add_argument(
        "--format",
        dest="formato",
        choices=["txt", "md"],
        default="md",
        help="Formato de saída do modo --pdf (padrão: md, estruturado).",
    )

    transcricao = parser.add_argument_group("transcrição")
    transcricao.add_argument(
        "--idioma",
        default="pt",
        metavar="XX|auto",
        help=(
            "Idioma forçado da transcrição, código ISO (padrão: pt). "
            "Use 'auto' para detecção automática pelo modelo."
        ),
    )
    transcricao.add_argument(
        "--tarefa",
        default="transcrever",
        choices=["transcrever", "traduzir"],
        help="Transcrever mantém o idioma original; traduzir gera inglês.",
    )
    transcricao.add_argument(
        "--motor",
        default="auto",
        choices=["auto", "faster-whisper", "whisper.cpp"],
        help="Motor de transcrição (padrão: melhor instalado no sistema).",
    )
    transcricao.add_argument(
        "--modelo",
        default=None,
        metavar="NOME_OU_CAMINHO",
        help=(
            "Modelo a usar: tiny, base, small, medium ou large-v3 "
            "(faster-whisper; padrão conforme hardware) ou caminho de modelo "
            "GGML .bin (obrigatório para whisper.cpp)."
        ),
    )
    transcricao.add_argument(
        "--baixar-modelo",
        action="store_true",
        help=(
            "Permitir que o faster-whisper baixe o modelo do Hugging Face "
            "quando ele não estiver no cache local. Sem esta flag, a execução "
            "falha com instruções (nada é baixado implicitamente)."
        ),
    )
    transcricao.add_argument(
        "--dispositivo",
        default="auto",
        choices=["auto", "cuda", "cpu"],
        help="Dispositivo de execução (padrão: CUDA quando disponível).",
    )
    transcricao.add_argument(
        "--tipo-computacao",
        default=None,
        choices=["float16", "int8", "int8_float16", "float32"],
        help="Precisão de cálculo (padrão: float16 em GPU, int8 em CPU).",
    )
    transcricao.add_argument(
        "--threads",
        type=int,
        default=None,
        metavar="N",
        help="Núcleos de CPU usados em execução CPU (padrão: automático).",
    )

    lote = parser.add_argument_group("lote e blocos")
    lote.add_argument(
        "--recursivo",
        action="store_true",
        help="Varre subpastas quando a origem for um diretório.",
    )
    lote.add_argument(
        "--segundos-bloco",
        type=int,
        default=30,
        metavar="N",
        help="Duração alvo (segundos) de cada bloco [MM:SS] do Markdown (padrão: 30).",
    )
    lote.add_argument(
        "--caracteres-bloco",
        type=int,
        default=500,
        metavar="N",
        help="Tamanho alvo (caracteres) de cada bloco do Markdown (padrão: 500).",
    )
    lote.add_argument(
        "--sem-srt",
        action="store_true",
        help="Não gerar o arquivo de legendas .srt avulso (com --legendar o .srt é sempre gerado).",
    )
    lote.add_argument(
        "--sobrescrever",
        action="store_true",
        help=(
            "Reprocessar mídias cujo .md (ou .gif no modo --gif) já exista "
            "(padrão: pular)."
        ),
    )
    lote.add_argument(
        "--incluir-data",
        action="store_true",
        help="Incluir data de geração no cabeçalho (saída deixa de ser idêntica entre dias).",
    )

    diversos = parser.add_argument_group("diversos")
    diversos.add_argument(
        "--caminho-whispercpp",
        default=None,
        metavar="BINARIO",
        help="Caminho explícito do executável whisper.cpp.",
    )
    diversos.add_argument(
        "--preferencias",
        action="store_true",
        help=(
            "Usar as preferências salvas pela interface gráfica (motor, "
            "dispositivo, precisão, modelo e núcleos da CPU). As flags "
            "informadas na linha de comando têm prioridade."
        ),
    )
    diversos.add_argument(
        "--auditar-memoria",
        action="store_true",
        help=(
            "Auditar o uso de memória da execução (tracemalloc): mede o "
            "delta e o pico de RAM por etapa e grava "
            "'memoria-relatorio.json' na pasta de execução."
        ),
    )
    diversos.add_argument(
        "--diagnostico",
        action="store_true",
        help="Exibir o relatório de hardware e sair (sem transcrever).",
    )
    diversos.add_argument(
        "--verbose",
        action="store_true",
        help="Saída detalhada (repassa diagnósticos do FFmpeg e do motor).",
    )
    diversos.add_argument(
        "--versao",
        action="version",
        version=f"%(prog)s {__versao__}",
    )
    return parser
