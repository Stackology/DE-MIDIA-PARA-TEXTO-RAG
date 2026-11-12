"""
Testes do modo --gif da CLI (media_para_texto.cli.gif e orquestração).

A conversão real é dublada: validam-se a resolução de destino, colisões no
lote, o comportamento de pular/sobrescrever, o relatório de erros e o
roteamento do main() sem criar motor de transcrição.
"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.cli import gif as cli_gif
from media_para_texto.cli import principal
from media_para_texto.cli.gif import (
    RelatorioGif,
    caminho_gif_livre,
    converter_midia_em_gif,
)
from media_para_texto.extracao import ErroConversaoGif


class TestCaminhoGifLivre(unittest.TestCase):
    """Verifica a resolução determinística do nome do .gif."""

    def test_nome_base(self):
        caminho = caminho_gif_livre(Path("midias"), Path("aula.mp4"), set())
        self.assertEqual(caminho, Path("midias/aula.gif"))

    def test_colisao_recebe_sufixo(self):
        reservados = {Path("midias/aula.gif")}
        caminho = caminho_gif_livre(Path("midias"), Path("aula.mkv"), reservados)
        self.assertEqual(caminho, Path("midias/aula_2.gif"))

    def test_colisao_repetida_incrementa(self):
        reservados = {Path("midias/aula.gif"), Path("midias/aula_2.gif")}
        caminho = caminho_gif_livre(Path("midias"), Path("aula.mov"), reservados)
        self.assertEqual(caminho, Path("midias/aula_3.gif"))


class TestConverterMidiaEmGif(unittest.TestCase):
    """Verifica a conversão de uma mídia com as regras de lote da CLI."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self.midia = self.raiz / "video.mp4"
        self.midia.write_bytes(b"video")

    def tearDown(self):
        self._pasta.cleanup()

    def test_converte_para_gif_na_pasta(self):
        with mock.patch.object(cli_gif, "converter_para_gif") as converter:
            relatorio = converter_midia_em_gif(self.midia, self.raiz / "midias")

        destino = self.raiz / "midias" / "video.gif"
        self.assertEqual(relatorio.status, "ok")
        self.assertEqual(relatorio.destino, destino)
        converter.assert_called_once_with(
            self.midia, destino, largura=320, verbose=False
        )

    def test_existente_e_pulado_sem_sobrescrever(self):
        destino = self.raiz / "midias" / "video.gif"
        destino.parent.mkdir()
        destino.write_bytes(b"gif")

        with mock.patch.object(cli_gif, "converter_para_gif") as converter:
            relatorio = converter_midia_em_gif(self.midia, destino.parent)

        self.assertEqual(relatorio.status, "pulado")
        self.assertEqual(relatorio.destino, destino)
        converter.assert_not_called()

    def test_sobrescrever_reconverte(self):
        destino = self.raiz / "midias" / "video.gif"
        destino.parent.mkdir()
        destino.write_bytes(b"gif")

        with mock.patch.object(cli_gif, "converter_para_gif") as converter:
            relatorio = converter_midia_em_gif(
                self.midia, destino.parent, sobrescrever=True
            )

        self.assertEqual(relatorio.status, "ok")
        converter.assert_called_once()

    def test_erro_de_conversao_vira_relatorio(self):
        with mock.patch.object(
            cli_gif,
            "converter_para_gif",
            side_effect=ErroConversaoGif("ffmpeg falhou"),
        ):
            relatorio = converter_midia_em_gif(self.midia, self.raiz / "midias")

        self.assertEqual(relatorio.status, "erro")
        self.assertIn("ffmpeg falhou", relatorio.erro)

    def test_reservados_evitam_colisao_no_lote(self):
        reservados = set()
        with mock.patch.object(cli_gif, "converter_para_gif"):
            primeiro = converter_midia_em_gif(
                self.midia, self.raiz / "midias", reservados=reservados
            )
            segundo = converter_midia_em_gif(
                self.midia, self.raiz / "midias", reservados=reservados
            )

        self.assertEqual(primeiro.destino.name, "video.gif")
        self.assertEqual(segundo.destino.name, "video_2.gif")


class TestPrincipalModoGif(unittest.TestCase):
    """Verifica o roteamento do main() quando --gif está presente."""

    def setUp(self):
        self._ambiente = mock.patch.object(
            principal, "detectar_ambiente", return_value=mock.MagicMock()
        )
        self.ambiente = self._ambiente.start()
        self.addCleanup(self._ambiente.stop)

    def _executar(self, argumentos, relatorio):
        with mock.patch.object(
            principal, "coletar_midias", return_value=([Path("a.mp4")], False)
        ), mock.patch.object(
            principal, "converter_midia_em_gif", return_value=relatorio
        ) as converter, mock.patch.object(principal, "criar_motor") as motor:
            with contextlib.redirect_stdout(io.StringIO()):
                codigo = principal.main(argumentos)
        return codigo, converter, motor

    def test_gif_nao_cria_motor_e_retorna_ok(self):
        relatorio = RelatorioGif(Path("a.mp4"), Path("midias/a.gif"), "ok")
        codigo, converter, motor = self._executar(
            ["--arquivo", "a.mp4", "--gif"], relatorio
        )

        self.assertEqual(codigo, 0)
        converter.assert_called_once()
        motor.assert_not_called()
        self.ambiente.assert_not_called()

    def test_gif_com_erro_retorna_falha(self):
        relatorio = RelatorioGif(Path("a.mp4"), Path("midias/a.gif"), "erro", "boom")
        codigo, _converter, _motor = self._executar(
            ["--arquivo", "a.mp4", "--gif"], relatorio
        )

        self.assertEqual(codigo, 1)

    def test_gif_com_legendar_e_erro_de_uso(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as contexto:
                principal.main(["--arquivo", "a.mp4", "--gif", "--legendar"])

        self.assertEqual(contexto.exception.code, 2)

    def test_gif_largura_invalida_e_erro_de_uso(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as contexto:
                principal.main(
                    ["--arquivo", "a.mp4", "--gif", "--gif-largura", "0"]
                )

        self.assertEqual(contexto.exception.code, 2)
