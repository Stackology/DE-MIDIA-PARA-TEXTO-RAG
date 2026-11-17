"""
Testes de media_para_texto.cli.argumentos (definição das flags).

Valida os padrões da especificação (flags --url/--arquivo/--idioma/--legendar/
--pasta-saida) sem executar o pipeline.
"""

import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.cli.argumentos import montar_parser


class TestPadroesDoParser(unittest.TestCase):
    """Verifica os valores padrão definidos na especificação do projeto."""

    def setUp(self):
        self.parser = montar_parser()
        self.argumentos = self.parser.parse_args(["--arquivo", "x.mp4"])

    def test_idioma_padrao_pt(self):
        self.assertEqual(self.argumentos.idioma, "pt")

    def test_legendar_padrao_desligado(self):
        self.assertFalse(self.argumentos.legendar)

    def test_pasta_saida_padrao_none(self):
        self.assertIsNone(self.argumentos.pasta_saida)

    def test_url_padrao_none(self):
        self.assertIsNone(self.argumentos.url)

    def test_gif_padrao_desligado(self):
        self.assertFalse(self.argumentos.gif)

    def test_baixar_modelo_padrao_desligado(self):
        self.assertFalse(self.argumentos.baixar_modelo)

    def test_flag_baixar_modelo(self):
        argumentos = self.parser.parse_args(
            ["--arquivo", "x.mp4", "--baixar-modelo"]
        )
        self.assertTrue(argumentos.baixar_modelo)

    def test_gif_largura_padrao(self):
        self.assertEqual(self.argumentos.gif_largura, 320)

    def test_flags_gif(self):
        argumentos = self.parser.parse_args(
            ["--arquivo", "x.mp4", "--gif", "--gif-largura", "480"]
        )
        self.assertTrue(argumentos.gif)
        self.assertEqual(argumentos.gif_largura, 480)

    def test_flag_legendar_e_pasta_saida(self):
        argumentos = self.parser.parse_args(
            ["--arquivo", "x.mp4", "--legendar", "--pasta-saida", "/tmp/x"]
        )
        self.assertTrue(argumentos.legendar)
        self.assertEqual(str(argumentos.pasta_saida), "/tmp/x")

    def test_alias_curto_da_pasta_saida(self):
        argumentos = self.parser.parse_args(["--arquivo", "x.mp4", "-o", "/tmp/y"])
        self.assertEqual(str(argumentos.pasta_saida), "/tmp/y")

    def test_origem_posicional_e_convertida_para_path(self):
        # Regressão: o posicional precisa chegar como Path (usado em .exists()).
        argumentos = self.parser.parse_args(["pasta/de/midias"])
        self.assertIsInstance(argumentos.origem, Path)
        self.assertEqual(str(argumentos.origem), "pasta/de/midias")

    def test_campos_obrigatorios_presentes(self):
        argumentos = self.parser.parse_args(
            ["--url", "https://exemplo.com/v", "--idioma", "en"]
        )
        self.assertEqual(argumentos.url, "https://exemplo.com/v")
        self.assertEqual(argumentos.idioma, "en")


class TestPreferenciasDaInterface(unittest.TestCase):
    """Verifica a integração entre as preferências da GUI e a CLI."""

    def test_flag_preferencias_existe_e_desligada_por_padrao(self):
        argumentos = montar_parser().parse_args(["--arquivo", "x.mp4"])
        self.assertFalse(argumentos.preferencias)

    def test_preferencias_substituem_apenas_os_valores_padrao(self):
        import io
        from contextlib import redirect_stdout

        from media_para_texto.cli import principal
        from media_para_texto.configuracao import ConfiguracaoAvancada

        argumentos = montar_parser().parse_args(
            ["--arquivo", "x.mp4", "--motor", "faster-whisper"]
        )
        configuracao = ConfiguracaoAvancada(
            motor="whisper.cpp",
            dispositivo="cpu",
            tipo_computacao="int8",
            modelo="small",
            threads=4,
        )
        saida = io.StringIO()
        with mock.patch.object(
            principal, "carregar_preferencias", return_value=configuracao
        ), redirect_stdout(saida):
            principal._aplicar_preferencias(argumentos)

        self.assertIn("--dispositivo cpu", saida.getvalue())

        # A flag explícita da linha de comando tem prioridade.
        self.assertEqual(argumentos.motor, "faster-whisper")
        self.assertEqual(argumentos.dispositivo, "cpu")
        self.assertEqual(argumentos.tipo_computacao, "int8")
        self.assertEqual(argumentos.modelo, "small")
        self.assertEqual(argumentos.threads, 4)

    def test_sem_preferencias_nada_muda(self):
        from media_para_texto.cli import principal
        from media_para_texto.configuracao import ConfiguracaoAvancada

        argumentos = montar_parser().parse_args(["--arquivo", "x.mp4"])
        with mock.patch.object(
            principal,
            "carregar_preferencias",
            return_value=ConfiguracaoAvancada(),
        ):
            principal._aplicar_preferencias(argumentos)

        self.assertEqual(argumentos.motor, "auto")
        self.assertEqual(argumentos.dispositivo, "auto")
        self.assertIsNone(argumentos.tipo_computacao)
        self.assertIsNone(argumentos.modelo)
        self.assertIsNone(argumentos.threads)
        self.assertFalse(argumentos.baixar_modelo)

    def test_preferencia_de_download_ativa_a_flag(self):
        from media_para_texto.cli import principal
        from media_para_texto.configuracao import ConfiguracaoAvancada

        argumentos = montar_parser().parse_args(["--arquivo", "x.mp4"])
        with mock.patch.object(
            principal,
            "carregar_preferencias",
            return_value=ConfiguracaoAvancada(permitir_download_modelo=True),
        ):
            principal._aplicar_preferencias(argumentos)

        self.assertTrue(argumentos.baixar_modelo)


if __name__ == "__main__":
    unittest.main()
