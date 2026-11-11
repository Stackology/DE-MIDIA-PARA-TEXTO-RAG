"""
Testes de media_para_texto.saida.srt (legendas geradas).
"""

import unittest

from media_para_texto.saida.srt import gerar_srt
from media_para_texto.transcricao.base import Segmento


class TestGerarSrt(unittest.TestCase):
    """Verifica a geração de legendas SRT."""

    def test_duas_entradas(self):
        segmentos = [
            Segmento(0.0, 2.5, "Olá mundo."),
            Segmento(3.0, 5.25, "Segunda fala."),
        ]
        conteudo = gerar_srt(segmentos)
        esperado = (
            "1\n00:00:00,000 --> 00:00:02,500\nOlá mundo.\n\n"
            "2\n00:00:03,000 --> 00:00:05,250\nSegunda fala.\n"
        )
        self.assertEqual(conteudo, esperado)

    def test_sem_segmentos(self):
        self.assertEqual(gerar_srt([]), "")


if __name__ == "__main__":
    unittest.main()
