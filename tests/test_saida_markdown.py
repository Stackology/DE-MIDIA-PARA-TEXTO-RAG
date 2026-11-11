"""
Testes de media_para_texto.saida.markdown (documento .md gerado).
"""

import unittest

from media_para_texto.saida.blocos import Bloco
from media_para_texto.saida.markdown import (
    MetadadosTranscricao,
    construir_metadados,
    gerar_markdown,
)
from media_para_texto.transcricao.base import ResultadoTranscricao, Segmento


class TestGerarMarkdown(unittest.TestCase):
    """Verifica a estrutura do Markdown gerado."""

    def _metadados(self) -> MetadadosTranscricao:
        return MetadadosTranscricao(
            idioma="pt",
            confianca_idioma=0.982,
            duracao_midia=754.0,
            motor="faster-whisper",
            modelo="small",
            dispositivo="cuda",
        )

    def test_estrutura_completa(self):
        blocos = [
            Bloco(inicio=0.0, fim=30.0, texto="Primeiro bloco de fala."),
            Bloco(inicio=30.5, fim=40.0, texto="Segundo bloco de fala."),
        ]
        conteudo = gerar_markdown("aula.mp4", blocos, self._metadados())
        self.assertIn("# Transcrição — aula.mp4", conteudo)
        self.assertIn("- **Arquivo original:** `aula.mp4`", conteudo)
        self.assertIn("- **Idioma detectado:** Português (pt) — confiança 98%", conteudo)
        self.assertIn("- **Duração da mídia:** 12:34", conteudo)
        self.assertIn("- **Motor de transcrição:** faster-whisper (dispositivo: cuda)", conteudo)
        self.assertIn("## Transcrição", conteudo)
        self.assertIn("[00:00] Primeiro bloco de fala.", conteudo)
        self.assertIn("[00:30] Segundo bloco de fala.", conteudo)

    def test_sem_fala(self):
        conteudo = gerar_markdown("vazio.wav", [], self._metadados())
        self.assertIn("_(Nenhuma fala detectada no áudio.)_", conteudo)

    def test_idioma_desconhecido(self):
        metadados = MetadadosTranscricao(motor="whisper.cpp", modelo="ggml")
        conteudo = gerar_markdown("a.wav", [], metadados)
        self.assertIn("- **Idioma detectado:** desconhecido", conteudo)

    def test_sem_data_por_padrao_deterministico(self):
        conteudo = gerar_markdown("a.wav", [], self._metadados())
        self.assertNotIn("Gerado em", conteudo)

    def test_com_data_quando_solicitado(self):
        from datetime import date

        metadados = self._metadados()
        metadados.data_geracao = date(2026, 11, 10)
        conteudo = gerar_markdown("a.wav", [], metadados)
        self.assertIn("**Gerado em:** 2026-11-10", conteudo)

    def test_tarefa_traduzir(self):
        metadados = self._metadados()
        metadados.tarefa = "traduzir"
        conteudo = gerar_markdown("a.wav", [], metadados)
        self.assertIn("**Tarefa:** tradução (saída em inglês)", conteudo)

    def test_versao_do_rodape_e_a_do_pacote(self):
        from media_para_texto.versao import __versao__

        conteudo = gerar_markdown("a.wav", [], self._metadados())
        self.assertIn(f"media-para-texto v{__versao__}", conteudo)


class TestConstruirMetadados(unittest.TestCase):
    """Verifica a montagem dos metadados a partir do resultado do motor."""

    def _resultado(self) -> ResultadoTranscricao:
        return ResultadoTranscricao(
            segmentos=[Segmento(0.0, 2.0, "fala")],
            idioma="pt",
            confianca_idioma=0.9,
            duracao_audio=12.0,
        )

    def test_duracao_da_midia_prevalece(self):
        metadados = construir_metadados(
            resultado=self._resultado(),
            duracao_midia=34.5,
            motor="faster-whisper",
            modelo="small",
            dispositivo="cuda",
            tarefa="transcrever",
        )
        self.assertEqual(metadados.duracao_midia, 34.5)
        self.assertEqual(metadados.idioma, "pt")

    def test_duracao_desconhecida_usa_a_do_audio(self):
        metadados = construir_metadados(
            resultado=self._resultado(),
            duracao_midia=None,
            motor="faster-whisper",
            modelo="small",
            dispositivo="cpu",
            tarefa="transcrever",
        )
        self.assertEqual(metadados.duracao_midia, 12.0)

    def test_sem_data_por_padrao(self):
        metadados = construir_metadados(
            resultado=self._resultado(),
            duracao_midia=None,
            motor="m",
            modelo="m",
            dispositivo="cpu",
            tarefa="transcrever",
        )
        self.assertIsNone(metadados.data_geracao)


if __name__ == "__main__":
    unittest.main()
