"""
Testes do despacho de entrada da GUI (gui.despacho).

Validam a regra que decide, no ponto de entrada, entre abrir a interface
gráfica e delegar à linha de comando — sem tocar em janela alguma.
"""

import unittest

from media_para_texto.gui.despacho import deve_abrir_interface_grafica


class TestDeveAbrirInterfaceGrafica(unittest.TestCase):
    """Verifica a regra de despacho entre GUI e CLI."""

    def test_sem_argumentos_abre_a_gui(self):
        self.assertTrue(deve_abrir_interface_grafica([]))

    def test_flag_gui_abre_a_gui(self):
        self.assertTrue(deve_abrir_interface_grafica(["--gui"]))

    def test_flag_gui_vence_outros_argumentos(self):
        self.assertTrue(deve_abrir_interface_grafica(["--gui", "--url", "https://x"]))

    def test_url_executa_a_cli(self):
        self.assertFalse(deve_abrir_interface_grafica(["--url", "https://youtu.be/x"]))

    def test_caminho_local_executa_a_cli(self):
        self.assertFalse(deve_abrir_interface_grafica(["entrada/"]))

    def test_comandos_informativos_executam_a_cli(self):
        # --versao/--diagnostico/--help têm comportamento próprio na CLI:
        # a GUI não pode interceptá-los.
        for argumentos in (["--versao"], ["--diagnostico"], ["--help"]):
            with self.subTest(argumentos=argumentos):
                self.assertFalse(deve_abrir_interface_grafica(argumentos))


if __name__ == "__main__":
    unittest.main()
