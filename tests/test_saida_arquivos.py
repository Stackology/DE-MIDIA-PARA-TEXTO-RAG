"""
Testes de media_para_texto.saida.arquivos (gravação determinística).

O contrato de gravação (UTF-8, quebras LF) garante que a mesma transcrição
gere bytes idênticos em qualquer sistema operacional. A gravação é atômica:
falhas no meio do caminho não deixam arquivo truncado nem temporário órfão.
"""

import tempfile
import unittest
from pathlib import Path

from media_para_texto.core.escrita import abrir_texto_atomico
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

    def test_nao_deixa_arquivo_temporario(self):
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta)
            gravar_arquivo_texto(base / "saida.md", "conteudo\n")
            self.assertEqual([c.name for c in base.iterdir()], ["saida.md"])


class TestEscritaAtomica(unittest.TestCase):
    """Verifica a promoção atômica e a preservação do destino em falhas."""

    def test_falha_no_meio_preserva_conteudo_anterior(self):
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta)
            destino = base / "saida.md"
            destino.write_text("conteudo antigo\n", encoding="utf-8")

            with self.assertRaises(RuntimeError):
                with abrir_texto_atomico(destino) as arquivo:
                    arquivo.write("conteudo novo, incompleto")
                    raise RuntimeError("falha simulada no meio da escrita")

            self.assertEqual(
                destino.read_text(encoding="utf-8"), "conteudo antigo\n"
            )
            self.assertEqual([c.name for c in base.iterdir()], ["saida.md"])

    def test_sucesso_substitui_conteudo_anterior(self):
        with tempfile.TemporaryDirectory() as pasta:
            base = Path(pasta)
            destino = base / "saida.md"
            destino.write_text("antigo\n", encoding="utf-8")

            with abrir_texto_atomico(destino) as arquivo:
                arquivo.write("novo\n")

            self.assertEqual(destino.read_text(encoding="utf-8"), "novo\n")
            self.assertEqual([c.name for c in base.iterdir()], ["saida.md"])


if __name__ == "__main__":
    unittest.main()
