"""
Testes do pipeline de orquestração usando um motor STT simulado.

O motor falso valida o contrato MotorTranscricao — prova de que qualquer
motor (faster-whisper, whisper.cpp ou futuro) pode ser plugado sem alterar
o pipeline. A extração de áudio usa um WAV real gerado via FFmpeg.
"""

import shutil
import unittest
from pathlib import Path

from media_para_texto.pipeline import (
    OpcoesSaida,
    processar_arquivo,
    processar_lote,
)
from media_para_texto.transcricao.base import (
    MotorTranscricao,
    ResultadoTranscricao,
    Segmento,
)
from tests.suporte import FFMPEG_DISPONIVEL, gerar_video_teste, gerar_wav_teste


class MotorFalso(MotorTranscricao):
    """
    Motor STT de testes: retorna segmentos fixos sem executar IA.

    Simula um motor carregado (contagem de fechar()) e registra os WAVs
    recebidos, permitindo verificar o contrato de chamada do pipeline.
    """

    nome = "motor-falso"
    modelo = "modelo-falso"
    dispositivo = "cpu"
    tarefa = "transcrever"

    def __init__(
        self,
        segmentos: list[Segmento] | None = None,
        idioma: str = "pt",
        confianca: float = 0.97,
    ) -> None:
        self._segmentos = segmentos or [
            Segmento(0.0, 12.0, "Primeira frase da fala detectada."),
            Segmento(12.0, 25.0, "Segunda frase que continua o raciocínio."),
            Segmento(25.0, 31.0, "Terceira frase encerrando o bloco."),
        ]
        self._idioma = idioma
        self._confianca = confianca
        self.chamadas_fechar = 0
        self.wavs_recebidos: list[Path] = []

    def transcrever(
        self,
        caminho_wav: Path,
        ao_progresso: object = None,
    ) -> ResultadoTranscricao:
        self.wavs_recebidos.append(caminho_wav)
        if not caminho_wav.is_file():
            raise RuntimeError("WAV de entrada não existe")
        if callable(ao_progresso):
            ao_progresso(0.5)
            ao_progresso(1.0)
        return ResultadoTranscricao(
            segmentos=self._segmentos,
            idioma=self._idioma,
            confianca_idioma=self._confianca,
            duracao_audio=31.0,
        )

    def fechar(self) -> None:
        self.chamadas_fechar += 1


@unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
class TestProcessarArquivo(unittest.TestCase):
    """Verifica o fluxo completo extração -> transcrição -> saída."""

    def setUp(self):
        import tempfile

        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self.wav = self.raiz / "aula.wav"
        gerar_wav_teste(self.wav)
        self.destino = self.raiz / "saida"
        self.destino.mkdir()

    def tearDown(self):
        self._pasta.cleanup()

    def test_gera_markdown_e_srt(self):
        relatorio = processar_arquivo(
            self.wav,
            MotorFalso(),
            OpcoesSaida(destino=self.destino),
        )
        self.assertEqual(relatorio.status, "ok")
        self.assertEqual(relatorio.caminho_md, self.destino / "aula.md")
        self.assertEqual(relatorio.caminho_srt, self.destino / "aula.srt")
        self.assertEqual(relatorio.idioma, "pt")

        conteudo_md = (self.destino / "aula.md").read_text(encoding="utf-8")
        self.assertIn("# Transcrição — aula.wav", conteudo_md)
        self.assertIn("**Idioma detectado:** Português (pt) — confiança 97%", conteudo_md)
        self.assertIn("motor-falso", conteudo_md)
        # Blocos respeitam os alvos padrão de 30s / 500 caracteres.
        self.assertIn("[00:00] Primeira frase da fala detectada.", conteudo_md)

        conteudo_srt = (self.destino / "aula.srt").read_text(encoding="utf-8")
        self.assertIn("00:00:12,000 --> 00:00:25,000", conteudo_srt)

    def test_sem_srt_quando_solicitado(self):
        relatorio = processar_arquivo(
            self.wav,
            MotorFalso(),
            OpcoesSaida(destino=self.destino, gerar_srt=False),
        )
        self.assertEqual(relatorio.status, "ok")
        self.assertTrue((self.destino / "aula.md").is_file())
        self.assertFalse((self.destino / "aula.srt").exists())

    def test_destino_padrao_e_ao_lado_da_origem(self):
        relatorio = processar_arquivo(self.wav, MotorFalso(), OpcoesSaida())
        self.assertEqual(relatorio.caminho_md, self.wav.with_suffix(".md"))
        self.assertTrue((self.raiz / "aula.md").is_file())

    def test_pula_quando_markdown_existe(self):
        opcoes = OpcoesSaida(destino=self.destino)
        primeiro = processar_arquivo(self.wav, MotorFalso(), opcoes)
        self.assertEqual(primeiro.status, "ok")

        segundo = processar_arquivo(self.wav, MotorFalso(), opcoes)
        self.assertEqual(segundo.status, "pulado")
        # O conteúdo original permanece intacto (sem retrabalho em lotes retomados).
        self.assertEqual(
            (self.destino / "aula.md").read_text(encoding="utf-8"),
            primeiro.caminho_md.read_text(encoding="utf-8"),
        )

    def test_sobrescrever_quando_solicitado(self):
        opcoes = OpcoesSaida(destino=self.destino, sobrescrever=True)
        primeiro = processar_arquivo(self.wav, MotorFalso(), opcoes)
        segundo = processar_arquivo(self.wav, MotorFalso(), opcoes)
        self.assertEqual(primeiro.status, "ok")
        self.assertEqual(segundo.status, "ok")

    def test_colisao_de_nomes_no_lote_ganha_sufixo(self):
        # Duas origens com o mesmo nome base ("aula") no mesmo destino.
        segunda = self.raiz / "sub"
        segunda.mkdir()
        shutil.copy(self.wav, segunda / "aula.wav")

        opcoes = OpcoesSaida(destino=self.destino)
        motor = MotorFalso()
        reservados: set[Path] = set()

        primeiro = processar_arquivo(self.wav, motor, opcoes, reservados)
        segundo = processar_arquivo(segunda / "aula.wav", motor, opcoes, reservados)

        self.assertEqual(primeiro.caminho_md, self.destino / "aula.md")
        self.assertEqual(segundo.caminho_md, self.destino / "aula_2.md")
        self.assertTrue((self.destino / "aula_2.srt").is_file())

    def test_extensao_nao_suportada(self):
        falso = self.raiz / "imagem.png"
        falso.write_bytes(b"\x89PNG")
        relatorio = processar_arquivo(falso, MotorFalso(), OpcoesSaida(destino=self.destino))
        self.assertEqual(relatorio.status, "erro")
        self.assertIn("não suportada", relatorio.erro)

    def test_arquivo_sem_assinatura_e_rejeitado_antes_do_ffmpeg(self):
        # Zero Trust: um .mp4 que não tem magic bytes de MP4 nem chega ao FFmpeg.
        falso_mp4 = self.raiz / "quebrado.mp4"
        falso_mp4.write_text("não é mídia", encoding="utf-8")
        relatorio = processar_arquivo(falso_mp4, MotorFalso(), OpcoesSaida(destino=self.destino))
        self.assertEqual(relatorio.status, "erro")
        self.assertIn("Assinatura inválida", relatorio.erro)

    def test_erro_de_extracao_e_reportado(self):
        # Assinatura válida, conteúdo corrompido: a falha agora vem do FFmpeg.
        falso_mp4 = self.raiz / "quebrado.mp4"
        falso_mp4.write_bytes(b"\x00\x00\x00\x18ftypisom" + b"lixo" * 100)
        relatorio = processar_arquivo(falso_mp4, MotorFalso(), OpcoesSaida(destino=self.destino))
        self.assertEqual(relatorio.status, "erro")
        self.assertIn("Falha ao extrair", relatorio.erro)

    def test_progresso_e_repassado_ao_motor(self):
        # O pipeline sinaliza o início (0.0, após a extração) e repassa ao
        # motor o callback que recebe as frações da transcrição.
        fracoes: list[float] = []
        relatorio = processar_arquivo(
            self.wav,
            MotorFalso(),
            OpcoesSaida(destino=self.destino),
            ao_progresso=fracoes.append,
        )
        self.assertEqual(relatorio.status, "ok")
        self.assertEqual(fracoes, [0.0, 0.5, 1.0])

    def test_sem_progresso_o_motor_e_chamado_como_antes(self):
        # Compatibilidade: sem callback, a chamada antiga (só o WAV) é mantida.
        motor = MotorFalso()
        processar_arquivo(self.wav, motor, OpcoesSaida(destino=self.destino))
        # O motor recebe o WAV temporário normalizado pela extração.
        self.assertEqual([caminho.name for caminho in motor.wavs_recebidos], ["audio.wav"])


@unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
class TestLegendagemNoPipeline(unittest.TestCase):
    """Verifica a queima de legendas integrada ao pipeline (--legendar)."""

    def setUp(self):
        import tempfile

        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self.video = self.raiz / "aula.mp4"
        gerar_video_teste(self.video, duracao_segundos=3.0)
        self.destino = self.raiz / "saida"
        self.destino.mkdir()

    def tearDown(self):
        self._pasta.cleanup()

    def test_legenda_queimada_no_video(self):
        relatorio = processar_arquivo(
            self.video,
            MotorFalso(),
            OpcoesSaida(destino=self.destino, legendar=True),
        )
        self.assertEqual(relatorio.status, "ok")
        self.assertIsNone(relatorio.aviso)
        self.assertTrue(relatorio.caminho_md.is_file())
        self.assertTrue(relatorio.caminho_srt.is_file())
        self.assertIsNotNone(relatorio.caminho_video_legendado)
        self.assertTrue(relatorio.caminho_video_legendado.is_file())
        self.assertEqual(
            relatorio.caminho_video_legendado.name, "aula_legendado.mp4"
        )

    def test_audio_puro_gera_aviso_sem_queima(self):
        wav = self.raiz / "som.wav"
        gerar_wav_teste(wav)
        relatorio = processar_arquivo(
            wav,
            MotorFalso(),
            OpcoesSaida(destino=self.destino, legendar=True),
        )
        self.assertEqual(relatorio.status, "ok")
        self.assertIsNone(relatorio.caminho_video_legendado)
        self.assertIsNotNone(relatorio.aviso)
        self.assertIn("sem fluxo de vídeo", relatorio.aviso)
        # O .srt continua sendo gerado (útil por si só).
        self.assertTrue((self.destino / "som.srt").is_file())

    def test_srt_gerado_para_queima_mesmo_com_sem_srt(self):
        relatorio = processar_arquivo(
            self.video,
            MotorFalso(),
            OpcoesSaida(destino=self.destino, legendar=True, gerar_srt=False),
        )
        self.assertEqual(relatorio.status, "ok")
        # A queima exige o .srt: ele é gerado internamente mesmo com --sem-srt.
        self.assertTrue((self.destino / "aula.srt").is_file())

    def test_sem_legendar_nao_gera_video(self):
        relatorio = processar_arquivo(
            self.video,
            MotorFalso(),
            OpcoesSaida(destino=self.destino),
        )
        self.assertEqual(relatorio.status, "ok")
        self.assertIsNone(relatorio.caminho_video_legendado)
        self.assertFalse((self.destino / "aula_legendado.mp4").exists())


@unittest.skipUnless(FFMPEG_DISPONIVEL, "FFmpeg não instalado no ambiente")
class TestProcessarLote(unittest.TestCase):
    """Verifica o processamento em lote e a liberação do motor."""

    def setUp(self):
        import tempfile

        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        for nome in ("um.wav", "dois.wav"):
            gerar_wav_teste(self.raiz / nome)
        self.destino = self.raiz / "saida"
        self.destino.mkdir()

    def tearDown(self):
        self._pasta.cleanup()

    def test_lote_transcreve_todos_e_fecha_motor(self):
        motor = MotorFalso()
        relatorios = processar_lote(
            [self.raiz / "um.wav", self.raiz / "dois.wav"],
            motor,
            OpcoesSaida(destino=self.destino),
        )
        self.assertEqual([r.status for r in relatorios], ["ok", "ok"])
        self.assertEqual(motor.chamadas_fechar, 1)
        self.assertEqual(len(motor.wavs_recebidos), 2)
        self.assertTrue((self.destino / "um.md").is_file())
        self.assertTrue((self.destino / "dois.md").is_file())


if __name__ == "__main__":
    unittest.main()
