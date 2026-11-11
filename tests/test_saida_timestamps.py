"""
Testes de media_para_texto.saida.timestamps (formatação de tempo).

Cobrem as três representações: [MM:SS] do Markdown, durações legíveis e
timestamps SRT (HH:MM:SS,mmm).
"""

import unittest

from media_para_texto.saida.timestamps import (
    formatar_duracao,
    formatar_timestamp_mmss,
    formatar_timestamp_srt,
)


class TestTimestamps(unittest.TestCase):
    """Verifica as formatações de tempo (MM:SS, duração e SRT)."""

    def test_mmss_zero(self):
        self.assertEqual(formatar_timestamp_mmss(0), "[00:00]")

    def test_mmss_segundos_fracionarios(self):
        self.assertEqual(formatar_timestamp_mmss(65.4), "[01:05]")

    def test_mmss_uma_hora_minutos_crescem(self):
        # Conforme o requisito, o formato permanece [MM:SS] mesmo após 1 hora.
        self.assertEqual(formatar_timestamp_mmss(3675), "[61:15]")

    def test_mmss_negativo_vira_zero(self):
        self.assertEqual(formatar_timestamp_mmss(-3), "[00:00]")

    def test_duracao_none(self):
        self.assertEqual(formatar_duracao(None), "desconhecida")

    def test_duracao_minutos(self):
        self.assertEqual(formatar_duracao(754), "12:34")

    def test_duracao_com_horas(self):
        self.assertEqual(formatar_duracao(3723), "1:02:03")

    def test_srt_timestamp(self):
        self.assertEqual(formatar_timestamp_srt(83.45), "00:01:23,450")

    def test_srt_timestamp_uma_hora(self):
        self.assertEqual(formatar_timestamp_srt(3661.5), "01:01:01,500")

    def test_srt_timestamp_negativo_vira_zero(self):
        self.assertEqual(formatar_timestamp_srt(-1), "00:00:00,000")


if __name__ == "__main__":
    unittest.main()
