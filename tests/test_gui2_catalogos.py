"""
Testes dos módulos puros migrados para a interface em Flet (gui2).

Validam os catálogos de formatos e idiomas, a regra de despacho e os pontos
básicos do trabalhador sem criar janela alguma.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from media_para_texto.configuracao import ConfiguracaoAvancada
from media_para_texto.gui2 import despacho
from media_para_texto.gui2.formatos import (
    FORMATO_PADRAO,
    FORMATOS,
    TIPO_AUDIO,
    TIPO_GIF,
    TIPO_VIDEO,
    FormatoMidia,
    formato_por_rotulo,
)
from media_para_texto.gui2.idiomas import (
    OPCAO_IDIOMA_PADRAO,
    OPCOES_IDIOMA,
    OpcaoIdioma,
    opcao_por_rotulo,
    texto_painel_traducao,
)
from media_para_texto.gui2.trabalhador import (
    PASTA_MIDIAS,
    PASTA_TRADUCOES,
    PASTA_TRANSCRICOES,
    ErroEntradaInvalida,
    ExecucaoPipeline,
    ResultadoExecucao,
    validar_idioma,
)


class TestFormatosGui2(unittest.TestCase):
    """Verifica o catálogo de formatos da nova interface."""

    def test_padrao_e_video_mp4(self):
        self.assertEqual(FORMATO_PADRAO.rotulo, "Vídeo Completo (MP4)")
        self.assertEqual(FORMATO_PADRAO.tipo, TIPO_VIDEO)
        self.assertEqual(FORMATO_PADRAO.extensao, "mp4")

    def test_catalogo_cobre_video_audio_e_gif(self):
        tipos = {formato.tipo for formato in FORMATOS}
        self.assertEqual(tipos, {TIPO_VIDEO, TIPO_AUDIO, TIPO_GIF})
        rotulos = [formato.rotulo for formato in FORMATOS]
        self.assertIn("GIF Animado (WhatsApp)", rotulos)
        self.assertIn("Apenas Áudio (WAV)", rotulos)

    def test_resolve_rotulo_para_formato(self):
        formato = formato_por_rotulo("Apenas Áudio (WAV)")
        self.assertIsInstance(formato, FormatoMidia)
        self.assertEqual((formato.tipo, formato.extensao), (TIPO_AUDIO, "wav"))

    def test_rotulo_desconhecido_levanta_erro(self):
        with self.assertRaises(ValueError) as contexto:
            formato_por_rotulo("Vídeo Completo (AVI)")
        self.assertIn("desconhecido", str(contexto.exception))


class TestIdiomasGui2(unittest.TestCase):
    """Verifica o catálogo de destinos de tradução da nova interface."""

    def test_primeiras_opcoes_e_padrao(self):
        self.assertEqual((OPCOES_IDIOMA[0].rotulo, OPCOES_IDIOMA[0].destino), ("Português", "pt"))
        self.assertEqual((OPCOES_IDIOMA[1].rotulo, OPCOES_IDIOMA[1].destino), ("Inglês", "en"))
        self.assertIs(OPCAO_IDIOMA_PADRAO, OPCOES_IDIOMA[0])

    def test_apenas_linguas_puras(self):
        rotulos = [opcao.rotulo for opcao in OPCOES_IDIOMA]
        self.assertNotIn("Automático (detectar idioma)", rotulos)
        self.assertIn("Espanhol", rotulos)
        self.assertIn("Japonês", rotulos)

    def test_resolve_destino_e_monta_painel(self):
        opcao = opcao_por_rotulo("Espanhol")
        self.assertEqual(opcao.destino, "es")
        texto = texto_painel_traducao(
            opcao, nota="Tradução indisponível.", aguardando=False
        )
        self.assertIn("Idioma de destino: Espanhol (es)", texto)
        self.assertIn("Tradução indisponível.", texto)
        self.assertNotIn("Aguardando execução", texto)

    def test_rotulo_desconhecido_levanta_erro(self):
        with self.assertRaises(ValueError):
            opcao_por_rotulo("Klingon")

    def test_texto_padrao_de_espera(self):
        texto = texto_painel_traducao(OpcaoIdioma("Inglês", "en"))
        self.assertIn("Aguardando execução", texto)
        self.assertIn("A tradução para Inglês aparecerá aqui", texto)


class TestDespachoGui2(unittest.TestCase):
    """A regra de despacho migrada deve ser idêntica à da GUI anterior."""

    def test_sem_argumentos_e_flag_gui_abrem_a_interface(self):
        self.assertTrue(despacho.deve_abrir_interface_grafica([]))
        self.assertTrue(despacho.deve_abrir_interface_grafica(["--gui"]))
        self.assertTrue(
            despacho.deve_abrir_interface_grafica(["--gui", "--url", "https://x"])
        )

    def test_argumentos_de_cli_seguem_para_a_cli(self):
        for argumentos in (
            ["--url", "https://youtu.be/x"],
            ["entrada/"],
            ["--versao"],
            ["--diagnostico"],
            ["--help"],
        ):
            with self.subTest(argumentos=argumentos):
                self.assertFalse(despacho.deve_abrir_interface_grafica(argumentos))


class TestTrabalhadorGui2(unittest.TestCase):
    """Confere que a ponte migrada preserva o contrato do backend."""

    def test_pastas_de_saida_sao_as_mesmas_da_gui_anterior(self):
        self.assertEqual(PASTA_TRANSCRICOES, Path("transcricoes"))
        self.assertEqual(PASTA_TRADUCOES, Path("traducoes"))
        self.assertEqual(PASTA_MIDIAS, Path("midias"))

    def test_validar_idioma_reusa_a_regra_da_cli(self):
        self.assertEqual(validar_idioma("PT"), "pt")
        self.assertIsNone(validar_idioma("auto"))
        with self.assertRaises(ErroEntradaInvalida):
            validar_idioma("portugues")

    def test_resultado_execucao_tem_listas_independentes(self):
        primeiro = ResultadoExecucao(texto_original="a", texto_traducao=None)
        segundo = ResultadoExecucao(texto_original="b", texto_traducao=None)
        self.assertEqual(primeiro.caminhos_originais, [])
        self.assertIsNot(primeiro.caminhos_originais, segundo.caminhos_originais)

    def test_pipeline_nao_esta_em_execucao_antes_de_iniciar(self):
        execucao = ExecucaoPipeline(
            url="https://exemplo.com/video",
            idioma=None,
            formato=FORMATO_PADRAO,
            configuracao=ConfiguracaoAvancada(),
            ao_progresso=lambda _mensagem: None,
            ao_concluir=lambda _resultado: None,
            ao_falhar=lambda _mensagem: None,
        )
        self.assertFalse(execucao.em_execucao)


if __name__ == "__main__":
    unittest.main()
