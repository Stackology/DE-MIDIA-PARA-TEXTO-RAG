"""
Testes da barreira Zero Trust de ingestão (core.ingestao).

Cobrem assinatura binária, teto de tamanho, contenção de caminho, bloqueio de
links simbólicos externos e os limites configuráveis por ambiente. Os arquivos
são criados nos próprios testes (sem mídia real), exceto o caso de memória, que
usa um WAV sintético grande para provar que a validação lê só o cabeçalho.
"""

from __future__ import annotations

import os
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.core.ingestao import (
    ErroIngestao,
    limite_midia_bytes,
    limite_pdf_bytes,
    validar_arquivo,
    validar_assinatura,
)

#: Cabeçalho MP4 mínimo: tamanho (4 bytes) + "ftyp" + marca.
CABECALHO_MP4 = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8
#: Cabeçalho WAV mínimo: RIFF + tamanho + WAVE.
CABECALHO_WAV = b"RIFF" + (1024).to_bytes(4, "little") + b"WAVE" + b"\x00" * 8
#: Cabeçalho PDF mínimo aceito pela assinatura.
CABECALHO_PDF = b"%PDF-1.7\n" + b"%" * 16


class TestAssinatura(unittest.TestCase):
    """Verifica a conferência de magic bytes por extensão."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)

    def _criar(self, nome: str, conteudo: bytes) -> Path:
        """Cria um arquivo de teste e devolve o caminho."""
        caminho = self.raiz / nome
        caminho.write_bytes(conteudo)
        return caminho

    def test_mp4_wav_e_pdf_validos_passam(self):
        for nome, conteudo in (
            ("video.mp4", CABECALHO_MP4),
            ("audio.wav", CABECALHO_WAV),
            ("documento.pdf", CABECALHO_PDF),
        ):
            with self.subTest(nome=nome):
                validar_assinatura(self._criar(nome, conteudo))

    def test_conteudo_incompativel_com_a_extensao_e_rejeitado(self):
        caminho = self._criar("falso.mp4", b"isto nao e um video")
        with self.assertRaises(ErroIngestao) as contexto:
            validar_assinatura(caminho)
        self.assertIn("Assinatura inválida", str(contexto.exception))

    def test_mp3_com_id3_ou_sincronia_de_quadro(self):
        validar_assinatura(self._criar("com_id3.mp3", b"ID3" + b"\x00" * 16))
        validar_assinatura(self._criar("sem_id3.mp3", b"\xff\xfb\x90\x00" + b"\x00" * 8))

    def test_extensao_sem_assinatura_conhecida_e_aceita(self):
        # .ts é um contêiner de transporte sem magic bytes estáveis.
        validar_assinatura(self._criar("fluxo.ts", b"\x47" + b"\x00" * 16))


class TestValidarArquivo(unittest.TestCase):
    """Verifica a barreira completa (tamanho, extensão, caminho e assinatura)."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)

    def _criar(self, nome: str, conteudo: bytes = CABECALHO_MP4) -> Path:
        """Cria um arquivo de teste e devolve o caminho."""
        caminho = self.raiz / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(conteudo)
        return caminho

    def test_arquivo_valido_retorna_caminho_resolvido(self):
        caminho = self._criar("video.mp4")
        self.assertEqual(validar_arquivo(caminho), caminho.resolve())

    def test_arquivo_inexistente_e_rejeitado(self):
        with self.assertRaises(ErroIngestao) as contexto:
            validar_arquivo(self.raiz / "ausente.mp4")
        self.assertIn("não encontrado", str(contexto.exception))

    def test_arquivo_vazio_e_rejeitado(self):
        caminho = self._criar("vazio.mp4", b"")
        with self.assertRaises(ErroIngestao) as contexto:
            validar_arquivo(caminho)
        self.assertIn("vazio", str(contexto.exception))

    def test_extensao_fora_da_familia_e_rejeitada(self):
        caminho = self._criar("video.mp4")
        with self.assertRaises(ErroIngestao) as contexto:
            validar_arquivo(caminho, extensoes={".wav"})
        self.assertIn("Extensão não suportada", str(contexto.exception))

    def test_extensao_aceita_com_ou_sem_ponto(self):
        caminho = self._criar("video.mp4")
        validar_arquivo(caminho, extensoes={"mp4"})

    def test_acima_do_limite_e_rejeitado(self):
        caminho = self._criar("grande.mp4", CABECALHO_MP4)
        with self.assertRaises(ErroIngestao) as contexto:
            validar_arquivo(caminho, limite_bytes=8)
        self.assertIn("acima do limite", str(contexto.exception))

    def test_arquivo_fora_da_raiz_e_rejeitado(self):
        fora = self._criar("fora/video.mp4")
        permitida = self.raiz / "permitida"
        permitida.mkdir()
        with self.assertRaises(ErroIngestao) as contexto:
            validar_arquivo(fora, raiz=permitida)
        self.assertIn("Caminho bloqueado", str(contexto.exception))

    def test_symlink_externo_e_bloqueado(self):
        alvo = self._criar("externo/video.mp4")
        permitida = self.raiz / "permitida"
        permitida.mkdir()
        link = permitida / "link.mp4"
        link.symlink_to(alvo)
        with self.assertRaises(ErroIngestao) as contexto:
            validar_arquivo(link, raiz=permitida)
        self.assertIn("Caminho bloqueado", str(contexto.exception))

    def test_symlink_interno_e_aceito(self):
        real = self._criar("permitida/real.mp4")
        link = real.parent / "link.mp4"
        link.symlink_to(real)
        validar_arquivo(link, raiz=real.parent)

    def test_exigir_assinatura_desligado_aceita_texto(self):
        caminho = self._criar("legendas.srt", b"1\n00:00:00,000 --> 00:00:01,000\nOi\n")
        validar_arquivo(
            caminho,
            extensoes={".srt"},
            exigir_assinatura=False,
        )


