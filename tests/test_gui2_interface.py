"""
Testes da nova interface em Flet (gui2), sem abrir uma janela real.

Os controles Flet são construídos normalmente (não exigem display), mas as
operações de sessão são dubladas por ``_PaginaFalsa``: ``add``, ``update``,
``run_task`` e a pilha de diálogos. Assim validamos o layout, os estados de
execução e a ponte com os callbacks sem depender de um servidor gráfico.
"""

from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

try:
    if importlib.util.find_spec("flet") is None:
        raise ImportError("flet não instalado")
    import flet as ft

    from media_para_texto.gui2.botoes import criar_botao_pasta
    from media_para_texto.gui2.dropdown import criar_dropdown
    from media_para_texto.gui2.formatos import TIPO_GIF
    from media_para_texto.gui2.janela import AppConversorMidia
    from media_para_texto.gui2.painel import PainelAvancado
    from media_para_texto.gui2.trabalhador import ResultadoExecucao

    FLET_DISPONIVEL = True
except ImportError:  # pragma: no cover - depende do ambiente de testes.
    FLET_DISPONIVEL = False


class _JanelaFalsa:
    """Dublê mínimo da janela nativa exposta por ``page.window``."""

    def __init__(self) -> None:
        self.width = 0
        self.height = 0
        self.min_width = 0
        self.min_height = 0
        self.prevent_close = False
        self.on_event = None
        self.destruida = False

    async def destroy(self) -> None:
        self.destruida = True


class _PaginaFalsa:
    """Dublê da ``ft.Page`` para exercitar os controles sem sessão Flet."""

    def __init__(self) -> None:
        self.window = _JanelaFalsa()
        self.controls: list[object] = []
        self.dialogos: list[object] = []
        self.tarefas: list[tuple[object, tuple, dict]] = []
        self.updates = 0

    def add(self, *controles: object) -> None:
        self.controls.extend(controles)

    def update(self) -> None:
        self.updates += 1

    def run_task(self, handler: object, *args: object, **kwargs: object) -> object:
        self.tarefas.append((handler, args, kwargs))
        return object()

    def show_dialog(self, dialogo: object) -> None:
        dialogo.open = True
        self.dialogos.append(dialogo)

    def pop_dialog(self) -> object | None:
        for dialogo in reversed(self.dialogos):
            if getattr(dialogo, "open", False):
                dialogo.open = False
                self.dialogos.remove(dialogo)
                return dialogo
        return None


class _FioImediato:
    """Substitui ``threading.Thread`` executando o alvo na própria chamada."""

    def __init__(self, target, args=(), daemon=None, **kwargs) -> None:
        self.target = target
        self.args = args
        self.daemon = daemon

    def start(self) -> None:
        self.target(*self.args)


