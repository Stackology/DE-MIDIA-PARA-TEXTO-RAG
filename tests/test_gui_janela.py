"""
Testes da janela principal da GUI (gui.janela).

Requerem a biblioteca Tk do sistema, o customtkinter e um servidor de
exibição; sem qualquer um deles (CI sem X11, Tk não instalado), os casos são
pulados — o restante da suíte não depende deles. As janelas são criadas e
destruídas sem entrar no mainloop; os diálogos (messagebox) são dublados.
"""

import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.gui import trabalhador
from media_para_texto.gui.trabalhador import ResultadoExecucao
from media_para_texto.pipeline import RelatorioProcessamento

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
        from media_para_texto.gui import janela as modulo_janela
        from media_para_texto.configuracao import ConfiguracaoAvancada
        from media_para_texto.gui.janela import AppConversorMidia

        # As preferências reais do usuário ficam isoladas: a janela lê a
        # configuração padrão e grava em memória durante os testes.
        patch_leitura = mock.patch.object(
            modulo_janela,
            "carregar_preferencias",
            return_value=ConfiguracaoAvancada(),
        )
        patch_leitura.start()
        self.addCleanup(patch_leitura.stop)
        patch_gravacao = mock.patch.object(modulo_janela, "salvar_preferencias")
        self.salvar_preferencias = patch_gravacao.start()
        self.addCleanup(patch_gravacao.stop)

        self.app = AppConversorMidia()
        self.app.update()  # Processa eventos pendentes sem entrar no mainloop.

    def tearDown(self):
        self.app.destroy()

    def _bombear_eventos(self, repeticoes: int = 25) -> None:
        """Processa os eventos agendados via after() sem entrar no mainloop."""
        for _ in range(repeticoes):
            self.app.update()
            time.sleep(0.02)

    def test_agendar_repassa_argumentos_posicionais_e_nomeados(self):
        # Regressão dos erros relatados: a chamada do callable (antes
        # 'bool' não chamável) e a recusa de argumentos nomeados
        # ("unexpected keyword argument 'text'").
        recebido: dict[str, object] = {}

        def registrar(*argumentos: object, **nomeados: object) -> None:
            recebido["posicionais"] = argumentos
            recebido["nomeados"] = nomeados

        self.app._agendar(registrar, "a", 1, texto="Olá")
        self._bombear_eventos()
        self.assertEqual(recebido["posicionais"], ("a", 1))
        self.assertEqual(recebido["nomeados"], {"texto": "Olá"})

    def test_agendar_atualiza_widgets_a_partir_do_fio_de_trabalho(self):
        # O pipeline roda em outro fio: as atualizações precisam atravessar
        # o after() e chegar aos widgets no fio da interface.
        def trabalho() -> None:
            self.app._agendar(self.app.txt_transcricao.delete, "0.0", "end")
            self.app._agendar(
                self.app.txt_transcricao.insert, "0.0", "[00:00] Do fio de trabalho."
            )
            self.app._agendar(self.app.lbl_status.configure, text="Status do fio")

        fio = threading.Thread(target=trabalho)
        fio.start()
        fio.join(timeout=5)
        self._bombear_eventos()
        self.assertIn(
            "[00:00] Do fio de trabalho.", self.app.txt_transcricao.get("0.0", "end")
        )
        self.assertNotIn("Aguardando execução", self.app.txt_transcricao.get("0.0", "end"))
        self.assertEqual(self.app.lbl_status.cget("text"), "Status do fio")

    def test_processamento_em_segundo_plano_preenche_a_transcricao(self):
        # Regressão do fluxo relatado: o backend conclui (arquivos .md
        # gravados), mas o texto precisa ser injetado nas caixas via
        # _agendar quando o fio de trabalho terminar.
        pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(pasta, ignore_errors=True))
        midia = pasta / "video.mp4"
        midia.write_bytes(b"x")
        md = pasta / "video.md"
        md.write_text("[00:00] Transcrição marshalled com sucesso.", encoding="utf-8")
        relatorio = RelatorioProcessamento(origem=midia, status="ok", caminho_md=md)

        with mock.patch.object(
            trabalhador, "baixar_midia", return_value=[midia]
        ), mock.patch.object(
            trabalhador, "detectar_ambiente", return_value=object()
        ), mock.patch.object(
            trabalhador, "criar_motor", return_value=mock.MagicMock()
        ), mock.patch.object(
            trabalhador, "processar_arquivo", return_value=relatorio
        ):
            self.app.entry_url.insert(0, "https://exemplo.com/video")
            self.app.executar_pipeline()

            # Bombeia o mainloop enquanto o fio de trabalho processa; o
            # botão volta a "normal" somente quando a conclusão atravessa o
            # _agendar e atualiza a tela.
            prazo = time.monotonic() + 10.0
            while time.monotonic() < prazo:
                self.app.update()
                if self.app.btn_processar.cget("state") == "normal":
                    break
                time.sleep(0.02)

        conteudo = self.app.txt_transcricao.get("0.0", "end")
        self.assertIn("[00:00] Transcrição marshalled com sucesso.", conteudo)
        self.assertNotIn("Aguardando execução", conteudo)
        self.assertIn("Concluído", self.app.lbl_status.cget("text"))
        self.assertEqual(self.app.btn_processar.cget("state"), "normal")

    def test_layout_do_rascunho(self):
        # Seletores com todas as opções, idioma padrão (Português) e
        # textos de espera nas caixas do corpo.
        self.assertEqual(self.app.tipo_midia_var.get(), "Vídeo Completo (MP4)")
        valores = self.app.dropdown_midia.cget("values")
        self.assertIn("Vídeo Completo (MP4)", valores)
        self.assertIn("Vídeo Completo (MKV)", valores)
        self.assertIn("GIF Animado (WhatsApp)", valores)
        self.assertIn("Apenas Áudio (MP3)", valores)
        self.assertIn("Apenas Áudio (WAV)", valores)
        self.assertIn("Apenas Áudio (FLAC)", valores)
        self.assertEqual(self.app.idioma_var.get(), "Português")
        valores_idioma = self.app.combo_idioma.cget("values")
        self.assertEqual(valores_idioma[0], "Português")
        self.assertEqual(valores_idioma[1], "Inglês")
        self.assertNotIn("Automático (detectar idioma)", valores_idioma)
        self.assertIn("Espanhol", valores_idioma)
        self.assertIn("Aguardando execução", self.app.txt_transcricao.get("0.0", "end"))
        self.assertIn("Aguardando execução", self.app.txt_traducao.get("0.0", "end"))
        self.assertIn(
            "Idioma de destino: Português (pt)",
            self.app.txt_traducao.get("0.0", "end"),
        )
        self.assertEqual(self.app.lbl_status.cget("text"), "Pronto.")
        # A barra de progresso começa oculta e o botão de processamento visível.
        self.assertFalse(self.app.barra_progresso.grid_info())
        self.assertTrue(self.app.btn_processar.grid_info())
        # Atalhos de acesso rápido às pastas de saída ficam na barra superior.
        self.assertTrue(self.app.btn_pasta_transcricoes.grid_info())
        self.assertTrue(self.app.btn_pasta_midias.grid_info())

    def test_seletores_usam_dropdown_moderno_sem_menu_nativo(self):
        from media_para_texto.gui.dropdown import SeletorOpcoes

        self.assertIsInstance(self.app.dropdown_midia, SeletorOpcoes)
        self.assertIsInstance(self.app.combo_idioma, SeletorOpcoes)

        self.app.dropdown_midia._abrir()
        self._bombear_eventos(repeticoes=3)
        popup = self.app.dropdown_midia._popup
        self.assertIsNotNone(popup)
        self.assertNotIsInstance(popup, tkinter.Menu)
        self.app.dropdown_midia._fechar()

    def test_atalhos_de_pasta_abrem_as_pastas_de_saida(self):
        from media_para_texto.gui.trabalhador import (
            PASTA_MIDIAS,
            PASTA_TRANSCRICOES,
        )

        with mock.patch(
            "media_para_texto.gui.janela.abrir_pasta"
        ) as utilitario:
            self.app.btn_pasta_transcricoes.invoke()
            self.app.btn_pasta_midias.invoke()

        self.assertEqual(
            [chamada.args[0] for chamada in utilitario.call_args_list],
            [PASTA_TRANSCRICOES, PASTA_MIDIAS],
        )

    def test_url_vazia_alerta_e_nao_inicia_execucao(self):
        with mock.patch(
            "media_para_texto.gui.janela.messagebox.showwarning"
        ) as alerta:
            self.app.executar_pipeline()
        alerta.assert_called_once()
        self.assertIsNone(self.app._execucao)

    def test_selecao_invalida_alerta_e_nao_inicia_execucao(self):
        # Defesa: mesmo com menu fechado, um valor inesperado não inicia nada.
        self.app.entry_url.insert(0, "https://youtu.be/x")
        self.app.idioma_var.set("Klingon")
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
        # A transcrição original é automática; o seletor define o destino.
        self.assertIsNone(nomeados["idioma"])
        self.assertEqual(nomeados["idioma_traducao"], "pt")
        self.assertEqual(nomeados["formato"].rotulo, "Vídeo Completo (MP4)")
        self.assertEqual(nomeados["formato"].extensao, "mp4")
        execucao_falsa.iniciar.assert_called_once()
        # O botão permanece visível (desabilitado) e a barra de progresso aparece.
        self.assertEqual(self.app.btn_processar.cget("state"), "disabled")
        self.assertTrue(self.app.btn_processar.grid_info())
        self.assertTrue(self.app.barra_progresso.grid_info())

    def test_seletor_apenas_audio_marca_so_audio(self):
        self.app.entry_url.insert(0, "https://youtu.be/x")
        self.app.tipo_midia_var.set("Apenas Áudio (WAV)")
        with mock.patch(
            "media_para_texto.gui.janela.ExecucaoPipeline",
            return_value=mock.MagicMock(),
        ) as fabrica:
            self.app.executar_pipeline()
        formato = fabrica.call_args.kwargs["formato"]
        self.assertEqual(formato.tipo, "audio")
        self.assertEqual(formato.extensao, "wav")

    def test_seletor_gif_marca_formato_gif(self):
        self.app.entry_url.insert(0, "https://youtu.be/x")
        self.app.tipo_midia_var.set("GIF Animado (WhatsApp)")
        with mock.patch(
            "media_para_texto.gui.janela.ExecucaoPipeline",
            return_value=mock.MagicMock(),
        ) as fabrica:
            self.app.executar_pipeline()
        formato = fabrica.call_args.kwargs["formato"]
        self.assertEqual(formato.tipo, "gif")
        self.assertEqual(formato.extensao, "gif")

    def test_conclusao_preenche_a_transcricao(self):
        self.app._ao_concluir(
            ResultadoExecucao(
                texto_original="[00:00] Olá.",
                texto_traducao=None,
                caminhos_originais=[Path("x.md")],
            )
        )
        conteudo = self.app.txt_transcricao.get("0.0", "end")
        self.assertIn("[00:00] Olá.", conteudo)
        self.assertNotIn("Aguardando execução", conteudo)
        self.assertEqual(self.app.btn_processar.cget("state"), "normal")
        self.assertTrue(self.app.btn_processar.grid_info())
        self.assertFalse(self.app.barra_progresso.grid_info())
        self.assertIn("Concluído", self.app.lbl_status.cget("text"))

    def test_conclusao_preenche_a_traducao_na_caixa_direita(self):
        self.app._ao_concluir(
            ResultadoExecucao(
                texto_original="[00:00] Olá.",
                texto_traducao="[00:00] Hello.",
                caminhos_originais=[Path("x.md")],
                caminhos_traducao=[Path("traducoes/x.md")],
            )
        )
        self.assertIn("[00:00] Olá.", self.app.txt_transcricao.get("0.0", "end"))
        self.assertIn("[00:00] Hello.", self.app.txt_traducao.get("0.0", "end"))
        status = self.app.lbl_status.cget("text")
        self.assertIn("transcrição", status)
        self.assertIn("tradução", status)

    def test_painel_de_traducao_acompanha_o_idioma_selecionado(self):
        self.app.idioma_var.set("Inglês")
        self.app._ao_concluir(
            ResultadoExecucao(
                texto_original="[00:00] Hi.",
                texto_traducao=None,
                caminhos_originais=[Path("x.md")],
            )
        )
        texto = self.app.txt_traducao.get("0.0", "end")
        self.assertIn("Idioma de destino: Inglês (en)", texto)

    def test_painel_de_traducao_sem_direcao_para_idioma_unico(self):
        self.app.idioma_var.set("Espanhol")
        self.app._ao_concluir(
            ResultadoExecucao(
                texto_original="[00:00] Hola.",
                texto_traducao=None,
                caminhos_originais=[Path("x.md")],
            )
        )
        texto = self.app.txt_traducao.get("0.0", "end")
        self.assertNotIn("Direção selecionada", texto)
        self.assertIn("Idioma de destino: Espanhol (es)", texto)

    def test_barra_de_progresso_separada_do_botao(self):
        self.app._definir_em_execucao(True)
        # O botão permanece no grid mas desabilitado.
        self.assertTrue(self.app.btn_processar.grid_info())
        self.assertEqual(self.app.btn_processar.cget("state"), "disabled")
        # A barra de progresso surge separada.
        self.assertTrue(self.app.barra_progresso.grid_info())
        self.assertEqual(self.app.entry_url.cget("state"), "disabled")
        self.assertEqual(self.app.combo_idioma.cget("state"), "disabled")
        self.assertEqual(self.app.dropdown_midia.cget("state"), "disabled")

        self.app._atualizar_progresso(0.47, "Transcrevendo (1/1): a.mp3")
        self.assertAlmostEqual(self.app.barra_progresso.get(), 0.47, places=2)
        self.assertEqual(self.app.lbl_progresso.cget("text"), "47%")
        self.assertIn("Transcrevendo", self.app.lbl_status.cget("text"))

        self.app._definir_em_execucao(False)
        self.assertTrue(self.app.btn_processar.grid_info())
        self.assertFalse(self.app.barra_progresso.grid_info())
        self.assertEqual(self.app.btn_processar.cget("state"), "normal")
        self.assertEqual(self.app.entry_url.cget("state"), "normal")
        self.assertEqual(self.app.combo_idioma.cget("state"), "readonly")
        self.assertEqual(self.app.dropdown_midia.cget("state"), "readonly")
        self.assertEqual(self.app.lbl_progresso.cget("text"), "0%")

    def test_ao_trocar_idioma_atualiza_painel_de_espera(self):
        self.app.idioma_var.set("Alemão")
        self.app._ao_trocar_idioma()
        texto = self.app.txt_traducao.get("0.0", "end")
        self.assertIn("Idioma de destino: Alemão (de)", texto)
        self.assertIn("Aguardando execução", texto)

    def test_abrir_menu_avancado_abre_toplevel_com_atalhos(self):
        self.app.abrir_menu_avancado()
        self.assertIsNotNone(self.app._janela_menu)
        self.assertTrue(self.app._janela_menu.winfo_exists())
        self.assertEqual(self.app._janela_menu.title(), "Configurações avançadas")

        # Segundo clique foca na mesma janela sem recriar
        primeira_janela = self.app._janela_menu
        self.app.abrir_menu_avancado()
        self.assertIs(self.app._janela_menu, primeira_janela)

    def test_menu_avancado_tem_painel_interativo_com_abas(self):
        self.app.abrir_menu_avancado()
        self._bombear_eventos(repeticoes=3)
        painel = self.app._painel_avancado
        self.assertIsNotNone(painel)
        # Seletores interativos de motor, dispositivo, precisão e modelo.
        self.assertEqual(painel.seletor_motor.get(), "Automático (melhor instalado)")
        self.assertEqual(
            painel.seletor_dispositivo.get(),
            "Automático (GPU quando disponível)",
        )
        self.assertEqual(
            painel.seletor_precisao.get(),
            "Automático (float16 na GPU, int8 na CPU)",
        )
        self.assertEqual(
            painel.seletor_modelo.get(), "Automático (conforme o hardware)"
        )

    def test_escolha_no_painel_atualiza_a_configuracao_da_janela(self):
        self.app.abrir_menu_avancado()
        self._bombear_eventos(repeticoes=3)
        painel = self.app._painel_avancado

        painel.seletor_dispositivo._selecionar("GPU (CUDA)")
        self._bombear_eventos(repeticoes=3)

        self.assertEqual(self.app._configuracao.dispositivo, "cuda")
        self.assertIn("cuda", self.app.lbl_configuracao.cget("text"))
        # A persistência acontece fora do fio da interface.
        self.assertTrue(self.salvar_preferencias.called)

    def test_configuracao_avancada_vai_para_o_pipeline(self):
        from media_para_texto.configuracao import ConfiguracaoAvancada

        self.app._configuracao = ConfiguracaoAvancada(
            dispositivo="cpu", tipo_computacao="int8", modelo="small"
        )
        self.app.entry_url.insert(0, "https://youtu.be/x")
        with mock.patch(
            "media_para_texto.gui.janela.ExecucaoPipeline",
            return_value=mock.MagicMock(),
        ) as fabrica:
            self.app.executar_pipeline()

        configuracao = fabrica.call_args.kwargs["configuracao"]
        self.assertEqual(configuracao.dispositivo, "cpu")
        self.assertEqual(configuracao.tipo_computacao, "int8")
        self.assertEqual(configuracao.modelo, "small")

    def test_atalhos_do_menu_avancado_delegam_ao_utilitario(self):
        import customtkinter as ctk

        from media_para_texto.cli.coleta import PASTA_DOWNLOADS
        from media_para_texto.gui.trabalhador import (
            PASTA_TRADUCOES,
            PASTA_TRANSCRICOES,
        )

        self.app.abrir_menu_avancado()
        self._bombear_eventos(repeticoes=3)

        botoes: list[ctk.CTkButton] = []

        def coletar(widget: tkinter.Misc) -> None:
            for filho in widget.winfo_children():
                if isinstance(filho, ctk.CTkButton):
                    botoes.append(filho)
                coletar(filho)

        coletar(self.app._janela_menu)
        atalhos = [
            botao
            for botao in botoes
            if str(botao.cget("text")).startswith("Abrir Pasta")
        ]
        self.assertEqual(len(atalhos), 3)

        with mock.patch(
            "media_para_texto.gui.janela.abrir_pasta"
        ) as utilitario:
            for botao in atalhos:
                botao.invoke()

        self.assertEqual(
            [chamada.args[0] for chamada in utilitario.call_args_list],
            [PASTA_TRANSCRICOES, PASTA_DOWNLOADS, PASTA_TRADUCOES],
        )

    def test_conclusao_do_modo_gif_mostra_relatorio(self):
        self.app._ao_concluir(
            ResultadoExecucao(
                texto_original="GIF(s) gerado(s) em 'midias':\n- video.gif",
                texto_traducao=None,
                caminhos_midias=[Path("midias/video.gif")],
            )
        )
        self.assertIn("video.gif", self.app.txt_transcricao.get("0.0", "end"))
        self.assertIn("Modo GIF", self.app.txt_traducao.get("0.0", "end"))
        self.assertIn("GIF", self.app.lbl_status.cget("text"))
        self.assertEqual(self.app.btn_processar.cget("state"), "normal")

    def test_abrir_pasta_delega_ao_utilitario(self):
        pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(pasta, ignore_errors=True))

        with mock.patch(
            "media_para_texto.gui.janela.abrir_pasta"
        ) as utilitario:
            self.app._abrir_pasta(pasta)

        utilitario.assert_called_once_with(pasta)

    def test_abrir_pasta_em_erro_exibe_dialogo_com_caminho(self):
        from media_para_texto.gui.pastas import ErroAberturaPasta

        pasta = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(pasta, ignore_errors=True))

        with mock.patch(
            "media_para_texto.gui.janela.abrir_pasta",
            side_effect=ErroAberturaPasta(f"não abriu '{pasta}'"),
        ), mock.patch(
            "media_para_texto.gui.janela.messagebox.showinfo"
        ) as showinfo:
            self.app._abrir_pasta(pasta)

        showinfo.assert_called_once()
        self.assertIn(str(pasta), showinfo.call_args.args[1])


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
