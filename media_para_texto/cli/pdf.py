"""
Processamento de PDFs na linha de comando (modo --pdf).

Orquestra o backend media_para_texto.core.pdf_processor: resolve os PDFs de
entrada (um arquivo ou uma pasta), escolhe a pasta de destino e devolve um
relatório por arquivo. O módulo não conhece argparse nem widgets — recebe
caminhos e opções já validadas.
"""

from __future__ import annotations

import gc
from dataclasses import dataclass
from pathlib import Path

from media_para_texto.core.pdf_processor import (
    FORMATO_MD,
    STATUS_ERRO,
    STATUS_OK,
    STATUS_PULADO,
    STATUS_SEM_TEXTO,
    ErroProcessamentoPdf,
    processar_pdf,
)


@dataclass(frozen=True)
class RelatorioPdf:
    """
    Resultado do processamento de um PDF.

    Atributos:
        origem (Path): PDF de entrada.
        destino (Path | None): Arquivo gerado (None quando nada foi escrito).
        status (str): "ok", "sem_texto", "pulado" ou "erro".
        paginas (int): Páginas lidas.
        caracteres (int): Caracteres extraídos.
        erro (str | None): Mensagem de erro (quando status == "erro").
        aviso (str | None): Aviso (ex.: PDF escaneado, que exigiria OCR).
    """

    origem: Path
    destino: Path | None
    status: str
    paginas: int = 0
    caracteres: int = 0
    erro: str | None = None
    aviso: str | None = None


def coletar_pdfs(caminho: Path, recursivo: bool = False) -> list[Path]:
    """
    Resolve os PDFs de entrada a partir de um arquivo ou de uma pasta.

    Args:
        caminho (Path): Arquivo .pdf ou pasta que contenha PDFs.
        recursivo (bool): Se True, varre também as subpastas (apenas quando
            o caminho é uma pasta).

    Returns:
        list[Path]: PDFs encontrados, em ordem alfabética (determinística).

    Raises:
        ErroProcessamentoPdf: Se o caminho não existir.
    """
    origem = Path(caminho).expanduser()
    if not origem.exists():
        raise ErroProcessamentoPdf(f"Caminho não encontrado: '{origem}'.")
    if origem.is_file():
        return [origem]

    padrao = "**/*.pdf" if recursivo else "*.pdf"
    encontrados = sorted(
        (item for item in origem.glob(padrao) if item.is_file()),
        key=lambda item: str(item),
    )
    return encontrados


def processar_pdf_em_lote(
    origens: list[Path],
    formato: str = FORMATO_MD,
    pasta_saida: Path | None = None,
    sobrescrever: bool = False,
) -> list[RelatorioPdf]:
    """
    Processa cada PDF do lote, isolando as falhas de cada arquivo.

    Args:
        origens (list[Path]): PDFs a processar.
        formato (str): "txt" ou "md" (padrão "md").
        pasta_saida (Path | None): Pasta de destino; None usa a pasta do PDF.
        sobrescrever (bool): Se True, regrava arquivos já existentes.

    Returns:
        list[RelatorioPdf]: Um relatório por PDF, na ordem de entrada.
    """
    relatorios: list[RelatorioPdf] = []
    for origem in origens:
        try:
            resultado = processar_pdf(
                origem,
                formato=formato,
                pasta_saida=pasta_saida,
                sobrescrever=sobrescrever,
            )
        except ErroProcessamentoPdf as exc:
            relatorios.append(
                RelatorioPdf(
                    origem=origem,
                    destino=None,
                    status=STATUS_ERRO,
                    erro=str(exc),
                )
            )
        else:
            relatorios.append(
                RelatorioPdf(
                    origem=origem,
                    destino=resultado.destino,
                    status=resultado.status,
                    paginas=resultado.paginas,
                    caracteres=resultado.caracteres,
                    aviso=resultado.mensagem,
                )
            )
        finally:
            # O leitor de PDF e o texto da página anterior podem reter buffers
            # grandes: coleta antes de abrir o próximo arquivo do lote.
            gc.collect()
    return relatorios


def resumo_status(relatorios: list[RelatorioPdf]) -> dict[str, int]:
    """
    Conta os resultados por status (usado no resumo do terminal).

    Args:
        relatorios (list[RelatorioPdf]): Relatórios do lote.

    Returns:
        dict[str, int]: Quantidade de arquivos por status.
    """
    return {
        STATUS_OK: sum(1 for r in relatorios if r.status == STATUS_OK),
        STATUS_SEM_TEXTO: sum(
            1 for r in relatorios if r.status == STATUS_SEM_TEXTO
        ),
        STATUS_PULADO: sum(1 for r in relatorios if r.status == STATUS_PULADO),
        STATUS_ERRO: sum(1 for r in relatorios if r.status == STATUS_ERRO),
    }
