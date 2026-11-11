"""
Utilitários genéricos do pacote: nomes de idiomas e auxiliares de texto.

Pacote de apoio sem dependências internas, reutilizável por qualquer domínio
(CLI, motores STT, geradores de saída, downloader). Mantém apenas funções
puras e determinísticas, sem I/O.

Fachada do domínio: importe sempre a partir daqui
(ex.: `from media_para_texto.utils import truncar_texto`).
"""

from __future__ import annotations

from media_para_texto.utils.idiomas import NOMES_IDIOMAS, nome_idioma
from media_para_texto.utils.texto import truncar_texto

__all__ = [
    "NOMES_IDIOMAS",
    "nome_idioma",
    "truncar_texto",
]
