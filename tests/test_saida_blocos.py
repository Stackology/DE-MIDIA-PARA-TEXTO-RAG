"""
Testes de media_para_texto.saida.blocos (agrupamento para RAG).
"""

import unittest

from media_para_texto.saida.blocos import Bloco, agrupar_segmentos
from media_para_texto.transcricao.base import Segmento


class TestAgruparSegmentos(unittest.TestCase):
    """Verifica o agrupamento de segmentos em blocos para RAG."""

    def _segmentos_simples(self) -> list[Segmento]:
        return [
            Segmento(0.0, 10.0, "primeiro"),
            Segmento(10.0, 20.0, "segundo"),
            Segmento(20.0, 30.0, "terceiro"),
            Segmento(30.0, 40.0, "quarto"),
        ]

    def test_agrupa_por_duracao(self):
        blocos = agrupar_segmentos(self._segmentos_simples(), segundos_bloco=25)
        # a+b+c fecham o primeiro bloco ao cruzar 25s; d fica no segundo.
        self.assertEqual(len(blocos), 2)
        self.assertEqual(blocos[0].texto, "primeiro segundo terceiro")
        self.assertEqual(blocos[0].inicio, 0.0)
        self.assertEqual(blocos[1].texto, "quarto")
        self.assertEqual(blocos[1].inicio, 30.0)

    def test_agrupa_por_caracteres(self):
        texto_longo = "a" * 100
        segmentos = [
            Segmento(i * 5, i * 5 + 5, texto_longo) for i in range(4)
        ]
        blocos = agrupar_segmentos(segmentos, segundos_bloco=999, caracteres_bloco=250)
        # 3 segmentos (300 chars) fecham o bloco 1; o 4º abre o bloco 2.
        self.assertEqual(len(blocos), 2)
        # 3 segmentos de 100 chars unidos por 2 espaços = 302 caracteres.
        self.assertEqual(len(blocos[0].texto), 302)
        self.assertEqual(len(blocos[1].texto), 100)

    def test_segmento_unico(self):
        blocos = agrupar_segmentos([Segmento(1.0, 2.0, "so")])
        self.assertEqual(len(blocos), 1)
        self.assertEqual(blocos[0].texto, "so")

    def test_lista_vazia(self):
        self.assertEqual(agrupar_segmentos([]), [])

    def test_segmentos_vazios_nao_geram_bloco(self):
        blocos = agrupar_segmentos([Segmento(1.0, 2.0, "   ")])
        self.assertEqual(blocos, [])

    def test_bloco_e_imutavel(self):
        # Blocos são congelados: podem ser usados com segurança em sets/dicts.
        with self.assertRaises(Exception):
            Bloco(0.0, 1.0, "x").texto = "y"


if __name__ == "__main__":
    unittest.main()
