"""
Testes do módulo media_para_texto.legenda (queima de legendas via FFmpeg).

Gera um vídeo de teste real (imagem colorida + tom senoidal, via lavfi) e uma
legenda SRT sintética, mantendo os testes herméticos e sem binários externos.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from media_para_texto.legenda import (
    EXTENSAO_VIDEO_SAIDA,
    SUFIXO_VIDEO_LEGENDADO,
    ErroLegenda,
    _comando_queima,
    queimar_legendas,
)
from tests.suporte import FFMPEG_DISPONIVEL, gerar_video_teste


SRT_TESTE = """1
00:00:00,000 --> 00:00:02,000
Primeira legenda de teste.

2
00:00:02,000 --> 00:00:03,000
Segunda legenda com acentuação: áéíóú.
"""


class TestComandoQueima(unittest.TestCase):
    """Verifica a montagem do comando FFmpeg de queima."""

    def test_estrutura_do_comando(self):
        comando = _comando_queima(
            Path("/tmp/video origem.mp4"), "legendas.srt", Path("/tmp/saida.mp4")
        )
        # O filtro usa apenas o nome relativo e seguro do SRT (sem caminho).
        self.assertIn("-vf", comando)
        indice = comando.index("-vf")
        self.assertEqual(comando[indice + 1], "subtitles=legendas.srt")
        # Codec de vídeo H.264 e áudio AAC (compatibilidade universal de MP4).
        self.assertIn("libx264", comando)
        self.assertIn("aac", comando)


@unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
class TestQueimarLegendas(unittest.TestCase):
    """Verifica a queima real de legendas em vídeo."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self.video = self.raiz / "aula teste.mp4"  # Nome com espaço de propósito.
        gerar_video_teste(self.video)
        self.srt = self.raiz / "aula teste.srt"
        self.srt.write_text(SRT_TESTE, encoding="utf-8")

    def tearDown(self):
        self._pasta.cleanup()

    def test_queima_e_produz_mp4_legendado(self):
        saida = queimar_legendas(self.video, self.srt)
        self.assertTrue(saida.is_file())
        self.assertEqual(saida.suffix, EXTENSAO_VIDEO_SAIDA)
        self.assertIn(SUFIXO_VIDEO_LEGENDADO, saida.stem)

        # O vídeo de saída precisa ter fluxos de vídeo E áudio preservados.
        propriedades = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "stream=codec_type",
                "-of", "csv=p=0",
                str(saida),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            check=True,
        ).stdout
        tipos = propriedades.strip().splitlines()
        self.assertIn("video", tipos)
        self.assertIn("audio", tipos)

    def test_nome_de_saida_padrao_deriva_do_video(self):
        saida = queimar_legendas(self.video, self.srt)
        self.assertEqual(saida, self.raiz / "aula teste_legendado.mp4")

    def test_srt_inexistente_gera_erro_claro(self):
        with self.assertRaises(ErroLegenda) as contexto:
            queimar_legendas(self.video, self.raiz / "nao_existe.srt")
        self.assertIn("não encontrado", str(contexto.exception))

    def test_saida_em_pasta_com_acentos(self):
        # Regressão de escapamento: pasta com acento/espaço não pode quebrar o filtro.
        pasta_acentuada = self.raiz / "Área de trabalho"
        pasta_acentuada.mkdir()
        saida = queimar_legendas(self.video, self.srt, pasta_acentuada / "legendado.mp4")
        self.assertTrue(saida.is_file())


if __name__ == "__main__":
    unittest.main()
