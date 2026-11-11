"""
Testes do módulo media_para_texto.utils (idiomas e auxiliares de texto).
"""

import unittest

from media_para_texto.utils import nome_idioma, truncar_texto


class TestNomeIdioma(unittest.TestCase):
    """Verifica a conversão de códigos ISO para nomes em português."""

    def test_codigo_conhecido(self):
        self.assertEqual(nome_idioma("pt"), "Português")
        self.assertEqual(nome_idioma("en"), "Inglês")
        self.assertEqual(nome_idioma("es"), "Espanhol")

    def test_normaliza_maiusculas_e_espacos(self):
        self.assertEqual(nome_idioma(" PT "), "Português")

    def test_codigo_desconhecido_mostra_codigo(self):
        self.assertEqual(nome_idioma("xx"), "XX")

    def test_none_ou_vazio(self):
        self.assertEqual(nome_idioma(None), "Desconhecido")
        self.assertEqual(nome_idioma(""), "Desconhecido")


class TestTruncarTexto(unittest.TestCase):
    """Verifica o truncamento de mensagens de erro."""

    def test_texto_curto_intacto(self):
        self.assertEqual(truncar_texto("erro curto"), "erro curto")

    def test_texto_longo_preserva_final(self):
        longo = "x" * 600
        resultado = truncar_texto(longo, limite=100)
        self.assertTrue(resultado.startswith("..."))
        self.assertEqual(len(resultado), 103)
        # O final do texto (onde erros úteis costumam estar) é preservado.
        self.assertTrue(resultado.endswith("x" * 100))


if __name__ == "__main__":
    unittest.main()
