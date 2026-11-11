"""
Testes do subsistema de transcrição: parser SRT do whisper.cpp, detecção de
idioma na saída do console e regras da fábrica de motores.
"""

import os
import stat
import tempfile
import unittest
from pathlib import Path

from media_para_texto.hardware import detectar_ambiente
from media_para_texto.transcricao import ErroMotor, OpcoesMotor, criar_motor
from media_para_texto.transcricao.motor_faster_whisper import ler_wav_mono_16k
from media_para_texto.transcricao.motor_whisper_cpp import (
    _converter_tempo_srt_segundos,
    _extrair_idioma,
    analisar_srt,
    localizar_binario_whisper_cpp,
)
from tests.suporte import FFMPEG_DISPONIVEL, gerar_wav_teste


SRT_EXEMPLO = """1
00:00:01,000 --> 00:00:04,500
Olá mundo, primeira fala.

2
00:00:05,000 --> 00:00:08,000
Segunda fala
em duas linhas.

3
00:01:02,250 --> 00:01:05,000
Última fala.
"""


class TestParserSrt(unittest.TestCase):
    """Verifica a interpretação de arquivos SRT gerados pelo whisper.cpp."""

    def test_parse_completo(self):
        segmentos = analisar_srt(SRT_EXEMPLO)
        self.assertEqual(len(segmentos), 3)
        self.assertEqual(segmentos[0].inicio, 1.0)
        self.assertEqual(segmentos[0].fim, 4.5)
        self.assertEqual(segmentos[0].texto, "Olá mundo, primeira fala.")
        # Múltiplas linhas de texto são justapostas em uma única linha.
        self.assertEqual(segmentos[1].texto, "Segunda fala em duas linhas.")
        self.assertAlmostEqual(segmentos[2].inicio, 62.25)

    def test_parse_crlf_e_bom(self):
        conteudo = "\ufeff" + SRT_EXEMPLO.replace("\n", "\r\n")
        segmentos = analisar_srt(conteudo)
        self.assertEqual(len(segmentos), 3)

    def test_bloco_malformado_e_ignorado(self):
        conteudo = "1\nsem linha de tempo\n\n2\n00:00:01,000 --> 00:00:02,000\nválido\n"
        segmentos = analisar_srt(conteudo)
        self.assertEqual(len(segmentos), 1)
        self.assertEqual(segmentos[0].texto, "válido")

    def test_bloco_sem_texto_e_ignorado(self):
        conteudo = "1\n00:00:01,000 --> 00:00:02,000\n\n"
        self.assertEqual(analisar_srt(conteudo), [])

    def test_sem_numeracao(self):
        conteudo = "00:00:01,000 --> 00:00:02,000\nfala sem índice\n"
        segmentos = analisar_srt(conteudo)
        self.assertEqual(len(segmentos), 1)

    def test_conversao_tempo(self):
        self.assertEqual(_converter_tempo_srt_segundos("01", "02", "03", "250"), 3723.25)
        self.assertEqual(_converter_tempo_srt_segundos("00", "00", "05", "0"), 5.0)


class TestExtrairIdioma(unittest.TestCase):
    """Verifica a detecção do idioma na saída de console do whisper.cpp."""

    def test_padrao_antigo(self):
        codigo, confianca = _extrair_idioma("main: detected language: PT (p = 0.99)")
        self.assertEqual(codigo, "pt")
        self.assertAlmostEqual(confianca, 0.99)

    def test_padrao_novo(self):
        codigo, confianca = _extrair_idioma(
            "whisper_cli: detected language: pt (p = 0.98) ..."
        )
        self.assertEqual(codigo, "pt")
        self.assertAlmostEqual(confianca, 0.98)

    def test_nao_encontrado(self):
        self.assertEqual(_extrair_idioma("nenhum padrão aqui"), (None, None))


