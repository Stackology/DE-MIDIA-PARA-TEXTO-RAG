"""
Testes de media_para_texto.extracao.descoberta (varredura de pastas).

Verifica a descoberta determinística de mídias no sistema de arquivos,
incluindo recursividade e validação de extensões.
"""

import tempfile
import unittest
from pathlib import Path

from media_para_texto.extracao.descoberta import (
    EXTENSOES_SUPORTADAS,
    descobrir_midias,
    e_midia_suportada,
)


class TestDescoberta(unittest.TestCase):
    """Verifica a varredura determinística de pastas."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        (self.raiz / "video_b.mp4").touch()
        (self.raiz / "video_a.MKV").touch()  # Extensão maiúscula deve ser aceita.
        (self.raiz / "nota.txt").touch()
        (self.raiz / "sem_extensao").touch()
        subpasta = self.raiz / "sub"
        subpasta.mkdir()
        (subpasta / "documentario.webm").touch()

    def tearDown(self):
        self._pasta.cleanup()

    def test_nao_recursivo(self):
        encontrados = descobrir_midias(self.raiz, recursivo=False)
        nomes = [caminho.name for caminho in encontrados]
        self.assertEqual(nomes, ["video_a.MKV", "video_b.mp4"])

    def test_recursivo(self):
        encontrados = descobrir_midias(self.raiz, recursivo=True)
        # Ordenação por caminho completo: subpastas intercalam de forma determinística.
        nomes = [caminho.name for caminho in encontrados]
        self.assertEqual(nomes, ["documentario.webm", "video_a.MKV", "video_b.mp4"])

    def test_pasta_inexistente(self):
        self.assertEqual(descobrir_midias(Path("/caminho/que/nao/existe")), [])

    def test_arquivo_suportado(self):
        self.assertTrue(e_midia_suportada(self.raiz / "video_b.mp4"))
        self.assertFalse(e_midia_suportada(self.raiz / "nota.txt"))
        self.assertFalse(e_midia_suportada(self.raiz / "sem_extensao"))

    def test_lista_de_extensoes_cobre_formatos_comuns(self):
        for extensao in (".mp4", ".mkv", ".mp3", ".wav", ".flac", ".m4a"):
            self.assertIn(extensao, EXTENSOES_SUPORTADAS)

    def test_symlink_externo_e_ignorado(self):
        with tempfile.TemporaryDirectory() as externo_str:
            externo = Path(externo_str) / "externo.mp4"
            externo.write_bytes(b"x")
            link = self.raiz / "atalho_externo.mp4"
            link.symlink_to(externo)

            nomes = [caminho.name for caminho in descobrir_midias(self.raiz)]
        self.assertNotIn("atalho_externo.mp4", nomes)

    def test_symlink_interno_e_incluido(self):
        link = self.raiz / "atalho_interno.mp4"
        link.symlink_to(self.raiz / "video_b.mp4")

        nomes = [caminho.name for caminho in descobrir_midias(self.raiz)]
        self.assertIn("atalho_interno.mp4", nomes)


if __name__ == "__main__":
    unittest.main()
