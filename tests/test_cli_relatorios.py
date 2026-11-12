"""
Testes de media_para_texto.cli.relatorios (mensagens do terminal).

Verifica a composição das linhas de status por arquivo e do resumo final
do lote a partir de relatórios do pipeline.
"""

import unittest
from pathlib import Path

from media_para_texto.cli.gif import RelatorioGif
from media_para_texto.cli.relatorios import (
    descrever_relatorio,
    descrever_relatorio_gif,
    descrever_resumo_gif,
    descrever_resumo_lote,
)
from media_para_texto.pipeline import RelatorioProcessamento


class TestDescreverRelatorio(unittest.TestCase):
    """Verifica a linha de status por arquivo processado."""

    def test_ok_completo(self):
        relatorio = RelatorioProcessamento(
            origem=Path("aula.mp4"),
            status="ok",
            caminho_md=Path("saida/aula.md"),
            idioma="pt",
            duracao_midia=754.0,
            segundos_gastos=12.5,
        )
        linha = descrever_relatorio(relatorio)
        self.assertIn("ok -> saida/aula.md", linha)
        self.assertIn("Português", linha)
        self.assertIn("mídia 12:34", linha)
        self.assertIn("processado em 0:12", linha)

    def test_ok_com_video_legendado_e_aviso(self):
        relatorio = RelatorioProcessamento(
            origem=Path("aula.mp4"),
            status="ok",
            caminho_md=Path("aula.md"),
            caminho_video_legendado=Path("aula_legendado.mp4"),
            aviso="queima pulada",
        )
        linha = descrever_relatorio(relatorio)
        self.assertIn("vídeo legendado: aula_legendado.mp4", linha)
        self.assertIn("AVISO: queima pulada", linha)

    def test_pulado(self):
        relatorio = RelatorioProcessamento(
            origem=Path("aula.mp4"),
            status="pulado",
            caminho_md=Path("aula.md"),
        )
        linha = descrever_relatorio(relatorio)
        self.assertIn("pulado", linha)
        self.assertIn("--sobrescrever", linha)

    def test_erro(self):
        relatorio = RelatorioProcessamento(
            origem=Path("aula.mp4"),
            status="erro",
            erro="Falha ao extrair áudio",
        )
        self.assertEqual(descrever_relatorio(relatorio), "ERRO: Falha ao extrair áudio")


class TestDescreverResumoLote(unittest.TestCase):
    """Verifica o resumo final do lote."""

    def test_lote_vazio(self):
        self.assertEqual(descrever_resumo_lote([]), "Concluído: 0 transcrito(s), 0 pulado(s), 0 com erro.")

    def test_contagens_misturadas(self):
        relatorios = [
            RelatorioProcessamento(origem=Path("a.mp4"), status="ok"),
            RelatorioProcessamento(origem=Path("b.mp4"), status="ok"),
            RelatorioProcessamento(origem=Path("c.mp4"), status="pulado"),
            RelatorioProcessamento(origem=Path("d.mp4"), status="erro", erro="x"),
        ]
        resumo = descrever_resumo_lote(relatorios)
        self.assertIn("2 transcrito(s)", resumo)
        self.assertIn("1 pulado(s)", resumo)
        self.assertIn("1 com erro", resumo)
        self.assertNotIn("legendado", resumo)

    def test_conta_videos_legendados(self):
        relatorios = [
            RelatorioProcessamento(
                origem=Path("a.mp4"),
                status="ok",
                caminho_video_legendado=Path("a_legendado.mp4"),
            ),
        ]
        resumo = descrever_resumo_lote(relatorios)
        self.assertIn("1 vídeo(s) legendado(s)", resumo)


class TestDescreverRelatorioGif(unittest.TestCase):
    """Verifica as mensagens do modo --gif."""

    def test_ok(self):
        relatorio = RelatorioGif(Path("a.mp4"), Path("midias/a.gif"), "ok")
        self.assertEqual(descrever_relatorio_gif(relatorio), "ok -> midias/a.gif")

    def test_pulado(self):
        relatorio = RelatorioGif(Path("a.mp4"), Path("midias/a.gif"), "pulado")
        linha = descrever_relatorio_gif(relatorio)
        self.assertIn("pulado", linha)
        self.assertIn("--sobrescrever", linha)

    def test_erro(self):
        relatorio = RelatorioGif(
            Path("a.mp4"), Path("midias/a.gif"), "erro", "ffmpeg falhou"
        )
        self.assertEqual(descrever_relatorio_gif(relatorio), "ERRO: ffmpeg falhou")

    def test_resumo_do_lote(self):
        relatorios = [
            RelatorioGif(Path("a.mp4"), Path("midias/a.gif"), "ok"),
            RelatorioGif(Path("b.mp4"), Path("midias/b.gif"), "ok"),
            RelatorioGif(Path("c.mp4"), Path("midias/c.gif"), "pulado"),
            RelatorioGif(Path("d.mp4"), Path("midias/d.gif"), "erro", "x"),
        ]
        resumo = descrever_resumo_gif(relatorios)
        self.assertIn("2 GIF(s) gerado(s)", resumo)
        self.assertIn("1 pulado(s)", resumo)
        self.assertIn("1 com erro", resumo)


if __name__ == "__main__":
    unittest.main()
