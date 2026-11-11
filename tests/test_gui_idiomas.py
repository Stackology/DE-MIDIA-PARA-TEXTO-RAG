"""
Testes do catálogo de idiomas/direções da GUI (gui.idiomas).

Módulo puro (sem widgets): valida a ordem exigida (pares PT<->EN primeiro,
demais línguas abaixo), a resolução do rótulo e o texto do painel de tradução.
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
    """Verifica o catálogo de opções do seletor de idioma/direção."""

    def test_primeiras_opcoes_sao_os_pares_portugues_ingles(self):
        self.assertEqual(OPCOES_IDIOMA[0].rotulo, "Português → Inglês")
        self.assertEqual(OPCOES_IDIOMA[1].rotulo, "Inglês → Português")

    def test_pares_definem_origem_e_destino(self):
        self.assertEqual(OPCOES_IDIOMA[0].direcao, ("pt", "en"))
        self.assertEqual(OPCOES_IDIOMA[0].codigo, "pt")
        self.assertEqual(OPCOES_IDIOMA[1].direcao, ("en", "pt"))
        self.assertEqual(OPCOES_IDIOMA[1].codigo, "en")

    def test_padrao_e_portugues_para_ingles(self):
        self.assertIs(OPCAO_IDIOMA_PADRAO, OPCOES_IDIOMA[0])

    def test_auto_detecta_sem_forcar_idioma(self):
        opcao = opcao_por_rotulo("Automático (detectar idioma)")
        self.assertIsNone(opcao.codigo)
        self.assertIsNone(opcao.direcao)

    def test_demais_linguas_vem_depois_dos_pares(self):
        rotulos = [opcao.rotulo for opcao in OPCOES_IDIOMA]
        indice_espanhol = rotulos.index("Espanhol")
        self.assertGreater(indice_espanhol, 1)
        self.assertIn("Inglês", rotulos)
        self.assertIn("Japonês", rotulos)
        self.assertIn("Português", rotulos)

    def test_linguas_unicas_forcam_o_idioma_da_transcricao(self):
        opcao = opcao_por_rotulo("Espanhol")
        self.assertEqual(opcao.codigo, "es")
        self.assertIsNone(opcao.direcao)

    def test_rotulos_sao_unicos(self):
        rotulos = [opcao.rotulo for opcao in OPCOES_IDIOMA]
        self.assertEqual(len(rotulos), len(set(rotulos)))

    def test_rotulo_desconhecido_levanta_erro(self):
        with self.assertRaises(ValueError) as contexto:
            opcao_por_rotulo("Klingon")
        self.assertIn("desconhecido", str(contexto.exception))

    def test_painel_mostra_a_direcao_selecionada(self):
        texto = texto_painel_traducao(OpcaoIdioma("Inglês → Português", "en", ("en", "pt")))
        self.assertIn("Direção selecionada: Inglês → Português", texto)
        self.assertIn("Aguardando execução", texto)

    def test_painel_sem_direcao_para_idioma_unico(self):
        texto = texto_painel_traducao(OpcaoIdioma("Espanhol", "es"))
        self.assertNotIn("Direção selecionada", texto)
        self.assertIn("Aguardando execução", texto)


if __name__ == "__main__":
    unittest.main()
