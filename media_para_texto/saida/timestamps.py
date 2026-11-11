"""
Formatação de marcas de tempo e durações.

Funções puras e determinísticas: convertem segundos nas representações
usadas pelos geradores de saída ([MM:SS] do Markdown, HH:MM:SS,mmm do SRT
e durações legíveis para relatórios).
"""

from __future__ import annotations


def formatar_timestamp_mmss(segundos: float) -> str:
    """
    Formata um instante em segundos como marcação de tempo [MM:SS].

    Segue o padrão do requisito do projeto: minutos sempre com ao menos dois
    dígitos; em mídias com mais de 1 hora os minutos continuam crescendo
    (ex.: 75 minutos -> "[75:30]"), mantendo o formato fixo e facilmente
    pesquisável em sistemas de RAG.

    Args:
        segundos (float): Instante em segundos (valores negativos viram 0).

    Returns:
        str: Marcação "[MM:SS]".
    """
    total = max(0, int(round(segundos)))
    minutos, segundos_restantes = divmod(total, 60)
    return f"[{minutos:02d}:{segundos_restantes:02d}]"


def formatar_duracao(segundos: float | None) -> str:
    """
    Formata uma duração em segundos de forma legível ("12:34" ou "1:02:03").

    Args:
        segundos (float | None): Duração em segundos, ou None quando desconhecida.

    Returns:
        str: Duração formatada, ou "desconhecida" quando None.
    """
    if segundos is None:
        return "desconhecida"
    total = max(0, int(round(segundos)))
    horas, resto = divmod(total, 3600)
    minutos, segundos_restantes = divmod(resto, 60)
    if horas:
        return f"{horas:d}:{minutos:02d}:{segundos_restantes:02d}"
    return f"{minutos:d}:{segundos_restantes:02d}"


def formatar_timestamp_srt(segundos: float) -> str:
    """
    Formata um instante em segundos como timestamp SRT (HH:MM:SS,mmm).

    Args:
        segundos (float): Instante em segundos (valores negativos viram 0).

    Returns:
        str: Timestamp no padrão SRT, ex.: "00:01:23,450".
    """
    total_ms = max(0, int(round(segundos * 1000)))
    horas, resto_ms = divmod(total_ms, 3_600_000)
    minutos, resto_ms = divmod(resto_ms, 60_000)
    segundos_int, milissegundos = divmod(resto_ms, 1000)
    return f"{horas:02d}:{minutos:02d}:{segundos_int:02d},{milissegundos:03d}"
