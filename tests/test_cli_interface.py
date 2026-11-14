"""
Testes da fachada de interface gráfica exposta pela CLI.

Validam que ``--gui2`` abre a nova interface em Flet sem alterar a regra
existente da interface antiga e que a função pública pode ser chamada
programaticamente.
"""

from __future__ import annotations

import importlib
import sys
import unittest
from unittest import mock

from media_para_texto.cli import interface
from media_para_texto.cli.codigos_saida import EXIT_OK
from media_para_texto.cli.principal import main as main_cli


class TestDespachoGui2(unittest.TestCase):
    """Verifica a detecção explícita da flag --gui2."""

    def test_flag_gui2_abre_a_nova_interface(self):
        self.assertTrue(interface.deve_abrir_interface_grafica_2(["--gui2"]))

    def test_flag_gui2_vence_outros_argumentos(self):
        self.assertTrue(
            interface.deve_abrir_interface_grafica_2(
                ["--url", "https://youtu.be/x", "--gui2"]
            )
        )

    def test_sem_flag_gui2_preserva_a_regra_existente(self):
        for argumentos in (
            [],
            ["--gui"],
            ["--url", "https://youtu.be/x"],
            ["entrada/"],
            ["--help"],
        ):
            with self.subTest(argumentos=argumentos):
                self.assertFalse(
                    interface.deve_abrir_interface_grafica_2(argumentos)
                )


class TestChamadaDaGui2(unittest.TestCase):
    """Garante que a função pública delega para o pacote gui2."""

    @mock.patch("media_para_texto.gui2.iniciar")
    def test_iniciar_interface_grafica_2_chama_gui2(self, iniciar):
        interface.iniciar_interface_grafica_2()

        iniciar.assert_called_once_with()

    @mock.patch("media_para_texto.cli.principal.iniciar_interface_grafica_2")
    @mock.patch("media_para_texto.cli.principal.montar_parser")
    def test_main_da_cli_intercepta_gui2_antes_do_parser(
        self, montar_parser, iniciar_interface
    ):
        codigo = main_cli(["--gui2", "--url", "https://youtu.be/x"])

        self.assertEqual(codigo, EXIT_OK)
        iniciar_interface.assert_called_once_with()
        montar_parser.assert_not_called()


class TestEntradasDoPrograma(unittest.TestCase):
    """Confere que os dois pontos de entrada encaminham --gui2 para a GUI2."""

    def _executar_entrada(self, nome_modulo: str) -> None:
        modulo = importlib.import_module(nome_modulo)
        with (
            mock.patch.object(
                modulo, "deve_abrir_interface_grafica_2", return_value=True
            ),
            mock.patch.object(modulo, "iniciar_interface_grafica_2") as iniciar,
            mock.patch.object(sys, "argv", ["programa", "--gui2"]),
        ):
            self.assertEqual(modulo.main(), 0)
            iniciar.assert_called_once_with()

    def test_main_py_encaminha_gui2(self):
        self._executar_entrada("main")

    def test_modulo_media_para_texto_encaminha_gui2(self):
        self._executar_entrada("media_para_texto.__main__")


if __name__ == "__main__":
    unittest.main()
