"""
Auxiliares de texto puros e determinísticos (sem I/O, sem estado).
"""

from __future__ import annotations


def truncar_texto(texto: str, limite: int = 400) -> str:
    """
    Trunca um texto para exibição em mensagens de erro, preservando o final
    (onde o FFmpeg e os motores STT costumam reportar a causa da falha).

    Args:
        texto (str): Texto original, possivelmente longo (ex.: stderr capturado).
        limite (int): Tamanho máximo em caracteres. Padrão 400.

    Returns:
        str: Texto truncado com "..." no início quando cortado; texto original caso contrário.
    """
    texto = texto.strip()
    if len(texto) <= limite:
        return texto
    return "..." + texto[-limite:]
