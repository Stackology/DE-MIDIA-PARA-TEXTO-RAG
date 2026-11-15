"""
Formatação das mensagens de terminal da CLI.

Compõe as linhas exibidas ao usuário (status por arquivo e resumo do lote).
Funções puras: recebem relatórios do pipeline e devolvem texto pronto.
"""

from __future__ import annotations

from media_para_texto.cli.gif import RelatorioGif
from media_para_texto.cli.pdf import RelatorioPdf, resumo_status
from media_para_texto.pipeline import RelatorioProcessamento
from media_para_texto.saida import formatar_duracao
from media_para_texto.utils import nome_idioma


def descrever_relatorio(relatorio: RelatorioProcessamento) -> str:
    """
    Compõe a linha de resumo de um arquivo processado para o terminal.

    Args:
        relatorio (RelatorioProcessamento): Relatório do arquivo.

    Returns:
        str: Mensagem de status: ok, pulado ou erro (+ avisos, se houver).
    """
    if relatorio.status == "ok":
        idioma = relatorio.idioma or "??"
        duracao = (
            formatar_duracao(relatorio.duracao_midia)
            if relatorio.duracao_midia is not None
            else "?"
        )
        partes = [
            f"ok -> {relatorio.caminho_md} "
            f"[{nome_idioma(idioma)}, mídia {duracao}, "
            f"processado em {formatar_duracao(relatorio.segundos_gastos)}]"
        ]
        if relatorio.caminho_video_legendado:
            partes.append(f"vídeo legendado: {relatorio.caminho_video_legendado}")
        if relatorio.aviso:
            partes.append(f"AVISO: {relatorio.aviso}")
        return " | ".join(partes)
    if relatorio.status == "pulado":
        return f"pulado (já existe: {relatorio.caminho_md}; use --sobrescrever)"
    return f"ERRO: {relatorio.erro}"


def descrever_resumo_lote(relatorios: list[RelatorioProcessamento]) -> str:
    """
    Compõe a linha de resumo final do lote processado.

    Args:
        relatorios (list[RelatorioProcessamento]): Relatórios de todos os arquivos.

    Returns:
        str: Mensagem com contagens de transcritos, pulados, erros e legendados.
    """
    ok = sum(1 for r in relatorios if r.status == "ok")
    pulados = sum(1 for r in relatorios if r.status == "pulado")
    erros = sum(1 for r in relatorios if r.status == "erro")
    legendados = sum(1 for r in relatorios if r.caminho_video_legendado)
    resumo = f"Concluído: {ok} transcrito(s), {pulados} pulado(s), {erros} com erro."
    if legendados:
        resumo += f" {legendados} vídeo(s) legendado(s)."
    return resumo


def descrever_relatorio_gif(relatorio: RelatorioGif) -> str:
    """
    Compõe a linha de resumo de uma mídia convertida em GIF.

    Args:
        relatorio (RelatorioGif): Relatório da conversão.

    Returns:
        str: Mensagem de status: ok, pulado ou erro.
    """
    if relatorio.status == "ok":
        return f"ok -> {relatorio.destino}"
    if relatorio.status == "pulado":
        return f"pulado (já existe: {relatorio.destino}; use --sobrescrever)"
    return f"ERRO: {relatorio.erro}"


def descrever_resumo_gif(relatorios: list[RelatorioGif]) -> str:
    """
    Compõe a linha de resumo final do lote de GIFs.

    Args:
        relatorios (list[RelatorioGif]): Relatórios de todas as conversões.

    Returns:
        str: Mensagem com contagens de gerados, pulados e erros.
    """
    ok = sum(1 for r in relatorios if r.status == "ok")
    pulados = sum(1 for r in relatorios if r.status == "pulado")
    erros = sum(1 for r in relatorios if r.status == "erro")
    return (
        f"Concluído: {ok} GIF(s) gerado(s), "
        f"{pulados} pulado(s), {erros} com erro."
    )


def descrever_relatorio_pdf(relatorio: RelatorioPdf) -> str:
    """
    Compõe a linha de resumo de um PDF processado.

    Args:
        relatorio (RelatorioPdf): Relatório do arquivo.

    Returns:
        str: Mensagem de status: ok, sem texto extraível, pulado ou erro.
    """
    if relatorio.status == "ok":
        return (
            f"ok -> {relatorio.destino} "
            f"[{relatorio.paginas} página(s), {relatorio.caracteres} caracteres]"
        )
    if relatorio.status == "sem_texto":
        return f"ok -> {relatorio.destino} | AVISO: {relatorio.aviso}"
    if relatorio.status == "pulado":
        return f"pulado (já existe: {relatorio.destino}; use --sobrescrever)"
    return f"ERRO: {relatorio.erro}"


def descrever_resumo_pdf(relatorios: list[RelatorioPdf]) -> str:
    """
    Compõe a linha de resumo final do lote de PDFs.

    Args:
        relatorios (list[RelatorioPdf]): Relatórios de todos os arquivos.

    Returns:
        str: Mensagem com contagens de processados, sem texto, pulados e erros.
    """
    contagem = resumo_status(relatorios)
    return (
        f"Concluído: {contagem['ok']} PDF(s) processado(s), "
        f"{contagem['sem_texto']} sem texto extraível, "
        f"{contagem['pulado']} pulado(s), "
        f"{contagem['erro']} com erro."
    )