class TestLocalizarBinario(unittest.TestCase):
    """Verifica a localização do executável whisper.cpp."""

    def _criar_binario_falso(self, pasta: Path, nome: str) -> Path:
        caminho = pasta / nome
        caminho.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        caminho.chmod(caminho.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return caminho

    def test_caminho_explicito(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            pasta = Path(pasta_str)
            binario = self._criar_binario_falso(pasta, "whisper-cli")
            self.assertEqual(localizar_binario_whisper_cpp(str(binario)), str(binario))

    def test_caminho_explicito_inexistente(self):
        self.assertIsNone(localizar_binario_whisper_cpp("/nao/existe/whisper-cli"))

    def test_variavel_de_ambiente(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            pasta = Path(pasta_str)
            binario = self._criar_binario_falso(pasta, "whisper-cli")
            original = os.environ.pop("WHISPER_CPP_BIN", None)
            os.environ["WHISPER_CPP_BIN"] = str(binario)
            try:
                self.assertEqual(localizar_binario_whisper_cpp(), str(binario))
            finally:
                os.environ.pop("WHISPER_CPP_BIN", None)
                if original is not None:
                    os.environ["WHISPER_CPP_BIN"] = original

    def test_procura_no_path(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            pasta = Path(pasta_str)
            self._criar_binario_falso(pasta, "whisper-cli")
            caminho_original = os.environ["PATH"]
            os.environ["PATH"] = f"{pasta}{os.pathsep}{caminho_original}"
            try:
                encontrado = localizar_binario_whisper_cpp()
                self.assertIsNotNone(encontrado)
                self.assertEqual(Path(encontrado).name, "whisper-cli")
            finally:
                os.environ["PATH"] = caminho_original


class TestLerWavMono16k(unittest.TestCase):
    """Verifica o decodificador WAV local do motor faster-whisper."""

    @unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
    def test_le_wav_padrao(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as pasta_str:
            pasta = Path(pasta_str)
            wav = pasta / "teste.wav"
            gerar_wav_teste(wav)
            amostras = ler_wav_mono_16k(wav)
            # 1 segundo a 16 kHz = 16000 amostras float32 entre -1 e 1.
            self.assertEqual(amostras.dtype, np.float32)
            self.assertEqual(len(amostras), 16000)
            self.assertLessEqual(abs(float(amostras.max())), 1.0)

    @unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
    def test_rejeita_wav_fora_do_padrao(self):
        import subprocess as sp

        with tempfile.TemporaryDirectory() as pasta_str:
            pasta = Path(pasta_str)
            wav_44k = pasta / "fora.wav"
            # Gera WAV estéreo 44,1 kHz (fora do padrão do pipeline).
            sp.run(
                [
                    "ffmpeg", "-nostdin", "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-ar", "44100", "-ac", "2", str(wav_44k),
                ],
                check=True,
            )
            with self.assertRaises(ErroMotor) as contexto:
                ler_wav_mono_16k(wav_44k)
            self.assertIn("fora do padrão", str(contexto.exception))


class TestCriarMotor(unittest.TestCase):
    """Verifica as regras de resolução da fábrica de motores."""

    def test_motor_invalido(self):
        with self.assertRaises(ErroMotor):
            criar_motor(OpcoesMotor(motor="motor-inexistente"))

    def test_dispositivo_invalido(self):
        with self.assertRaises(ErroMotor):
            criar_motor(OpcoesMotor(dispositivo="tpu"))

    def test_whispercpp_exige_modelo(self):
        with self.assertRaises(ErroMotor) as contexto:
            criar_motor(OpcoesMotor(motor="whisper.cpp"))
        self.assertIn("GGML", str(contexto.exception))

    def test_resolucao_de_modelo_por_caminho_local(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            modelo_local = Path(pasta_str) / "modelo"
            modelo_local.mkdir()
            ambiente = detectar_ambiente()
            opcoes = OpcoesMotor(modelo=str(modelo_local))
            from media_para_texto.transcricao.fabrica import _resolver_modelo_faster_whisper

            resolvido = _resolver_modelo_faster_whisper(opcoes, ambiente)
            self.assertEqual(resolvido, str(modelo_local))


if __name__ == "__main__":
    unittest.main()
