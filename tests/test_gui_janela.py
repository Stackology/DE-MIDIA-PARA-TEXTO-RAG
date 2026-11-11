"""
Testes da janela principal da GUI (gui.janela).

Requerem a biblioteca Tk do sistema, o customtkinter e um servidor de
exibição; sem qualquer um deles (CI sem X11, Tk não instalado), os casos são
pulados — o restante da suíte não depende deles. As janelas são criadas e
destruídas sem entrar no mainloop; os diálogos (messagebox) são dublados.
"""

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
class TestJanelaPrincipal(unittest.TestCase):
    """Verifica construção do layout e o disparo do pipeline em segundo plano."""

    def setUp(self):
        from media_para_texto.gui.janela import AppConversorMidia

        self.app = AppConversorMidia()
        self.app.update()  # Processa eventos pendentes sem entrar no mainloop.

    def tearDown(self):
        self.app.destroy()

    def test_layout_do_rascunho(self):
        # Seletor de mídia com as duas opções do rascunho, idioma padrão "pt"
        # e textos de espera nas caixas do corpo.
        self.assertEqual(self.app.tipo_midia_var.get(), "Vídeo Completo (MP4)")
        valores = self.app.dropdown_midia.cget("values")
        self.assertIn("Vídeo Completo (MP4)", valores)
        self.assertIn("Apenas Áudio (MP3)", valores)
        self.assertEqual(self.app.entry_idioma.get(), "pt")
        self.assertIn("Aguardando execução", self.app.txt_transcricao.get("0.0", "end"))
        self.assertIn("Aguardando execução", self.app.txt_traducao.get("0.0", "end"))
        self.assertEqual(self.app.lbl_status.cget("text"), "Pronto.")

    def test_url_vazia_alerta_e_nao_inicia_execucao(self):
        with mock.patch(
            "media_para_texto.gui.janela.messagebox.showwarning"
        ) as alerta:
            self.app.executar_pipeline()
        alerta.assert_called_once()
        self.assertIsNone(self.app._execucao)

    def test_idioma_invalido_alerta_e_nao_inicia_execucao(self):
        self.app.entry_url.insert(0, "https://youtu.be/x")
        self.app.entry_idioma.delete("0", "end")
        self.app.entry_idioma.insert(0, "portugues")
        with mock.patch(
            "media_para_texto.gui.janela.messagebox.showwarning"
        ) as alerta:
            self.app.executar_pipeline()
        alerta.assert_called_once()
        self.assertIsNone(self.app._execucao)

    def test_processar_dispara_execucao_em_segundo_plano(self):
        self.app.entry_url.insert(0, "https://youtu.be/x")
        execucao_falsa = mock.MagicMock()
        with mock.patch(
            "media_para_texto.gui.janela.ExecucaoPipeline",
            return_value=execucao_falsa,
        ) as fabrica:
            self.app.executar_pipeline()

        fabrica.assert_called_once()
        nomeados = fabrica.call_args.kwargs
        self.assertEqual(nomeados["url"], "https://youtu.be/x")
        self.assertEqual(nomeados["idioma"], "pt")
        self.assertFalse(nomeados["so_audio"])
        execucao_falsa.iniciar.assert_called_once()
        # Botão desabilitado enquanto o pipeline roda.
        self.assertEqual(self.app.btn_processar.cget("state"), "disabled")

    def test_seletor_apenas_audio_marca_so_audio(self):
        self.app.entry_url.insert(0, "https://youtu.be/x")
        self.app.tipo_midia_var.set("Apenas Áudio (MP3)")
        with mock.patch(
            "media_para_texto.gui.janela.ExecucaoPipeline",
            return_value=mock.MagicMock(),
        ) as fabrica:
            self.app.executar_pipeline()
        self.assertTrue(fabrica.call_args.kwargs["so_audio"])

    def test_conclusao_preenche_a_transcricao(self):
        self.app._ao_concluir("[00:00] Olá.", [Path("x.md")])
        conteudo = self.app.txt_transcricao.get("0.0", "end")
        self.assertIn("[00:00] Olá.", conteudo)
        self.assertNotIn("Aguardando execução", conteudo)
        self.assertEqual(self.app.btn_processar.cget("state"), "normal")
        self.assertIn("Concluído", self.app.lbl_status.cget("text"))


@unittest.skipUnless(GUI_DISPONIVEL, "Tk/customtkinter ou display indisponíveis")
class TestDescreverAmbiente(unittest.TestCase):
    """Verifica o resumo do ambiente exibido no menu avançado."""

    def test_ambiente_gpu(self):
        from media_para_texto.gui.janela import _descrever_ambiente
        from media_para_texto.hardware import AmbienteHardware

        ambiente = AmbienteHardware(
            dispositivo="cuda",
            motor="faster-whisper",
            modelo_recomendado="medium",
            tipo_computacao="float16",
            nucleos_cpu=16,
            gpus=(("NVIDIA GeForce RTX 3060", 12288),),
            nome_gpu="NVIDIA GeForce RTX 3060",
            vram_total_mb=12288,
            cuda_utilizavel=True,
            gpu_fisica_detectada=True,
        )
        texto = _descrever_ambiente(ambiente)
        self.assertIn("RTX 3060", texto)
        self.assertIn("medium", texto)
        self.assertIn("faster-whisper", texto)

    def test_ambiente_cpu(self):
        from media_para_texto.gui.janela import _descrever_ambiente
        from media_para_texto.hardware import AmbienteHardware

        ambiente = AmbienteHardware(
            dispositivo="cpu",
            motor="faster-whisper",
            modelo_recomendado="base",
            tipo_computacao="int8",
            nucleos_cpu=8,
            gpus=(),
            nome_gpu=None,
            vram_total_mb=None,
            cuda_utilizavel=False,
            gpu_fisica_detectada=False,
        )
        texto = _descrever_ambiente(ambiente)
        self.assertIn("CPU", texto)
        self.assertNotIn("CUDA", texto)


if __name__ == "__main__":
    unittest.main()
