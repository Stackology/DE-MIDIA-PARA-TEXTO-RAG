"""
Testes de media_para_texto.gui.pastas (abertura de pastas no sistema).

Os comandos nativos são dublados: valida-se a criação da pasta, o comando
escolhido por plataforma e a conversão de falhas em ErroAberturaPasta.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.gui.pastas import ErroAberturaPasta, abrir_pasta


class TestAbrirPasta(unittest.TestCase):
    """Verifica o utilitário de abertura de pastas por plataforma."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)

    def tearDown(self):
        self._pasta.cleanup()

    def test_cria_pasta_e_usa_xdg_open_no_linux(self):
        pasta = self.raiz / "saida"
        with mock.patch(
            "media_para_texto.gui.pastas.sys.platform", "linux"
        ), mock.patch(
            "media_para_texto.gui.pastas.subprocess.Popen"
        ) as popen:
            absoluto = abrir_pasta(pasta)

        self.assertTrue(pasta.is_dir())
        self.assertEqual(absoluto, pasta.resolve())
        popen.assert_called_once()
        self.assertEqual(
            popen.call_args.args[0], ["xdg-open", str(pasta.resolve())]
        )

    def test_macos_usa_open(self):
        pasta = self.raiz / "saida"
        with mock.patch(
            "media_para_texto.gui.pastas.sys.platform", "darwin"
        ), mock.patch(
            "media_para_texto.gui.pastas.subprocess.Popen"
        ) as popen:
            abrir_pasta(pasta)

        self.assertEqual(
            popen.call_args.args[0], ["open", str(pasta.resolve())]
        )

    def test_windows_usa_startfile(self):
        pasta = self.raiz / "saida"
        with mock.patch(
            "media_para_texto.gui.pastas.sys.platform", "win32"
        ), mock.patch(
            "media_para_texto.gui.pastas.os.startfile", create=True
        ) as startfile:
            abrir_pasta(pasta)

        startfile.assert_called_once_with(str(pasta.resolve()))

    def test_comando_ausente_gera_erro_com_caminho(self):
        pasta = self.raiz / "saida"
        with mock.patch(
            "media_para_texto.gui.pastas.sys.platform", "linux"
        ), mock.patch(
            "media_para_texto.gui.pastas.subprocess.Popen",
            side_effect=FileNotFoundError("xdg-open"),
        ):
            with self.assertRaises(ErroAberturaPasta) as contexto:
                abrir_pasta(pasta)

        self.assertIn(str(pasta.resolve()), str(contexto.exception))
        self.assertIn("xdg-open", str(contexto.exception))

    def test_falha_ao_criar_pasta_gera_erro(self):
        with mock.patch(
            "media_para_texto.gui.pastas.Path.mkdir",
            side_effect=OSError("permissão negada"),
        ):
            with self.assertRaises(ErroAberturaPasta) as contexto:
                abrir_pasta(self.raiz / "saida")

        self.assertIn("permissão negada", str(contexto.exception))


if __name__ == "__main__":
    unittest.main()
