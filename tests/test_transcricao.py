"""
Testes do subsistema de transcrição: parser SRT do whisper.cpp, detecção de
idioma na saída do console e regras da fábrica de motores.
"""

import os
import stat
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

import media_para_texto.transcricao.motor_faster_whisper as motor_faster_whisper
from media_para_texto.hardware import detectar_ambiente
from media_para_texto.transcricao import ErroMotor, OpcoesMotor, criar_motor
from media_para_texto.transcricao.motor_faster_whisper import (
    MotorFasterWhisper,
    ler_wav_mono_16k,
)
from media_para_texto.transcricao.motor_whisper_cpp import (
    _converter_tempo_srt_segundos,
    _extrair_idioma,
    analisar_arquivo_srt,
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

    def test_analisar_arquivo_srt_equivale_ao_conteudo(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            caminho = Path(pasta_str) / "legenda.srt"
            caminho.write_text(SRT_EXEMPLO, encoding="utf-8")
            self.assertEqual(
                analisar_arquivo_srt(caminho), analisar_srt(SRT_EXEMPLO)
            )

    def test_analisar_arquivo_srt_inexistente_gera_erro(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            with self.assertRaises(ErroMotor) as contexto:
                analisar_arquivo_srt(Path(pasta_str) / "ausente.srt")
        self.assertIn("SRT ilegível", str(contexto.exception))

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

    @unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
    def test_leitura_em_blocos_preserva_as_amostras(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as pasta_str:
            wav = Path(pasta_str) / "teste.wav"
            gerar_wav_teste(wav)
            esperado = ler_wav_mono_16k(wav)
            with mock.patch.object(
                motor_faster_whisper, "_TAMANHO_BLOCO_AMOSTRAS", 1024
            ):
                obtido = ler_wav_mono_16k(wav)

        self.assertEqual(len(obtido), len(esperado))
        self.assertTrue(np.array_equal(obtido, esperado))

    @unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
    def test_limite_de_amostras_orienta_dividir_o_audio(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            wav = Path(pasta_str) / "teste.wav"
            gerar_wav_teste(wav)
            with mock.patch.object(
                motor_faster_whisper, "_LIMITE_AMOSTRAS_WAV", 100
            ):
                with self.assertRaises(ErroMotor) as contexto:
                    ler_wav_mono_16k(wav)
        self.assertIn("Divida o áudio", str(contexto.exception))

    @unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
    def test_leitura_em_blocos_mantem_pico_de_memoria_baixo(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            wav = Path(pasta_str) / "teste.wav"
            gerar_wav_teste(wav, duracao_segundos=2.0)
            ler_wav_mono_16k(wav)  # aquece imports e caches antes de medir

            ja_rastreando = tracemalloc.is_tracing()
            if not ja_rastreando:
                tracemalloc.start()
            tracemalloc.reset_peak()
            antes = tracemalloc.get_traced_memory()[0]
            try:
                with mock.patch.object(
                    motor_faster_whisper, "_TAMANHO_BLOCO_AMOSTRAS", 4096
                ):
                    amostras = ler_wav_mono_16k(wav)
                _, pico = tracemalloc.get_traced_memory()
            finally:
                if not ja_rastreando:
                    tracemalloc.stop()

        # 2 s a 16 kHz = 32.000 amostras (128 KiB de float32); o pico extra
        # precisa ficar bem abaixo de 2 MiB mesmo com blocos pequenos.
        self.assertEqual(len(amostras), 32000)
        self.assertLess(pico - antes, 2 * 1024 * 1024)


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


class TestDownloadDeModelo(unittest.TestCase):
    """Verifica o opt-in explícito para baixar modelos do faster-whisper."""

    def _criar_motor(self, **extra: object) -> MotorFasterWhisper:
        """Cria o motor em CPU com o carregador real substituído por um dublê."""
        return MotorFasterWhisper(
            modelo="modelo-de-teste-inexistente",
            dispositivo="cpu",
            tipo_computacao="int8",
            idioma=None,
            **extra,  # type: ignore[arg-type]
        )

    def test_sem_opt_in_falha_quando_modelo_nao_esta_no_cache(self):
        with mock.patch(
            "faster_whisper.utils.download_model",
            side_effect=OSError("ausente no cache"),
        ), mock.patch("faster_whisper.WhisperModel") as modelo_mock:
            with self.assertRaises(ErroMotor) as contexto:
                self._criar_motor()

        # Nada é carregado e a mensagem ensina como autorizar o download.
        modelo_mock.assert_not_called()
        mensagem = str(contexto.exception)
        self.assertIn("cache local", mensagem)
        self.assertIn("--baixar-modelo", mensagem)

    def test_modelo_em_cache_carrega_sem_rede(self):
        with mock.patch(
            "faster_whisper.utils.download_model", return_value="/cache/modelo"
        ) as download_mock, mock.patch("faster_whisper.WhisperModel") as modelo_mock:
            self._criar_motor()

        download_mock.assert_called_once_with(
            "modelo-de-teste-inexistente", local_files_only=True
        )
        self.assertTrue(modelo_mock.call_args.kwargs["local_files_only"])

    def test_opt_in_autoriza_o_download(self):
        with mock.patch(
            "faster_whisper.utils.download_model"
        ) as download_mock, mock.patch("faster_whisper.WhisperModel") as modelo_mock:
            self._criar_motor(permitir_download_modelo=True)

        download_mock.assert_not_called()
        self.assertFalse(modelo_mock.call_args.kwargs["local_files_only"])

    def test_caminho_local_dispensa_checagem_de_cache(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch(
            "faster_whisper.utils.download_model"
        ) as download_mock, mock.patch("faster_whisper.WhisperModel") as modelo_mock:
            MotorFasterWhisper(
                modelo=pasta,
                dispositivo="cpu",
                tipo_computacao="int8",
                idioma=None,
            )

        download_mock.assert_not_called()
        self.assertTrue(modelo_mock.call_args.kwargs["local_files_only"])


if __name__ == "__main__":
    unittest.main()
