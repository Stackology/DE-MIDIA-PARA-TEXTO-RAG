"""
Testes de media_para_texto.extracao.audio (FFmpeg -> WAV mono 16 kHz).

Os casos exigem FFmpeg real e geram um WAV de 1 segundo via filtro lavfi
(tom senoidal), mantendo os testes herméticos e sem binários externos.
"""

import subprocess
import unittest

from tests.suporte import FFMPEG_DISPONIVEL, gerar_wav_teste

from media_para_texto.extracao.audio import ErroExtracao, extrair_audio


@unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
class TestExtracaoFFmpeg(unittest.TestCase):
    """Verifica a extração de áudio via FFmpeg."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self.wav_origem = self.raiz / "origem.wav"
        gerar_wav_teste(self.wav_origem)

    def tearDown(self):
        self._pasta.cleanup()

    def test_extracao_normaliza_para_16khz_mono(self):
        saida = self.raiz / "extraido.wav"
        extrair_audio(self.wav_origem, saida)
        self.assertTrue(saida.is_file())

        # Contrato de saída do FFmpeg: WAV mono 16 kHz PCM 16 bits little-endian.
        comando = [
            "ffprobe", "-v", "error",
            "-select_streams", "a:0",
            "-show_entries", "stream=sample_rate,channels,codec_name",
            "-of", "default=noprint_wrappers=1",
            str(saida),
        ]
        propriedades = subprocess.run(
            comando, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=True
        ).stdout
        self.assertIn("sample_rate=16000", propriedades)
        self.assertIn("channels=1", propriedades)
        self.assertIn("codec_name=pcm_s16le", propriedades)

    def test_arquivo_corrompido_gera_erro_claro(self):
        falso_mp4 = self.raiz / "corrompido.mp4"
        falso_mp4.write_text("isto não é mídia de verdade", encoding="utf-8")
        with self.assertRaises(ErroExtracao) as contexto:
            extrair_audio(falso_mp4, self.raiz / "saida.wav")
        self.assertIn("corrompido.mp4", str(contexto.exception))


if __name__ == "__main__":
    unittest.main()
