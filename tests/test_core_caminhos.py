"""
Testes dos utilitários de caminhos multiplataforma (media_para_texto.core).
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from media_para_texto.core import (
    ErroCaminho,
    caminho_para_argumento,
    localizar_executavel,
    preparar_diretorio,
    resolver_caminho,
)


class TestResolverCaminho(unittest.TestCase):
    """Verifica normalização de caminhos relativos, absolutos e com ~."""

    def test_caminho_relativo_usa_base(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            base = Path(pasta_str)
            resolvido = resolver_caminho("sub/arquivo.txt", base=base)
            self.assertEqual(resolvido, (base / "sub" / "arquivo.txt").resolve())
            self.assertTrue(resolvido.is_absolute())

    def test_caminho_absoluto_ignora_base(self):
        with (
            tempfile.TemporaryDirectory() as pasta_str,
            tempfile.TemporaryDirectory() as outra_str,
        ):
            base = Path(outra_str)
            alvo = Path(pasta_str) / "fora.txt"
            self.assertEqual(resolver_caminho(alvo, base=base), alvo.resolve())

    def test_expande_til(self):
        resolvido = resolver_caminho("~")
        self.assertEqual(resolvido, Path.home().resolve())

    def test_caminho_invalido_gera_erro(self):
        with self.assertRaises(ErroCaminho):
            resolver_caminho(None)  # type: ignore[arg-type]


class TestPrepararDiretorio(unittest.TestCase):
    """Verifica criação segura de diretórios de saída."""

    def test_cria_pastas_aninhadas_com_espacos_e_acentos(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            base = Path(pasta_str)
            alvo = preparar_diretorio(base / "Área de trabalho" / "saída")
            self.assertTrue(alvo.is_dir())
            self.assertEqual(alvo, (base / "Área de trabalho" / "saída").resolve())

    def test_arquivo_no_lugar_do_diretorio_gera_erro(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            arquivo = Path(pasta_str) / "sou_arquivo"
            arquivo.write_text("x", encoding="utf-8")
            with self.assertRaises(ErroCaminho) as contexto:
                preparar_diretorio(arquivo)
            self.assertIn("não é um diretório", str(contexto.exception))


class TestCaminhoParaArgumento(unittest.TestCase):
    """Verifica a conversão para o formato nativo aceito por subprocess."""

    def test_converte_path_para_string_nativa(self):
        caminho = Path(tempfile.gettempdir()) / "pasta com espaço" / "áudio.wav"
        argumento = caminho_para_argumento(caminho)
        self.assertIsInstance(argumento, str)
        self.assertEqual(Path(argumento), caminho)

    def test_converte_pathlike(self):
        class CaminhoFalso:
            def __fspath__(self) -> str:
                return "arquivo.txt"

        self.assertEqual(caminho_para_argumento(CaminhoFalso()), "arquivo.txt")


class TestLocalizarExecutavel(unittest.TestCase):
    """Verifica a busca de executáveis no PATH."""

    def test_inexistente_retorna_none(self):
        self.assertIsNone(localizar_executavel("executavel-inexistente-core"))

    def test_interpretador_atual_e_localizado(self):
        nome = Path(sys.executable).name
        encontrado = localizar_executavel(nome)
        self.assertIsNotNone(encontrado)
        self.assertEqual(Path(encontrado).name, nome)


if __name__ == "__main__":
    unittest.main()
