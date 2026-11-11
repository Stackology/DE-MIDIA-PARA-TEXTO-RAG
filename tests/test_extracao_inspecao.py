"""
Testes de media_para_texto.extracao.inspecao (ffprobe).

Verifica a medição de duração e a detecção de fluxo de vídeo — esta última
é o pré-requisito para queimar legendas.
"""

import unittest

from tests.suporte import FFMPEG_DISPONIVEL, gerar_video_teste, gerar_wav_teste

from media_para_texto.extracao.inspecao import obter_duracao, tem_fluxo_video


@unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
class TestObterDuracao(unittest.TestCase):
    """Verifica a medição de duração via ffprobe."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self.wav = self.raiz / "som.wav"
        gerar_wav_teste(self.wav)

    def tearDown(self):
        self._pasta.cleanup()

    def test_duracao_medida(self):
        duracao = obter_duracao(self.wav)
        self.assertIsNotNone(duracao)
        self.assertAlmostEqual(duracao, 1.0, delta=0.1)

    def test_arquivo_ilegivel_retorna_none(self):
        falso = self.raiz / "quebrado.mp4"
        falso.write_text("não é mídia", encoding="utf-8")
        self.assertIsNone(obter_duracao(falso))


@unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
class TestTemFluxoVideo(unittest.TestCase):
    """Verifica a detecção de fluxo de vídeo (pré-requisito da queima de legendas)."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)

    def tearDown(self):
        self._pasta.cleanup()

    def test_video_tem_fluxo(self):
        video = self.raiz / "video.mp4"
        gerar_video_teste(video, duracao_segundos=1.0)
        self.assertTrue(tem_fluxo_video(video))

    def test_audio_puro_nao_tem_fluxo(self):
        wav = self.raiz / "som.wav"
        gerar_wav_teste(wav)
        self.assertFalse(tem_fluxo_video(wav))

    def test_arquivo_ilegivel_nao_tem_fluxo(self):
        falso = self.raiz / "quebrado.mp4"
        falso.write_text("não é mídia", encoding="utf-8")
        self.assertFalse(tem_fluxo_video(falso))


if __name__ == "__main__":
    unittest.main()
