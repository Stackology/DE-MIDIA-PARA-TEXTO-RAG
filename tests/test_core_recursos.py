"""Testes dos recursos empacotados (raiz do repositório e sys._MEIPASS)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from media_para_texto.core.recursos import caminho_recurso, diretorio_recurso


class TestDiretorioRecurso(unittest.TestCase):
    """Verifica a resolução do diretório-base em desenvolvimento e congelado."""

    def test_desenvolvimento_usa_raiz_do_repositorio(self):
        raiz = diretorio_recurso()
        self.assertTrue((raiz / "pyproject.toml").is_file())
        self.assertEqual(caminho_recurso("assets", "icone.png").parent, raiz / "assets")

    def test_meipass_tem_prioridade_quando_congelado(self):
        with tempfile.TemporaryDirectory() as pasta:
            anterior = getattr(sys, "_MEIPASS", None)
            sys._MEIPASS = pasta
            try:
                self.assertEqual(diretorio_recurso(), Path(pasta).resolve())
                self.assertEqual(
                    caminho_recurso("assets", "icone.png"),
                    Path(pasta).resolve() / "assets" / "icone.png",
                )
            finally:
                if anterior is None:
                    del sys._MEIPASS
                else:
                    sys._MEIPASS = anterior


if __name__ == "__main__":
    unittest.main()
