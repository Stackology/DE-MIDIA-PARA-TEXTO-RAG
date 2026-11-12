"""
Testes do catálogo de idiomas de destino da tradução na GUI (gui.idiomas).

Módulo puro (sem widgets): valida a lista de idiomas puros suportados
(com Português e Inglês no topo), a resolução do rótulo e o texto do
painel de tradução.
"""

import unittest

from media_para_texto.gui.idiomas import (
    OPCAO_IDIOMA_PADRAO,
    OPCOES_IDIOMA,
    OpcaoIdioma,
    opcao_por_rotulo,
    texto_painel_traducao,
)


class TestCatalogoDeIdiomas(unittest.TestCase):
    """Verifica o catálogo de opções do seletor de idioma de destino."""

    def test_primeiras_opcoes_sao_portugues_e_ingles(self):
        self.assertEqual(OPCOES_IDIOMA[0].rotulo, "Português")
        self.assertEqual(OPCOES_IDIOMA[0].codigo, "pt")
        self.assertEqual(OPCOES_IDIOMA[0].destino, "pt")
        self.assertEqual(OPCOES_IDIOMA[1].rotulo, "Inglês")
        self.assertEqual(OPCOES_IDIOMA[1].codigo, "en")
        self.assertEqual(OPCOES_IDIOMA[1].destino, "en")

    def test_padrao_e_portugues(self):
        self.assertIs(OPCAO_IDIOMA_PADRAO, OPCOES_IDIOMA[0])

    def test_apenas_linguas_puras_sem_pares_nem_deteccao(self):
        rotulos = [opcao.rotulo for opcao in OPCOES_IDIOMA]
        self.assertNotIn("Automático (detectar idioma)", rotulos)
        self.assertNotIn("Português → Inglês", rotulos)
        self.assertNotIn("Inglês → Português", rotulos)
        self.assertIn("Espanhol", rotulos)
        self.assertIn("Alemão", rotulos)
        self.assertIn("Francês", rotulos)
        self.assertIn("Japonês", rotulos)

    def test_opcao_define_o_destino_da_traducao(self):
        opcao = opcao_por_rotulo("Espanhol")
        self.assertEqual(opcao.codigo, "es")
        self.assertEqual(opcao.destino, "es")

    def test_rotulos_sao_unicos(self):
        rotulos = [opcao.rotulo for opcao in OPCOES_IDIOMA]
        self.assertEqual(len(rotulos), len(set(rotulos)))

    def test_rotulo_desconhecido_levanta_erro(self):
        with self.assertRaises(ValueError) as contexto:
            opcao_por_rotulo("Klingon")
        self.assertIn("desconhecido", str(contexto.exception))

    def test_painel_mostra_o_idioma_de_destino(self):
        texto = texto_painel_traducao(OpcaoIdioma("Espanhol", "es"))
        self.assertIn("Idioma de destino: Espanhol (es)", texto)
        self.assertIn("Aguardando execução", texto)
        self.assertIn("A tradução para Espanhol aparecerá aqui", texto)

    def test_nota_e_anexada_ao_painel(self):
        texto = texto_painel_traducao(
            OpcaoIdioma("Inglês", "en"),
            nota="Tradução indisponível: modelo ausente."
        )
        self.assertIn("Idioma de destino: Inglês (en)", texto)
        self.assertIn("Tradução indisponível: modelo ausente.", texto)


if __name__ == "__main__":
    unittest.main()
