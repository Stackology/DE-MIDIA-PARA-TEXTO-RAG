"""
Testes da persistência das preferências (media_para_texto.preferencias).

Os casos usam uma pasta temporária: nenhum arquivo é escrito no diretório de
configuração real do usuário durante a suíte.
"""

import json
import tempfile
import unittest
from pathlib import Path

from media_para_texto.configuracao import ConfiguracaoAvancada
from media_para_texto.preferencias import (
    NOME_ARQUIVO,
    carregar_preferencias,
    caminho_preferencias,
    salvar_preferencias,
)


class TestPreferencias(unittest.TestCase):
    """Verifica a gravação e a leitura das preferências da interface."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)
        self.arquivo = self.raiz / "media-para-texto" / NOME_ARQUIVO

    def test_caminho_padrao_e_absoluto(self):
        caminho = caminho_preferencias()
        self.assertTrue(caminho.is_absolute())
        self.assertEqual(caminho.name, NOME_ARQUIVO)
        self.assertEqual(caminho.parent.name, "media-para-texto")

    def test_grava_e_relê_as_preferencias(self):
        configuracao = ConfiguracaoAvancada(
            motor="faster-whisper",
            dispositivo="cuda",
            tipo_computacao="float16",
            modelo="medium",
            threads=6,
            permitir_download_modelo=True,
        )
        gravado = salvar_preferencias(configuracao, self.arquivo)
        self.assertEqual(gravado, self.arquivo)
        self.assertEqual(carregar_preferencias(self.arquivo), configuracao)

    def test_download_de_modelo_invalido_e_ignorado(self):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.arquivo.write_text(
            json.dumps({"permitir_download_modelo": "sim"}),
            encoding="utf-8",
        )
        configuracao = carregar_preferencias(self.arquivo)
        self.assertFalse(configuracao.permitir_download_modelo)

    def test_arquivo_ausente_devolve_padrao(self):
        self.assertEqual(
            carregar_preferencias(self.raiz / "nao-existe.json"),
            ConfiguracaoAvancada(),
        )

    def test_arquivo_corrompido_devolve_padrao(self):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.arquivo.write_text("{isto nao e json", encoding="utf-8")
        self.assertEqual(
            carregar_preferencias(self.arquivo), ConfiguracaoAvancada()
        )

    def test_arquivo_com_valores_invalidos_devolve_padrao(self):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.arquivo.write_text(
            json.dumps({"motor": "deepseek", "dispositivo": "tpu"}),
            encoding="utf-8",
        )
        self.assertEqual(
            carregar_preferencias(self.arquivo), ConfiguracaoAvancada()
        )

    def test_arquivo_com_lista_devolve_padrao(self):
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        self.arquivo.write_text("[1, 2, 3]", encoding="utf-8")
        self.assertEqual(
            carregar_preferencias(self.arquivo), ConfiguracaoAvancada()
        )

    def test_gravacao_em_pasta_inacessivel_devolve_none(self):
        bloqueio = self.raiz / "arquivo.txt"
        bloqueio.write_text("sou um arquivo, nao uma pasta", encoding="utf-8")
        caminho = bloqueio / "preferencias.json"
        resultado = salvar_preferencias(ConfiguracaoAvancada(), caminho)
        self.assertIsNone(resultado)

    def test_arquivo_json_e_humano(self):
        salvar_preferencias(
            ConfiguracaoAvancada(dispositivo="cuda"), self.arquivo
        )
        dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        self.assertEqual(dados["dispositivo"], "cuda")
        self.assertEqual(dados["motor"], "auto")


if __name__ == "__main__":
    unittest.main()