@unittest.skipUnless(FLET_DISPONIVEL, "flet não instalado")
class TestJanelaFlet(unittest.TestCase):
    """Verifica a montagem da janela e os estados de execução."""

    def setUp(self):
        self.pagina = _PaginaFalsa()
        self.app = AppConversorMidia(self.pagina)

    def test_layout_tem_as_cinco_faixas_principais(self):
        coluna = self.pagina.controls[0]
        self.assertEqual(len(coluna.controls), 5)
        self.assertEqual(self.app.dropdown_midia.value, "Vídeo Completo (MP4)")
        self.assertGreater(len(self.app.dropdown_idioma.options), 2)
        self.assertIn("Aguardando execução", self.app.txt_transcricao.value)

    def test_url_vazia_mostra_alerta_sem_iniciar_pipeline(self):
        self.app.executar_pipeline()
        self.assertEqual(len(self.pagina.dialogos), 1)
        self.assertEqual(self.pagina.dialogos[0].title.value, "URL obrigatória")
        self.assertIsNone(self.app._execucao)

    def test_formato_invalido_mostra_alerta(self):
        self.app.campo_url.value = "https://exemplo.com/video"
        self.app.dropdown_midia.value = "Formato inexistente"
        self.app.executar_pipeline()
        self.assertEqual(self.pagina.dialogos[0].title.value, "Seleção inválida")
        self.assertIsNone(self.app._execucao)

    def test_estado_em_execucao_desabilita_entradas_e_exibe_barra(self):
        self.app._definir_em_execucao(True)
        self.assertTrue(self.app.area_progresso.visible)
        self.assertTrue(self.app.btn_processar.disabled)
        self.assertTrue(self.app.campo_url.disabled)
        self.assertTrue(self.app.dropdown_midia.disabled)
        self.assertTrue(self.app.dropdown_idioma.disabled)
        self.assertEqual(self.app.lbl_progresso.value, "0%")

        self.app._definir_em_execucao(False)
        self.assertFalse(self.app.area_progresso.visible)
        self.assertFalse(self.app.btn_processar.disabled)
        self.assertFalse(self.app.campo_url.disabled)
        self.assertFalse(self.app.dropdown_midia.disabled)
        self.assertFalse(self.app.dropdown_idioma.disabled)

    def test_progresso_atualiza_barra_percentual_e_status(self):
        self.app._atualizar_progresso(0.456, "Transcrevendo...")
        self.assertAlmostEqual(self.app.barra_progresso.value, 0.456)
        self.assertEqual(self.app.lbl_progresso.value, "46%")
        self.assertEqual(self.app.lbl_status.value, "Transcrevendo...")

    def test_clique_duplo_nao_cria_segunda_execucao(self):
        self.app._execucao = SimpleNamespace(em_execucao=True)
        self.app.campo_url.value = "https://exemplo.com/video"
        with mock.patch.object(self.app, "_mostrar_alerta") as alerta:
            self.app.executar_pipeline()
        alerta.assert_not_called()
        self.assertIs(self.app._execucao.em_execucao, True)

    def test_executar_pipeline_entrega_opcoes_e_callbacks_ao_trabalhador(self):
        self.app.campo_url.value = "https://exemplo.com/video"
        self.app.dropdown_midia.value = "GIF Animado (WhatsApp)"
        self.app.dropdown_idioma.value = "Espanhol"

        with mock.patch(
            "media_para_texto.gui2.janela.ExecucaoPipeline"
        ) as classe:
            execucao = classe.return_value
            execucao.em_execucao = False
            self.app.executar_pipeline()

        argumentos = classe.call_args.kwargs
        self.assertEqual(argumentos["url"], "https://exemplo.com/video")
        self.assertIsNone(argumentos["idioma"])
        self.assertEqual(argumentos["idioma_traducao"], "es")
        self.assertEqual(argumentos["formato"].tipo, TIPO_GIF)
        self.assertIs(argumentos["configuracao"], self.app._configuracao)
        execucao.iniciar.assert_called_once()
        self.assertTrue(self.app.area_progresso.visible)
        self.assertTrue(self.app.btn_processar.disabled)

        # Os callbacks do trabalhador apenas enfileiram; a página é atualizada
        # pelo _bombear_fila no laço do Flet.
        argumentos["ao_progresso"]("Baixando...")
        self.assertEqual(self.app._fila_atualizacoes.qsize(), 1)

    def test_ao_concluir_preenche_original_e_traducao(self):
        resultado = ResultadoExecucao(
            texto_original="# Original",
            texto_traducao="# Tradução",
            caminhos_originais=[Path("transcricoes/video.md")],
            caminhos_traducao=[Path("traducoes/video.md")],
        )
        self.app._ao_concluir(resultado)
        self.assertEqual(self.app.txt_transcricao.value, "# Original")
        self.assertEqual(self.app.txt_traducao.value, "# Tradução")
        self.assertIn("1 transcrição", self.app.lbl_status.value)
        self.assertIn("1 tradução", self.app.lbl_status.value)
        self.assertFalse(self.app.btn_processar.disabled)

    def test_ao_concluir_modo_gif_explica_ausencia_de_texto(self):
        resultado = ResultadoExecucao(
            texto_original="GIF(s) gerado(s) em 'midias':\n- video.gif",
            texto_traducao=None,
            caminhos_midias=[Path("midias/video.gif")],
        )
        self.app._ao_concluir(resultado)
        self.assertIn("Modo GIF", self.app.txt_traducao.value)
        self.assertIn("Nenhuma transcrição", self.app.txt_traducao.value)
        self.assertIn("1 GIF", self.app.lbl_status.value)

    def test_ao_concluir_sem_traducao_mostra_aviso_do_destino(self):
        self.app.dropdown_idioma.value = "Espanhol"
        resultado = ResultadoExecucao(
            texto_original="# Original",
            texto_traducao=None,
            caminhos_originais=[Path("transcricoes/video.md")],
            aviso_traducao="Modelo de tradução ausente.",
        )
        self.app._ao_concluir(resultado)
        self.assertIn("Espanhol", self.app.txt_traducao.value)
        self.assertIn("Modelo de tradução ausente.", self.app.txt_traducao.value)

    def test_trocar_idioma_atualiza_painel_de_espera(self):
        self.app.dropdown_idioma.value = "Espanhol"
        self.app._ao_trocar_idioma()
        self.assertIn("Espanhol", self.app.txt_traducao.value)
        self.assertIn("Aguardando execução", self.app.txt_traducao.value)

    def test_trocar_idioma_e_ignorado_durante_execucao(self):
        self.app._execucao = SimpleNamespace(em_execucao=True)
        antes = self.app.txt_traducao.value
        self.app.dropdown_idioma.value = "Espanhol"
        self.app._ao_trocar_idioma()
        self.assertEqual(self.app.txt_traducao.value, antes)

    def test_ao_falhar_mostra_alerta_e_restaura_controles(self):
        self.app._definir_em_execucao(True)
        self.app._ao_falhar("Falha simulada")
        self.assertEqual(self.app.lbl_status.value, "Falha no processamento.")
        self.assertFalse(self.app.btn_processar.disabled)
        self.assertEqual(self.pagina.dialogos[-1].title.value, "Falha no processamento")

    def test_abrir_menu_cria_painel_e_nao_duplica(self):
        with mock.patch.object(self.app, "_detectar_ambiente_painel") as detectar:
            self.app.abrir_menu_avancado()
            self.app.abrir_menu_avancado()
        self.assertIsNotNone(self.app._painel_avancado)
        self.assertIs(self.app._janela_menu, self.app._painel_avancado.dialogo)
        self.assertEqual(len(self.pagina.dialogos), 1)
        self.assertEqual(detectar.call_count, 1)

    def test_mudar_configuracao_atualiza_indicador_e_persiste(self):
        from media_para_texto.configuracao import ConfiguracaoAvancada

        configuracao = ConfiguracaoAvancada(threads=4)
        with (
            mock.patch(
                "media_para_texto.gui2.janela.salvar_preferencias"
            ) as salvar,
            mock.patch(
                "media_para_texto.gui2.janela.threading.Thread",
                _FioImediato,
            ),
        ):
            self.app._ao_mudar_configuracao(configuracao)
        self.assertEqual(self.app.lbl_configuracao.value, configuracao.resumo_curto())
        # A gravação acontece em fio próprio; o conteúdo é o mesmo objeto.
        salvar.assert_called_once_with(configuracao)

    def test_evento_de_fechamento_sem_execucao_agenda_encerramento(self):
        self.app._ao_evento_janela(SimpleNamespace(type=ft.WindowEventType.RESIZE))
        tarefas_antes = len(self.pagina.tarefas)
        self.app._ao_evento_janela(SimpleNamespace(type=ft.WindowEventType.CLOSE))
        self.assertEqual(len(self.pagina.tarefas), tarefas_antes + 1)
        self.assertEqual(
            self.pagina.tarefas[-1][0].__name__,
            "_encerrar_janela",
        )

    def test_evento_de_fechamento_com_execucao_pede_confirmacao(self):
        self.app._execucao = SimpleNamespace(em_execucao=True)
        with mock.patch.object(
            self.app, "_pedir_confirmacao_de_fechamento"
        ) as confirmar:
            self.app._ao_evento_janela(
                SimpleNamespace(type=ft.WindowEventType.CLOSE)
            )
        confirmar.assert_called_once()

    def test_mostrar_alerta_empilha_e_pop_dialog_fecha(self):
        self.app._mostrar_alerta("Título", "Mensagem")
        dialogo = self.pagina.dialogos[-1]
        self.assertTrue(dialogo.open)
        self.pagina.pop_dialog()
        self.assertFalse(dialogo.open)


