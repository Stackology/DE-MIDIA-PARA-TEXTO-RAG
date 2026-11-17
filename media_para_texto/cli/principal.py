"""
Orquestração da linha de comando: parse -> coleta -> motor -> pipeline.

Conecta os módulos da CLI (argumentos, coleta, diagnóstico, relatórios) ao
resto do programa (download, hardware, motores, pipeline). É o único ponto
com estado de execução; a lógica reutilizável vive nos módulos de domínio.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from media_para_texto.cli.argumentos import montar_parser
from media_para_texto.cli.codigos_saida import (
    EXIT_FALHA,
    EXIT_INTERROMPIDO,
    EXIT_OK,
)
from media_para_texto.cli.coleta import coletar_midias, normalizar_idioma
from media_para_texto.cli.diagnostico import imprimir_diagnostico
from media_para_texto.cli.gif import (
    PASTA_GIF_PADRAO,
    RelatorioGif,
    converter_midia_em_gif,
)
from media_para_texto.cli.interface import (
    deve_abrir_interface_grafica_2,
    iniciar_interface_grafica_2,
)
from media_para_texto.cli.pdf import (
    coletar_pdfs,
    processar_pdf_em_lote,
)
from media_para_texto.cli.relatorios import (
    descrever_relatorio,
    descrever_relatorio_gif,
    descrever_relatorio_pdf,
    descrever_resumo_gif,
    descrever_resumo_lote,
    descrever_resumo_pdf,
)
from media_para_texto.core.memoria import auditoria_memoria, deve_auditar_memoria
from media_para_texto.core.pdf_processor import ErroProcessamentoPdf
from media_para_texto.download import ErroDownload
from media_para_texto.hardware import detectar_ambiente
from media_para_texto.pipeline import OpcoesSaida, RelatorioProcessamento, processar_arquivo
from media_para_texto.preferencias import carregar_preferencias
from media_para_texto.transcricao import ErroMotor, OpcoesMotor, criar_motor


def main(argv: list[str] | None = None) -> int:
    """
    Ponto de entrada da CLI.

    Quando a flag ``--auditar-memoria`` está presente, toda a execução é
    envolvida pela auditoria de memória (tracemalloc): ao final, o terminal
    mostra o delta, o pico e as maiores alocações por etapa, e o relatório
    completo é gravado em "memoria-relatorio.json" (na pasta de execução).

    Args:
        argv (list[str] | None): Argumentos (padrão: sys.argv[1:]).

    Returns:
        int: Código de saída (0 sucesso, 1 falha, 2 uso inválido, 130 interrompido).
    """
    argumentos_brutos = sys.argv[1:] if argv is None else list(argv)
    if deve_auditar_memoria(argumentos_brutos):
        with auditoria_memoria(rotulo="cli"):
            return _executar_cli(argumentos_brutos)
    return _executar_cli(argumentos_brutos)


def _executar_cli(argumentos_brutos: list[str]) -> int:
    """
    Corpo da CLI (parse -> coleta -> motor -> pipeline).

    Args:
        argumentos_brutos (list[str]): Argumentos da linha de comando.

    Returns:
        int: Código de saída (0 sucesso, 1 falha, 2 uso inválido, 130 interrompido).
    """
    # A flag --gui2 é uma frente de apresentação: não chega ao parser nem ao
    # pipeline. A interface antiga continua sendo a padrão no ponto de entrada.
    if deve_abrir_interface_grafica_2(argumentos_brutos):
        iniciar_interface_grafica_2()
        return EXIT_OK

    parser = montar_parser()
    argumentos = parser.parse_args(argumentos_brutos)

    if argumentos.diagnostico:
        imprimir_diagnostico(detectar_ambiente())
        return EXIT_OK

    if argumentos.gif and argumentos.legendar:
        parser.error("--legendar não se aplica ao modo --gif.")
    if argumentos.gif and argumentos.gif_largura <= 0:
        parser.error("--gif-largura deve ser maior que zero.")
    if argumentos.pdf and argumentos.gif:
        parser.error("--pdf e --gif são mutuamente exclusivos.")
    if argumentos.pdf and argumentos.legendar:
        parser.error("--legendar não se aplica ao modo --pdf.")

    idioma = normalizar_idioma(argumentos.idioma, parser)

    if argumentos.preferencias:
        _aplicar_preferencias(argumentos)

    # O modo --pdf não transcreve mídia: extrai o texto do documento e grava
    # .txt/.md, sem criar motor nem baixar nada.
    if argumentos.pdf:
        return _executar_modo_pdf(argumentos)

    try:
        midias, _vieram_de_download = coletar_midias(argumentos, parser)
    except ErroDownload as exc:
        print(f"Erro no download: {exc}", file=sys.stderr)
        return EXIT_FALHA

    if argumentos.gif:
        return _executar_modo_gif(midias, argumentos)

    ambiente = detectar_ambiente()

    opcoes_motor = OpcoesMotor(
        motor=argumentos.motor,
        modelo=argumentos.modelo,
        dispositivo=argumentos.dispositivo,
        tipo_computacao=argumentos.tipo_computacao,
        idioma=idioma,
        tarefa=argumentos.tarefa,
        threads=argumentos.threads,
        caminho_whispercpp=argumentos.caminho_whispercpp,
        permitir_download_modelo=argumentos.baixar_modelo,
    )

    try:
        motor = criar_motor(opcoes_motor, ambiente)
    except ErroMotor as exc:
        print(f"Erro de configuração do motor: {exc}", file=sys.stderr)
        return EXIT_FALHA

    opcoes_saida = OpcoesSaida(
        destino=argumentos.pasta_saida.expanduser() if argumentos.pasta_saida else None,
        segundos_bloco=argumentos.segundos_bloco,
        caracteres_bloco=argumentos.caracteres_bloco,
        gerar_srt=not argumentos.sem_srt,
        legendar=argumentos.legendar,
        sobrescrever=argumentos.sobrescrever,
        incluir_data=argumentos.incluir_data,
        verbose=argumentos.verbose,
    )

    # Resumo da configuração efetiva antes do trabalho pesado.
    gpu_descricao = (
        f"GPU: {ambiente.nome_gpu}" if ambiente.dispositivo == "cuda" else "CPU"
    )
    idioma_descricao = argumentos.idioma or "automático"
    legenda_descricao = " | Legendagem: queima no vídeo" if argumentos.legendar else ""
    print(
        f"Motor: {motor.nome} | Dispositivo: {motor.dispositivo} ({gpu_descricao}) | "
        f"Modelo: {motor.modelo} | Idioma: {idioma_descricao} | Tarefa: {motor.tarefa}"
        f"{legenda_descricao}"
    )
    print(f"Processando {len(midias)} arquivo(s)...")
    if argumentos.legendar:
        print("Aviso: a queima de legendas re-codifica o vídeo e pode demorar.")

    relatorios: list[RelatorioProcessamento] = []
    reservados: set[Path] = set()
    try:
        for indice, midia in enumerate(midias, start=1):
            print(f"[{indice}/{len(midias)}] {midia.name} ... ", end="", flush=True)
            relatorio = processar_arquivo(midia, motor, opcoes_saida, reservados)
            relatorios.append(relatorio)
            print(descrever_relatorio(relatorio), flush=True)
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuário.")
        motor.fechar()
        return EXIT_INTERROMPIDO
    motor.fechar()

    print()
    print(descrever_resumo_lote(relatorios))

    return EXIT_OK if all(r.status != "erro" for r in relatorios) else EXIT_FALHA


def _aplicar_preferencias(argumentos: argparse.Namespace) -> None:
    """
    Aplica as preferências salvas pela interface gráfica aos argumentos.

    As flags informadas na linha de comando têm prioridade: apenas os valores
    que continuam no padrão (ou vazios) são substituídos pelas preferências.

    Args:
        argumentos (argparse.Namespace): Argumentos já validados (alterados no
            lugar).
    """
    configuracao = carregar_preferencias()
    aplicadas: list[str] = []
    if argumentos.motor == "auto" and configuracao.motor != "auto":
        argumentos.motor = configuracao.motor
        aplicadas.append(f"--motor {configuracao.motor}")
    if argumentos.dispositivo == "auto" and configuracao.dispositivo != "auto":
        argumentos.dispositivo = configuracao.dispositivo
        aplicadas.append(f"--dispositivo {configuracao.dispositivo}")
    if argumentos.tipo_computacao is None and configuracao.tipo_computacao:
        argumentos.tipo_computacao = configuracao.tipo_computacao
        aplicadas.append(f"--tipo-computacao {configuracao.tipo_computacao}")
    if argumentos.modelo is None and configuracao.modelo:
        argumentos.modelo = configuracao.modelo
        aplicadas.append(f"--modelo {configuracao.modelo}")
    if argumentos.threads is None and configuracao.threads is not None:
        argumentos.threads = configuracao.threads
        aplicadas.append(f"--threads {configuracao.threads}")
    if not argumentos.baixar_modelo and configuracao.permitir_download_modelo:
        argumentos.baixar_modelo = True
        aplicadas.append("--baixar-modelo")
    if aplicadas:
        print(
            "Preferências da interface gráfica aplicadas: " + ", ".join(aplicadas)
        )


def _executar_modo_pdf(
    argumentos: argparse.Namespace,
) -> int:
    """
    Extrai o texto dos PDFs indicados e imprime o relatório do lote.

    O modo --pdf não cria motor de transcrição nem baixa mídia: apenas lê o
    documento (localmente) e grava .txt ou .md na pasta de destino.

    Args:
        argumentos (argparse.Namespace): Argumentos já validados.

    Returns:
        int: EXIT_OK quando nenhum PDF falhou; EXIT_FALHA caso contrário.
    """
    try:
        origens = coletar_pdfs(argumentos.pdf, recursivo=argumentos.recursivo)
    except ErroProcessamentoPdf as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return EXIT_FALHA

    if not origens:
        print(
            f"Nenhum PDF encontrado em '{argumentos.pdf}'.",
            file=sys.stderr,
        )
        return EXIT_FALHA

    pasta_saida = argumentos.pasta_saida.expanduser() if argumentos.pasta_saida else None
    print(
        f"Processando {len(origens)} PDF(s) para '{argumentos.formato}'"
        + (f" em '{pasta_saida}'" if pasta_saida is not None else "")
        + "..."
    )

    try:
        relatorios = processar_pdf_em_lote(
            origens,
            formato=argumentos.formato,
            pasta_saida=pasta_saida,
            sobrescrever=argumentos.sobrescrever,
        )
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuário.")
        return EXIT_INTERROMPIDO

    for indice, relatorio in enumerate(relatorios, start=1):
        print(
            f"[{indice}/{len(relatorios)}] {relatorio.origem.name} ... "
            f"{descrever_relatorio_pdf(relatorio)}",
            flush=True,
        )

    print()
    print(descrever_resumo_pdf(relatorios))

    return EXIT_OK if all(r.status != "erro" for r in relatorios) else EXIT_FALHA


def _executar_modo_gif(
    midias: list[Path],
    argumentos: argparse.Namespace,
) -> int:
    """
    Converte as mídias coletadas em GIF e imprime o relatório do lote.

    Args:
        midias (list[Path]): Mídias resolvidas por coletar_midias.
        argumentos (argparse.Namespace): Argumentos já validados.

    Returns:
        int: EXIT_OK quando nenhuma conversão falha; EXIT_FALHA caso contrário;
            EXIT_INTERROMPIDO em Ctrl+C.
    """
    pasta_saida = argumentos.pasta_saida or PASTA_GIF_PADRAO
    reservados: set[Path] = set()
    relatorios: list[RelatorioGif] = []
    print(
        f"Convertendo {len(midias)} arquivo(s) para GIF "
        f"({argumentos.gif_largura} px de largura)..."
    )
    try:
        for indice, midia in enumerate(midias, start=1):
            print(f"[{indice}/{len(midias)}] {midia.name} ... ", end="", flush=True)
            relatorio = converter_midia_em_gif(
                midia,
                pasta_saida,
                largura=argumentos.gif_largura,
                sobrescrever=argumentos.sobrescrever,
                verbose=argumentos.verbose,
                reservados=reservados,
            )
            relatorios.append(relatorio)
            print(descrever_relatorio_gif(relatorio), flush=True)
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuário.")
        return EXIT_INTERROMPIDO

    print()
    print(descrever_resumo_gif(relatorios))
    return EXIT_OK if all(r.status != "erro" for r in relatorios) else EXIT_FALHA
