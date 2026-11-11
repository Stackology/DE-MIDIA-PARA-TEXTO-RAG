"""
Testes do trabalhador da GUI (gui.trabalhador).

Os casos rodam sem janela e sem rede: baixar_midia, detectar_ambiente,
criar_motor e processar_arquivo são substituídos por dublês que registram
as chamadas, validando a orquestração (parâmetros, notificações, tratamento
de erros e o fechamento do motor).
"""

import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.download import ErroDownload
from media_para_texto.gui import trabalhador
from media_para_texto.gui.trabalhador import (
    ErroEntradaInvalida,
    ExecucaoPipeline,
    PASTA_TRANSCRICOES,
    validar_idioma,
)
from media_para_texto.pipeline import RelatorioProcessamento


class TestValidarIdioma(unittest.TestCase):
    """Verifica a validação do idioma (mesma regra da CLI)."""

    def test_codigo_minusculo_e_aceito(self):
        self.assertEqual(validar_idioma("pt"), "pt")

    def test_maiusculas_sao_normalizadas(self):
        self.assertEqual(validar_idioma("EN"), "en")

    def test_auto_deteca_idioma_automaticamente(self):
        self.assertIsNone(validar_idioma("auto"))

    def test_valor_invalido_levanta_erro_claro(self):
        with self.assertRaises(ErroEntradaInvalida) as contexto:
            validar_idioma("portugues")
        self.assertIn("ISO", str(contexto.exception))

    def test_valor_vazio_levanta_erro(self):
        with self.assertRaises(ErroEntradaInvalida):
            validar_idioma("")


class _MotorFalso:
    """Motor de transcrição dublê: apenas registra o fechamento."""

    nome = "falso"
    modelo = "falso"
    dispositivo = "cpu"
    tarefa = "transcrever"

    def __init__(self) -> None:
        self.fechado = False

    def transcrever(self, caminho_wav: Path) -> object:
        raise AssertionError("não deve transcrever: processar_arquivo é dublado")

    def fechar(self) -> None:
        self.fechado = True


