"""
Orquestração da linha de comando: parse -> coleta -> motor -> pipeline.

Conecta os módulos da CLI (argumentos, coleta, diagnóstico, relatórios) ao
resto do programa (download, hardware, motores, pipeline). É o único ponto
com estado de execução; a lógica reutilizável vive nos módulos de domínio.
"""

from __future__ import annotations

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
from media_para_texto.cli.relatorios import descrever_relatorio, descrever_resumo_lote
from media_para_texto.download import ErroDownload
from media_para_texto.hardware import detectar_ambiente
from media_para_texto.pipeline import OpcoesSaida, RelatorioProcessamento, processar_arquivo
from media_para_texto.transcricao import ErroMotor, OpcoesMotor, criar_motor


def main(argv: list[str] | None = None) -> int:
    """
    Ponto de entrada da CLI.

    Args:
        argv (list[str] | None): Argumentos (padrão: sys.argv[1:]).

    Returns:
        int: Código de saída (0 sucesso, 1 falha, 2 uso inválido, 130 interrompido).
    """
    parser = montar_parser()
    argumentos = parser.parse_args(argv)

    ambiente = detectar_ambiente()

    if argumentos.diagnostico:
        imprimir_diagnostico(ambiente)
        return EXIT_OK

    idioma = normalizar_idioma(argumentos.idioma, parser)

    try:
        midias, _vieram_de_download = coletar_midias(argumentos, parser)
    except ErroDownload as exc:
        print(f"Erro no download: {exc}", file=sys.stderr)
        return EXIT_FALHA

    opcoes_motor = OpcoesMotor(
        motor=argumentos.motor,
        modelo=argumentos.modelo,
        dispositivo=argumentos.dispositivo,
        tipo_computacao=argumentos.tipo_computacao,
        idioma=idioma,
        tarefa=argumentos.tarefa,
        threads=argumentos.threads,
        caminho_whispercpp=argumentos.caminho_whispercpp,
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