@unittest.skipUnless(FLET_DISPONIVEL, "flet não instalado")
class TestPainelFlet(unittest.TestCase):
    """Verifica as abas, os seletores e a publicação das escolhas."""

    def setUp(self):
        self.pagina = _PaginaFalsa()
        self.mudancas = []
        self.deteccoes = 0
        self.configuracao_inicial = __import__(
            "media_para_texto.configuracao", fromlist=["ConfiguracaoAvancada"]
        ).ConfiguracaoAvancada()

        def detectar():
            self.deteccoes += 1

        self.painel = PainelAvancado(
            self.pagina,
            configuracao=self.configuracao_inicial,
            ao_mudar=self.mudancas.append,
            ao_detectar=detectar,
            ao_abrir_pasta=lambda _pasta: None,
            pastas=(("Transcrições", Path("transcricoes")),),
            versao="9.9.9",
        )

    def test_abas_e_seletores_sao_montados(self):
        from media_para_texto.configuracao import OPCIONES_MOTOR

        self.assertEqual(self.painel._abas.length, 3)
        self.assertEqual(self.painel._abas.selected_index, 0)
        self.assertEqual(
            self.painel.seletor_motor.value,
            OPCIONES_MOTOR[0].rotulo,
        )
        self.assertGreater(len(self.painel.seletor_motor.options), 1)
        self.assertIn("Equivalente na CLI", self.painel.rotulo_comando.value)

    def test_selecionar_aba_por_nome(self):
        self.painel.selecionar_aba("Motor")
        self.assertEqual(self.painel._abas.selected_index, 1)
        self.painel.selecionar_aba("Pastas")
        self.assertEqual(self.painel._abas.selected_index, 2)
        with self.assertRaises(ValueError):
            self.painel.selecionar_aba("Inexistente")

    def test_alteracao_publica_configuracao(self):
        from media_para_texto.configuracao import OPCIONES_MOTOR

        self.painel.seletor_motor.value = OPCIONES_MOTOR[-1].rotulo
        self.painel._ao_alterar()
        self.assertEqual(len(self.mudancas), 1)
        self.assertEqual(
            self.mudancas[0].motor,
            OPCIONES_MOTOR[-1].codigo,
        )
        self.assertIn("--motor", self.painel.rotulo_comando.value)

    def test_threads_invalidas_mostram_erro_sem_publicar(self):
        self.painel.entrada_threads.value = "abc"
        self.painel._ao_alterar()
        self.assertEqual(self.mudancas, [])
        self.assertIn("Opção inválida", self.painel.rotulo_comando.value)
        self.assertEqual(self.painel.rotulo_comando.color, ft.Colors.ERROR)

    def test_caixa_de_download_publica_a_autorizacao(self):
        self.painel.caixa_download_modelo.value = True
        self.painel._ao_alterar()

        self.assertEqual(len(self.mudancas), 1)
        self.assertTrue(self.mudancas[0].permitir_download_modelo)
        self.assertIn("--baixar-modelo", self.painel.rotulo_comando.value)

    def test_atualizar_configuracao_reflete_a_autorizacao(self):
        from media_para_texto.configuracao import ConfiguracaoAvancada

        self.painel.atualizar_configuracao(
            ConfiguracaoAvancada(permitir_download_modelo=True)
        )
        self.assertTrue(self.painel.caixa_download_modelo.value)

    def test_restaurar_padroes_publica_configuracao_padrao(self):
        from media_para_texto.configuracao import ConfiguracaoAvancada

        self.painel.entrada_threads.value = "2"
        self.painel._ao_alterar()
        self.mudancas.clear()
        self.painel._restaurar_padroes()
        self.assertEqual(self.mudancas[-1], ConfiguracaoAvancada())
        self.assertEqual(self.painel.entrada_threads.value, "")

    def test_atualizar_ambiente_e_abrir_fechar(self):
        self.painel.atualizar_ambiente("GPU detectada")
        self.assertEqual(self.painel.rotulo_ambiente.value, "GPU detectada")
        self.painel.abrir()
        self.painel.abrir()
        self.assertEqual(len(self.pagina.dialogos), 1)
        self.assertTrue(self.painel.dialogo.open)
        self.painel.fechar()
        self.assertFalse(self.painel.dialogo.open)

    def test_callback_de_deteccao_e_disparado(self):
        botao = next(
            controle
            for controle in self.painel._abas.content.controls[1].controls[0].content.controls
            if isinstance(controle, ft.FilledTonalButton)
        )
        botao.on_click(None)
        self.assertEqual(self.deteccoes, 1)


@unittest.skipUnless(FLET_DISPONIVEL, "flet não instalado")
class TestComponentesReutilizaveis(unittest.TestCase):
    """Verifica as fábricas de dropdown e de botões de pasta."""

    def test_criar_dropdown_usa_rotulo_como_chave(self):
        dropdown = criar_dropdown(
            ["Português", "Inglês"], "Português", largura=200
        )
        self.assertEqual(dropdown.value, "Português")
        self.assertEqual([opcao.key for opcao in dropdown.options], ["Português", "Inglês"])
        self.assertEqual(dropdown.width, 200)

    def test_criar_dropdown_sem_opcoes_falha(self):
        with self.assertRaises(ValueError):
            criar_dropdown([], "")

    def test_botao_de_pasta_chama_callback_com_o_caminho(self):
        abertos: list[Path] = []
        pasta = Path("transcricoes")
        botao = criar_botao_pasta("Transcrições", pasta, abertos.append, largura=120)
        botao.on_click(None)
        self.assertEqual(abertos, [pasta])
        self.assertEqual(botao.width, 120)


if __name__ == "__main__":
    unittest.main()