class TestExecucaoPipeline(unittest.TestCase):
    """Valida a orquestração do pipeline em segundo plano (com dublês)."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)

        # Mídia "baixada" e o .md que o pipeline fictício "geraria".
        self.midia = self.raiz / "video.mp4"
        self.midia.write_bytes(b"x")
        self.md = self.raiz / "video.md"
        self.md.write_text("# Transcrição\n\n[00:00] Conteúdo.", encoding="utf-8")

        self.progressos: list[str] = []
        self.conclusoes: list[tuple[str, list[Path]]] = []
        self.falhas: list[str] = []

    def tearDown(self):
        self._pasta.cleanup()

    def _executar_com_dubles(
        self,
        midias: list[Path],
        relatorios: list[RelatorioProcessamento],
        so_audio: bool = False,
    ) -> types.SimpleNamespace:
        """
        Executa o pipeline com o backend dublado e devolve os dublês.

        Args:
            midias (list[Path]): Caminhos que o download "baixa".
            relatorios (list[RelatorioProcessamento]): Relatórios que
                processar_arquivo devolve, na ordem das mídias.
            so_audio (bool): Modo "Apenas Áudio (MP3)" do seletor da GUI.

        Returns:
            types.SimpleNamespace: Dublês (motor, fabrica, processar,
                baixar_video, baixar_audio) para inspecionar as chamadas.
        """
        execucao = ExecucaoPipeline(
            url="https://exemplo.com/video",
            idioma="pt",
            so_audio=so_audio,
            ao_progresso=self.progressos.append,
            ao_concluir=lambda texto, caminhos: self.conclusoes.append(
                (texto, caminhos)
            ),
            ao_falhar=self.falhas.append,
        )
        motor = _MotorFalso()
        with mock.patch.object(
            trabalhador,
            "baixar_midia",
            return_value=[] if so_audio else midias,
        ) as baixar_video, mock.patch.object(
            trabalhador,
            "baixar_midia_apenas_audio",
            return_value=midias if so_audio else [],
        ) as baixar_audio, mock.patch.object(
            trabalhador, "detectar_ambiente", return_value=object()
        ), mock.patch.object(
            trabalhador, "criar_motor", return_value=motor
        ) as fabrica, mock.patch.object(
            trabalhador, "processar_arquivo", side_effect=relatorios
        ) as processar:
            execucao.executar()
        return types.SimpleNamespace(
            motor=motor,
            fabrica=fabrica,
            processar=processar,
            baixar_video=baixar_video,
            baixar_audio=baixar_audio,
        )

    def test_fluxo_completo_notifica_conclusao(self):
        relatorio = RelatorioProcessamento(
            origem=self.midia, status="ok", caminho_md=self.md
        )
        dubles = self._executar_com_dubles([self.midia], [relatorio])

        self.assertEqual(self.falhas, [])
        self.assertEqual(
            self.conclusoes, [(self.md.read_text(encoding="utf-8"), [self.md])]
        )
        # O download usa a pasta da CLI (temp_downloads).
        dubles.baixar_video.assert_called_once_with(
            "https://exemplo.com/video", trabalhador.PASTA_DOWNLOADS
        )
        dubles.baixar_audio.assert_not_called()
        # processar_arquivo recebe (midia, motor, opcoes com destino, reservados).
        argumentos, _nomeados = dubles.processar.call_args
        self.assertEqual(argumentos[0], self.midia)
        self.assertIs(argumentos[1], dubles.motor)
        self.assertEqual(argumentos[2].destino, PASTA_TRANSCRICOES)
        # O motor é fechado ao final (libera VRAM/memória).
        self.assertTrue(dubles.motor.fechado)
        # O progresso informa download e transcrição.
        self.assertTrue(self.progressos[0].startswith("Baixando mídia"))
        self.assertTrue(any(self.midia.name in p for p in self.progressos))

    def test_seletor_apenas_audio_usa_baixadora_de_audio(self):
        relatorio = RelatorioProcessamento(
            origem=self.midia, status="ok", caminho_md=self.md
        )
        dubles = self._executar_com_dubles([self.midia], [relatorio], so_audio=True)

        dubles.baixar_audio.assert_called_once_with(
            "https://exemplo.com/video", trabalhador.PASTA_DOWNLOADS
        )
        dubles.baixar_video.assert_not_called()
        self.assertEqual(len(self.conclusoes), 1)
        self.assertEqual(self.falhas, [])

    def test_erro_de_download_notifica_falha(self):
        with mock.patch.object(
            trabalhador, "baixar_midia", side_effect=ErroDownload("sem rede")
        ):
            self._executar_e_coletar()
        self.assertEqual(len(self.falhas), 1)
        self.assertIn("Falha no download", self.falhas[0])
        self.assertIn("sem rede", self.falhas[0])
        self.assertEqual(self.conclusoes, [])

    def test_erro_por_midia_notifica_falha_e_fecha_motor(self):
        relatorio = RelatorioProcessamento(
            origem=self.midia, status="erro", erro="áudio ilegível"
        )
        dubles = self._executar_com_dubles([self.midia], [relatorio])
        self.assertEqual(self.falhas, [f"{self.midia.name}: áudio ilegível"])
        self.assertEqual(self.conclusoes, [])
        self.assertTrue(dubles.motor.fechado)

    def test_midia_pulada_mostra_transcricao_existente(self):
        # Retomada: .md já existente vira status "pulado" com caminho válido.
        relatorio = RelatorioProcessamento(
            origem=self.midia, status="pulado", caminho_md=self.md
        )
        self._executar_com_dubles([self.midia], [relatorio])
        self.assertEqual(self.falhas, [])
        self.assertEqual(len(self.conclusoes), 1)

    def test_idioma_e_repassado_ao_motor(self):
        relatorio = RelatorioProcessamento(
            origem=self.midia, status="ok", caminho_md=self.md
        )
        dubles = self._executar_com_dubles([self.midia], [relatorio])
        opcoes_motor = dubles.fabrica.call_args.args[0]
        self.assertEqual(opcoes_motor.idioma, "pt")

    def _executar_e_coletar(self) -> None:
        """Executa a execução padrão (setUp) sem dublar o download."""
        ExecucaoPipeline(
            url="https://exemplo.com/video",
            idioma="pt",
            so_audio=False,
            ao_progresso=self.progressos.append,
            ao_concluir=lambda texto, caminhos: self.conclusoes.append(
                (texto, caminhos)
            ),
            ao_falhar=self.falhas.append,
        ).executar()


class TestFioSegundoPlano(unittest.TestCase):
    """Verifica o fio criado por iniciar() (daemon, não bloqueante)."""

    @staticmethod
    def _execucao_capturadora(eventos: list[str]) -> ExecucaoPipeline:
        """Cria uma execução que registra as notificações em *eventos*."""
        return ExecucaoPipeline(
            url="https://exemplo.com/video",
            idioma=None,
            so_audio=False,
            ao_progresso=eventos.append,
            ao_concluir=lambda texto, caminhos: eventos.append("concluiu"),
            ao_falhar=lambda mensagem: eventos.append("falhou"),
        )

    def test_iniciar_executa_em_fio_daemon(self):
        eventos: list[str] = []
        execucao = self._execucao_capturadora(eventos)
        with mock.patch.object(
            trabalhador, "baixar_midia", side_effect=ErroDownload("indisponível")
        ):
            fio = execucao.iniciar()
            self.assertTrue(fio.daemon)
            fio.join(timeout=5)
        self.assertFalse(fio.is_alive())
        self.assertIn("falhou", eventos)
        self.assertFalse(execucao.em_execucao)

    def test_em_execucao_reflete_o_fio(self):
        eventos: list[str] = []
        execucao = self._execucao_capturadora(eventos)
        self.assertFalse(execucao.em_execucao)
        with mock.patch.object(
            trabalhador, "baixar_midia", side_effect=ErroDownload("x")
        ):
            fio = execucao.iniciar()
            fio.join(timeout=5)
        self.assertIsInstance(fio, threading.Thread)
        self.assertFalse(execucao.em_execucao)


if __name__ == "__main__":
    unittest.main()
