"""
Testes de media_para_texto.extracao.gif (conversão de vídeo em GIF).

Os casos de comando são herméticos (subprocess dublado); o caso de integração
gera um MP4 real via filtros lavfi do FFmpeg e confere o GIF produzido.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.suporte import FFMPEG_DISPONIVEL, gerar_video_teste

from media_para_texto.core import (
    ErroExecutavelNaoEncontrado,
    ResultadoComando,
)
from media_para_texto.extracao.gif import (
    LARGURA_PADRAO,
    ErroConversaoGif,
    converter_para_gif,
)


def _resultado(returncode: int = 0, stdout: str = "", stderr: str = "") -> ResultadoComando:
    """Monta um ResultadoComando para dublar o FFmpeg nos testes."""
    return ResultadoComando(
        comando=("ffmpeg",),
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class TestComandosGif(unittest.TestCase):
    """Verifica a construção das duas passagens do FFmpeg (sem executá-lo)."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self.entrada = self.raiz / "video.mp4"
        # Cabeçalho MP4 mínimo (ftyp nos bytes 4-8): passa pela barreira de
        # ingestão; o FFmpeg real é dublado nos testes de comando.
        self.entrada.write_bytes(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8)
        self.saida = self.raiz / "saida.gif"

    def tearDown(self):
        self._pasta.cleanup()

    def _executar_com_sucesso(self) -> mock.MagicMock:
        """Dubla o FFmpeg devolvendo sucesso em ambas as passagens."""
        with mock.patch(
            "media_para_texto.extracao.gif.executar_ffmpeg",
            return_value=_resultado(),
        ) as executar:
            converter_para_gif(self.entrada, self.saida)
        return executar

    def test_duas_passagens_com_escala_e_paleta(self):
        executar = self._executar_com_sucesso()
        self.assertEqual(executar.call_count, 2)

        comando_paleta = executar.call_args_list[0].args[0]
        comando_gif = executar.call_args_list[1].args[0]
        texto_paleta = " ".join(comando_paleta)
        texto_gif = " ".join(comando_gif)

        self.assertIn("scale=320:-1:flags=lanczos", texto_paleta)
        self.assertIn("palettegen=stats_mode=diff", texto_paleta)
        self.assertIn("scale=320:-1:flags=lanczos", texto_gif)
        self.assertIn("paletteuse=", texto_gif)
        # O FPS original é preservado: nenhum filtro de taxa de quadros.
        self.assertNotIn("fps=", texto_gif)
        self.assertIn("-loop 0", texto_gif)

    def test_largura_personalizada_aparece_no_filtro(self):
        with mock.patch(
            "media_para_texto.extracao.gif.executar_ffmpeg",
            return_value=_resultado(),
        ) as executar:
            converter_para_gif(self.entrada, self.saida, largura=480)
        for chamada in executar.call_args_list:
            self.assertIn("scale=480:-1:flags=lanczos", " ".join(chamada.args[0]))

    def test_largura_padrao_e_320(self):
        self.assertEqual(LARGURA_PADRAO, 320)

    def test_largura_invalida_levanta_erro(self):
        with self.assertRaises(ErroConversaoGif) as contexto:
            converter_para_gif(self.entrada, self.saida, largura=0)
        self.assertIn("Largura inválida", str(contexto.exception))

    def test_ffmpeg_ausente_gera_erro_claro(self):
        with mock.patch(
            "media_para_texto.extracao.gif.executar_ffmpeg",
            side_effect=ErroExecutavelNaoEncontrado("ffmpeg"),
        ):
            with self.assertRaises(ErroConversaoGif) as contexto:
                converter_para_gif(self.entrada, self.saida)
        self.assertIn("ffmpeg", str(contexto.exception))

    def test_falha_do_ffmpeg_inclui_detalhe(self):
        with mock.patch(
            "media_para_texto.extracao.gif.executar_ffmpeg",
            return_value=_resultado(returncode=1, stderr="fluxo de vídeo ausente"),
        ):
            with self.assertRaises(ErroConversaoGif) as contexto:
                converter_para_gif(self.entrada, self.saida)
        self.assertIn("fluxo de vídeo ausente", str(contexto.exception))

    def test_cria_a_pasta_de_saida(self):
        self.saida = self.raiz / "nova" / "saida.gif"
        self._executar_com_sucesso()
        self.assertTrue(self.saida.parent.is_dir())


@unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
class TestConversaoGifFFmpeg(unittest.TestCase):
    """Integração real: MP4 de teste -> GIF com largura 320 e codec gif."""

    def test_converte_video_real_em_gif(self):
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            video = raiz / "video.mp4"
            gerar_video_teste(video, duracao_segundos=1.0)
            saida = converter_para_gif(video, raiz / "saida.gif")

            self.assertTrue(saida.is_file())
            self.assertGreater(saida.stat().st_size, 0)

            propriedades = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-select_streams", "v:0",
                    "-show_entries", "stream=codec_name,width",
                    "-of", "default=noprint_wrappers=1",
                    str(saida),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                check=True,
            ).stdout
            self.assertIn("codec_name=gif", propriedades)
            self.assertIn("width=320", propriedades)


if __name__ == "__main__":
    unittest.main()