class TestLimitesConfiguraveis(unittest.TestCase):
    """Verifica os tetos lidos do ambiente a cada chamada."""

    def test_limite_padrao_de_midia(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MEDIA_PARA_TEXTO_LIMITE_MIDIA_MB", None)
            self.assertEqual(limite_midia_bytes(), 8 * 1024 * 1024 * 1024)

    def test_limite_padrao_de_pdf(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MEDIA_PARA_TEXTO_LIMITE_PDF_MB", None)
            self.assertEqual(limite_pdf_bytes(), 512 * 1024 * 1024)

    def test_limite_configurado_por_ambiente(self):
        with mock.patch.dict(
            os.environ,
            {"MEDIA_PARA_TEXTO_LIMITE_MIDIA_MB": "10"},
        ):
            self.assertEqual(limite_midia_bytes(), 10 * 1024 * 1024)

    def test_limite_invalido_gera_erro_claro(self):
        with mock.patch.dict(
            os.environ,
            {"MEDIA_PARA_TEXTO_LIMITE_PDF_MB": "muito"},
        ):
            with self.assertRaises(ErroIngestao) as contexto:
                limite_pdf_bytes()
        self.assertIn("MEDIA_PARA_TEXTO_LIMITE_PDF_MB", str(contexto.exception))


class TestMemoriaDaValidacao(unittest.TestCase):
    """Micro-teste de memória: a validação não carrega o arquivo inteiro."""

    def test_validacao_de_arquivo_grande_usa_apenas_o_cabecalho(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            caminho = Path(pasta_str) / "grande.wav"
            with open(caminho, "wb") as arquivo:
                arquivo.write(CABECALHO_WAV)
                arquivo.write(b"\x00" * (2 * 1024 * 1024))

            ja_rastreando = tracemalloc.is_tracing()
            if not ja_rastreando:
                tracemalloc.start()
            tracemalloc.reset_peak()
            antes = tracemalloc.get_traced_memory()[0]
            try:
                validar_arquivo(caminho)
                _, pico = tracemalloc.get_traced_memory()
            finally:
                if not ja_rastreando:
                    tracemalloc.stop()

            # 2 MiB no disco; o pico de alocação Python deve ficar abaixo de
            # 512 KiB (só o cabeçalho e estruturas de caminho).
            self.assertLess(pico - antes, 512 * 1024)


if __name__ == "__main__":
    unittest.main()
