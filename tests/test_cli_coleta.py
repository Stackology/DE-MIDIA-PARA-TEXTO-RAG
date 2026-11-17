"""
Testes de media_para_texto.cli.coleta (resolução das origens de mídia).

Cobrem a normalização do idioma e as validações de entrada da CLI:
exclusão mútua (--url/--arquivo/posicional), existência da origem e
tipos suportados. O caminho de download é testado com yt-dlp simulado.
"""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from media_para_texto.cli.argumentos import montar_parser
from media_para_texto.cli.coleta import (
    PASTA_DOWNLOADS,
    VARIAVEL_PASTA_DOWNLOADS,
    coletar_midias,
    normalizar_idioma,
    resolver_pasta_downloads,
)


class TestNormalizarIdioma(unittest.TestCase):
    """Verifica a conversão do idioma para o formato interno do motor."""

    def setUp(self):
        self.parser = montar_parser()

    def test_auto_vira_none(self):
        self.assertIsNone(normalizar_idioma("auto", self.parser))

    def test_maiusculas_normalizadas(self):
        self.assertEqual(normalizar_idioma("PT", self.parser), "pt")

    def test_invalido_gera_erro_de_uso(self):
        with self.assertRaises(SystemExit) as contexto:
            normalizar_idioma("portugues", self.parser)
        self.assertEqual(contexto.exception.code, 2)


class TestColetarMidias(unittest.TestCase):
    """Verifica a resolução e validação das origens (sem rede)."""

    def setUp(self):
        self.parser = montar_parser()
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)

    def tearDown(self):
        self._pasta.cleanup()

    def _argumentos(self, *flags: str):
        return self.parser.parse_args(list(flags))

    def test_entrada_unica_obrigatoria(self):
        with self.assertRaises(SystemExit) as contexto:
            coletar_midias(self._argumentos(), self.parser)
        self.assertEqual(contexto.exception.code, 2)

    def test_entradas_multiplas_rejeitadas(self):
        argumentos = self._argumentos(
            "--url", "https://exemplo.com/v", "--arquivo", "x.mp4"
        )
        with self.assertRaises(SystemExit) as contexto:
            coletar_midias(argumentos, self.parser)
        self.assertEqual(contexto.exception.code, 2)

    def test_arquivo_inexistente_e_erro_de_uso(self):
        argumentos = self._argumentos("--arquivo", "/caminho/que/nao/existe.mp4")
        with self.assertRaises(SystemExit) as contexto:
            coletar_midias(argumentos, self.parser)
        self.assertEqual(contexto.exception.code, 2)

    def test_extensao_nao_suportada_e_erro_de_uso(self):
        falso = self.raiz / "imagem.png"
        falso.write_bytes(b"\x89PNG")
        argumentos = self._argumentos("--arquivo", str(falso))
        with self.assertRaises(SystemExit) as contexto:
            coletar_midias(argumentos, self.parser)
        self.assertEqual(contexto.exception.code, 2)

    def test_pasta_vazia_e_falha(self):
        vazia = self.raiz / "vazia"
        vazia.mkdir()
        argumentos = self._argumentos("--arquivo", str(vazia))
        with self.assertRaises(SystemExit) as contexto:
            coletar_midias(argumentos, self.parser)
        self.assertEqual(contexto.exception.code, 1)

    def test_arquivo_local_valido(self):
        wav = self.raiz / "aula.wav"
        wav.write_bytes(b"RIFF")
        midias, vieram_de_download = coletar_midias(
            self._argumentos("--arquivo", str(wav)), self.parser
        )
        self.assertEqual(midias, [wav])
        self.assertFalse(vieram_de_download)

    def test_posicional_equivalente_ao_arquivo(self):
        wav = self.raiz / "aula.wav"
        wav.write_bytes(b"RIFF")
        midias, _ = coletar_midias(self._argumentos(str(wav)), self.parser)
        self.assertEqual(midias, [wav])

    def test_url_baixa_e_marca_origem(self):
        baixado = self.raiz / "video.mp4"
        with patch(
            "media_para_texto.cli.coleta.baixar_midia", return_value=[baixado]
        ) as simulado:
            midias, vieram_de_download = coletar_midias(
                self._argumentos("--url", "https://exemplo.com/v"), self.parser
            )
        simulado.assert_called_once_with("https://exemplo.com/v", PASTA_DOWNLOADS)
        self.assertEqual(midias, [baixado])
        self.assertTrue(vieram_de_download)

    def test_pasta_de_downloads_configuravel_por_ambiente(self):
        destino = self.raiz / "downloads"
        with patch.dict(
            os.environ, {VARIAVEL_PASTA_DOWNLOADS: str(destino)}
        ):
            self.assertEqual(resolver_pasta_downloads(), destino)

    def test_url_usa_pasta_de_downloads_configurada(self):
        destino = self.raiz / "downloads"
        with patch.dict(
            os.environ, {VARIAVEL_PASTA_DOWNLOADS: str(destino)}
        ), patch(
            "media_para_texto.cli.coleta.baixar_midia", return_value=[]
        ) as simulado, contextlib.redirect_stdout(io.StringIO()):
            coletar_midias(
                self._argumentos("--url", "https://exemplo.com/v"), self.parser
            )
        simulado.assert_called_once_with("https://exemplo.com/v", destino)


if __name__ == "__main__":
    unittest.main()
