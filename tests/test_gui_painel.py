"""
Testes do painel de configurações avançadas da GUI (gui.painel).

Exigem Tk, customtkinter e um servidor de exibição; sem qualquer um deles os
casos são pulados. O painel é exercitado com dublês: nenhum hardware é
detectado, nenhum motor é criado e nenhuma pasta é aberta de verdade.
"""

import time
import unittest
from pathlib import Path
from unittest import mock

try:
    import importlib.util
    import tkinter

    if importlib.util.find_spec("customtkinter") is None:
        raise ImportError("customtkinter não instalado")
    _raiz_de_sonda = tkinter.Tk()
    _raiz_de_sonda.destroy()
    del _raiz_de_sonda
    GUI_DISPONIVEL = True
except Exception:  # Tk ausente (ImportError) ou sem display (TclError).
    GUI_DISPONIVEL = False


@unittest.skipUnless(GUI_DISPONIVEL, "Tk/customtkinter ou display indisponíveis")
class TestPainelAvancado(unittest.TestCase):
    """Verifica as abas, os seletores e a publicação das escolhas."""

    def setUp(self):
        import customtkinter as ctk

        from media_para_texto.configuracao import ConfiguracaoAvancada
        from media_para_texto.gui.painel import PainelAvancado

        self.ctk = ctk
        self.raiz = ctk.CTk()
        self.mudancas: list[ConfiguracaoAvancada] = []
        self.pastas_abertas: list[Path] = []
        self.deteccoes: list[int] = []
        self.pastas = (
            ("Abrir Pasta de Transcrições", Path("transcricoes")),
            ("Abrir Pasta de Vídeos/Temporários", Path("temp_downloads")),
            ("Abrir Pasta de Traduções", Path("traducoes")),
        )
        self.painel = PainelAvancado(
            self.raiz,
            configuracao=ConfiguracaoAvancada(),
            ao_mudar=self.mudancas.append,
            ao_detectar=lambda: self.deteccoes.append(1),
            ao_abrir_pasta=self.pastas_abertas.append,
            pastas=self.pastas,
            versao="2.5.1",
        )
        self.raiz.update()

    def tearDown(self):
        self.raiz.destroy()

    def _bombear(self, repeticoes: int = 5) -> None:
        for _ in range(repeticoes):
            self.raiz.update()
            time.sleep(0.01)

    def _botoes(self, widget):
        for filho in widget.winfo_children():
            if isinstance(filho, self.ctk.CTkButton):
                yield filho
            yield from self._botoes(filho)

    def test_janela_tem_as_abas_esperadas(self):
        self.assertEqual(self.painel.janela.title(), "Configurações avançadas")
        self.assertTrue(self.painel.janela.winfo_exists())
        for aba in ("Ambiente", "Motor", "Pastas"):
            self.painel.selecionar_aba(aba)
            self._bombear()

    def test_seletores_mostram_a_configuracao_inicial(self):
        self.assertEqual(
            self.painel.seletor_motor.get(), "Automático (melhor instalado)"
        )
        self.assertEqual(
            self.painel.seletor_dispositivo.get(),
            "Automático (GPU quando disponível)",
        )
        self.assertEqual(
            self.painel.seletor_precisao.get(),
            "Automático (float16 na GPU, int8 na CPU)",
        )
        self.assertEqual(
            self.painel.seletor_modelo.get(), "Automático (conforme o hardware)"
        )

    def test_escolha_no_seletor_publica_a_configuracao(self):
        self.painel.seletor_dispositivo._selecionar("GPU (CUDA)")
        self._bombear()

        self.assertEqual(len(self.mudancas), 1)
        configuracao = self.mudancas[0]
        self.assertEqual(configuracao.dispositivo, "cuda")
        self.assertEqual(configuracao.motor, "auto")

    def test_rodape_mostra_o_comando_equivalente_da_cli(self):
        self.painel.seletor_dispositivo._selecionar("GPU (CUDA)")
        self._bombear()
        texto = self.painel.rotulo_comando.cget("text")
        self.assertIn("--dispositivo cuda", texto)
        self.assertIn("main.py", texto)

    def test_threads_invalido_mostra_erro_e_nao_publica(self):
        self.painel.entrada_threads.insert(0, "muitos")
        self.painel._ao_alterar()
        self._bombear()
        self.assertEqual(self.mudancas, [])
        self.assertIn("inválido", self.painel.rotulo_comando.cget("text"))

    def test_threads_valido_entra_na_configuracao(self):
        self.painel.entrada_threads.insert(0, "6")
        self.painel._ao_alterar()
        self._bombear()
        self.assertEqual(len(self.mudancas), 1)
        self.assertEqual(self.mudancas[0].threads, 6)

    def test_caixa_de_download_publica_a_autorizacao(self):
        self.painel.var_download_modelo.set(True)
        self.painel._ao_alterar()
        self._bombear()

        self.assertEqual(len(self.mudancas), 1)
        self.assertTrue(self.mudancas[0].permitir_download_modelo)
        self.assertIn("--baixar-modelo", self.painel.rotulo_comando.cget("text"))

    def test_atualizar_configuracao_reflete_a_autorizacao(self):
        self.painel.atualizar_configuracao(
            self.painel._configuracao.__class__(permitir_download_modelo=True)
        )
        self.assertTrue(self.painel.var_download_modelo.get())

    def test_restaurar_padroes_volta_tudo_para_automatico(self):
        self.painel.seletor_dispositivo._selecionar("GPU (CUDA)")
        self.painel.entrada_threads.insert(0, "6")
        self.painel._ao_alterar()
        self._bombear()
        self.assertTrue(self.mudancas)

        self.painel._restaurar_padroes()
        self._bombear()
        self.assertEqual(self.mudancas[-1].dispositivo, "auto")
        self.assertIsNone(self.mudancas[-1].threads)
        self.assertEqual(
            self.painel.seletor_dispositivo.get(),
            "Automático (GPU quando disponível)",
        )

    def test_atalhos_de_pasta_abrem_as_pastas(self):
        botoes = [
            botao
            for botao in self._botoes(self.painel.janela)
            if str(botao.cget("text")).startswith("Abrir Pasta")
        ]
        self.assertEqual(len(botoes), 3)
        for botao in botoes:
            botao.invoke()
        self.assertEqual(
            self.pastas_abertas,
            [pasta for _rotulo, pasta in self.pastas],
        )

    def test_botao_de_deteccao_avisa_a_janela(self):
        botoes = [
            botao
            for botao in self._botoes(self.painel.janela)
            if botao.cget("text") == "Atualizar detecção"
        ]
        self.assertEqual(len(botoes), 1)
        botoes[0].invoke()
        self.assertEqual(len(self.deteccoes), 1)

    def test_resumo_do_ambiente_e_publicado(self):
        self.painel.atualizar_ambiente("GPU: RTX 3060")
        self._bombear()
        self.assertEqual(self.painel.rotulo_ambiente.cget("text"), "GPU: RTX 3060")

    def test_atualizar_configuracao_reposiciona_os_controles(self):
        from media_para_texto.configuracao import ConfiguracaoAvancada

        self.painel.atualizar_configuracao(
            ConfiguracaoAvancada(
                motor="whisper.cpp",
                dispositivo="cpu",
                tipo_computacao="int8",
                modelo="small",
                threads=4,
            )
        )
        self._bombear()
        self.assertEqual(self.painel.seletor_motor.get(), "whisper.cpp")
        self.assertEqual(self.painel.seletor_dispositivo.get(), "CPU")
        self.assertEqual(self.painel.seletor_precisao.get(), "int8")
        self.assertEqual(self.painel.seletor_modelo.get(), "small")
        self.assertEqual(self.painel.entrada_threads.get(), "4")

    def test_destruir_encerra_a_janela(self):
        with mock.patch.object(self.painel.janela, "destroy") as destruir:
            self.painel.destruir()
        destruir.assert_called_once()


if __name__ == "__main__":
    unittest.main()
