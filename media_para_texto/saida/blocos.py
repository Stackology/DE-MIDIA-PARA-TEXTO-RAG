"""
Agrupamento de segmentos transcritos em blocos para indexação (RAG).

Um bloco é a unidade básica de recuperação: texto coerente e curto o
suficiente para busca por similaridade, sempre fechado em fronteiras de
frase (nunca corta um segmento ao meio).
"""

from __future__ import annotations

from dataclasses import dataclass

from media_para_texto.transcricao.base import Segmento


@dataclass(frozen=True)
class Bloco:
    """
    Bloco de transcrição agrupado, unidade básica de indexação para RAG.

    Atributos:
        inicio (float): Início do bloco em segundos (timestamp exibido).
        fim (float): Fim do bloco em segundos.
        texto (str): Texto do bloco (segmentos justapostos por espaço).
    """

    inicio: float
    fim: float
    texto: str


def agrupar_segmentos(
    segmentos: list[Segmento],
    segundos_bloco: int = 30,
    caracteres_bloco: int = 500,
) -> list[Bloco]:
    """
    Agrupa segmentos consecutivos em blocos de texto para RAG.

    Um bloco é fechado quando atinge a duração ou o tamanho de texto alvo,
    sempre respeitando as fronteiras naturais dos segmentos (nunca corta uma
    frase ao meio). Isso produz pedaços semanticamente coerentes e curtos o
    suficiente para recuperacão por similaridade.

    Args:
        segmentos (list[Segmento]): Segmentos transcritos (podem já vir filtrados).
        segundos_bloco (int): Duração máxima aproximada por bloco. Padrão 30.
        caracteres_bloco (int): Tamanho máximo aproximado de texto por bloco. Padrão 500.

    Returns:
        list[Bloco]: Blocos ordenados cronologicamente (lista vazia sem entrada).
    """
    blocos: list[Bloco] = []
    textos_atuais: list[str] = []
    inicio_bloco: float | None = None
    fim_bloco: float = 0.0

    def _fechar_bloco() -> None:
        """Consolida os textos acumulados em um Bloco e zera o acumulador."""
        nonlocal inicio_bloco, textos_atuais
        if inicio_bloco is not None and textos_atuais:
            texto_bloco = " ".join(textos_atuais).strip()
            if texto_bloco:
                blocos.append(
                    Bloco(
                        inicio=inicio_bloco,
                        fim=fim_bloco,
                        texto=texto_bloco,
                    )
                )
        textos_atuais = []
        inicio_bloco = None

    for segmento in segmentos:
        if inicio_bloco is None:
            inicio_bloco = segmento.inicio
        textos_atuais.append(segmento.texto.strip())
        fim_bloco = segmento.fim

        # Fecha o bloco quando algum dos alvos é atingido; o próximo segmento
        # inicia um bloco novo, garantindo frases inteiras por bloco.
        duracao_atual = fim_bloco - inicio_bloco
        tamanho_atual = sum(len(t) for t in textos_atuais)
        if duracao_atual >= segundos_bloco or tamanho_atual >= caracteres_bloco:
            _fechar_bloco()

    _fechar_bloco()
    return blocos
