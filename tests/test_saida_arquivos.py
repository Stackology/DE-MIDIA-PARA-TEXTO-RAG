"""
Testes de media_para_texto.saida.arquivos (gravação determinística).

O contrato de gravação (UTF-8, quebras LF) garante que a mesma transcrição
gere bytes idênticos em qualquer sistema operacional.
"""

import tempfile
import unittest
from pathlib import Path

from media_para_texto.saida.arquivos import gravar_arquivo_texto


class TestGravarArquivoTexto(unittest.TestCase):
    """Verifica a gravação determinística (UTF-8, LF)."""

    def test_grava_utf8_lf(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "saida.md"
            gravar_arquivo_texto(caminho, "linha com acentuação: áéíóú\noutra\n")
            bytes_gravados = caminho.read_bytes()
            self.assertNotIn(b"\r", bytes_gravados)
            self.assertEqual(
                bytes_gravados, "linha com acentuação: áéíóú\noutra\n".encode("utf-8")
            )


if __name__ == "__main__":
    unittest.main()
