"""
Testes do seletor suspenso moderno da GUI (gui.dropdown).

Os casos exigem Tk, customtkinter e um servidor de exibição; sem qualquer um
deles são pulados, como nos demais testes da interface. O foco é a regressão
do menu nativo do Tkinter (que invertia o cursor no Linux): o popup precisa
ser um CTkToplevel com botões, nunca um tkinter.Menu.
"""

import time
import tkinter
import unittest
from unittest import mock

try:
    import importlib.util

    if importlib.util.find_spec("customtkinter") is None:
        raise ImportError("customtkinter não instalado")
    _raiz_de_sonda = tkinter.Tk()
    _raiz_de_sonda.destroy()
    del _raiz_de_sonda
    GUI_DISPONIVEL = True
except Exception:  # Tk ausente (ImportError) ou sem display (TclError).
    GUI_DISPONIVEL = False


def _botoes(widget: tkinter.Misc):
    """Percorre a árvore e devolve todos os CTkButton encontrados."""
    import customtkinter as ctk

    for filho in widget.winfo_children():
        if isinstance(filho, ctk.CTkButton):
            yield filho
        yield from _botoes(filho)


@unittest.skipUnless(GUI_DISPONIVEL, "Tk/customtkinter ou display indisponíveis")
class TestSeletorOpcoes(unittest.TestCase):
    """Verifica valor, estado, abertura, seleção e fechamento do seletor."""

    def setUp(self):
        import customtkinter as ctk

        from media_para_texto.gui.dropdown import SeletorOpcoes

        self.ctk = ctk
        self.raiz = ctk.CTk()
        self.variavel = tkinter.StringVar(value="A")
        self.comando = mock.Mock()
        self.seletor = SeletorOpcoes(
            self.raiz,
            values=["A", "B", "C"],
            variable=self.variavel,
            width=180,
            command=self.comando,
        )
        self.seletor.pack(padx=10, pady=10)
        self.raiz.update()

    def tearDown(self):
        self.raiz.destroy()

    def _bombear(self, repeticoes: int = 5) -> None:
        for _ in range(repeticoes):
            self.raiz.update()
            time.sleep(0.01)

    def _abrir(self) -> None:
        self.seletor._abrir()
        self._bombear()
        self.assertTrue(self.seletor.aberto)

    def _botao_da_opcao(self, rotulo: str):
        for botao in _botoes(self.seletor._popup):
            if rotulo in botao.cget("text"):
                return botao
        self.fail(f"Opção '{rotulo}' não encontrada no popup")

    def test_valor_inicial_values_e_estado(self):
        self.assertEqual(self.seletor.get(), "A")
        self.assertEqual(self.seletor.cget("values"), ["A", "B", "C"])
        self.assertEqual(self.seletor.cget("state"), "readonly")
        self.assertEqual(self.seletor.cget("text"), "A  ▾")

    def test_set_atualiza_variavel_e_texto_sem_disparar_comando(self):
        self.seletor.set("B")
        self._bombear()
        self.assertEqual(self.variavel.get(), "B")
        self.assertEqual(self.seletor.cget("text"), "B  ▾")
        self.comando.assert_not_called()

    def test_selecao_pelo_popup_atualiza_variavel_e_dispara_comando(self):
        self._abrir()
        self._botao_da_opcao("B").invoke()
        self._bombear()
        self.assertEqual(self.variavel.get(), "B")
        self.comando.assert_called_once_with("B")
        self.assertFalse(self.seletor.aberto)

    def test_popup_nao_usa_menu_nativo_do_tkinter(self):
        self._abrir()
        popup = self.seletor._popup
        self.assertIsInstance(popup, self.ctk.CTkToplevel)
        self.assertNotIsInstance(popup, tkinter.Menu)
        menus = [
            filho
            for filho in self._descendentes(popup)
            if isinstance(filho, tkinter.Menu)
        ]
        self.assertEqual(menus, [])

    def _descendentes(self, widget: tkinter.Misc):
        for filho in widget.winfo_children():
            yield filho
            yield from self._descendentes(filho)

    def test_estado_disabled_nao_abre_lista(self):
        self.seletor.configure(state="disabled")
        self.assertEqual(self.seletor.cget("state"), "disabled")
        self.seletor._abrir()
        self._bombear()
        self.assertFalse(self.seletor.aberto)

        self.seletor.configure(state="readonly")
        self.assertEqual(self.seletor.cget("state"), "readonly")
        self._abrir()

    def test_escape_fecha_lista(self):
        self._abrir()
        retorno = self.seletor._ao_escape(mock.Mock())
        self._bombear()
        self.assertEqual(retorno, "break")
        self.assertFalse(self.seletor.aberto)

    def test_clique_fora_fecha_lista(self):
        self._abrir()
        self.seletor._ao_clique_popup(mock.Mock(x_root=0, y_root=0))
        self._bombear()
        self.assertFalse(self.seletor.aberto)

    def test_clique_dentro_nao_fecha_lista(self):
        self._abrir()
        popup = self.seletor._popup
        evento = mock.Mock(
            x_root=popup.winfo_rootx() + 5,
            y_root=popup.winfo_rooty() + 5,
        )
        self.seletor._ao_clique_popup(evento)
        self._bombear()
        self.assertTrue(self.seletor.aberto)

    def test_evento_de_configuracao_da_janela_nao_fecha_a_lista(self):
        # Regressão: um evento <Configure> da janela principal (disparado
        # pelo gerenciador de janelas ao mapear o popup) não pode fechar a
        # lista — ela apenas se reposiciona.
        self._abrir()
        self.raiz.event_generate("<Configure>")
        self._bombear()
        self.assertTrue(self.seletor.aberto)

    def test_configure_values_e_command(self):
        novo_comando = mock.Mock()
        self.seletor.configure(values=["X", "Y"], command=novo_comando)
        self.assertEqual(self.seletor.cget("values"), ["X", "Y"])
        self.variavel.set("X")
        self._abrir()
        self._botao_da_opcao("Y").invoke()
        self._bombear()
        self.assertEqual(self.variavel.get(), "Y")
        novo_comando.assert_called_once_with("Y")
        self.comando.assert_not_called()

    def test_troca_de_variavel_move_o_trace(self):
        nova = tkinter.StringVar(value="C")
        self.seletor.configure(variable=nova)
        self._bombear()
        self.assertEqual(self.seletor.get(), "C")
        self.assertEqual(self.seletor.cget("text"), "C  ▾")

        self.variavel.set("B")  # Variável antiga não deve mais afetar o texto.
        self._bombear()
        self.assertEqual(self.seletor.cget("text"), "C  ▾")

        nova.set("A")
        self._bombear()
        self.assertEqual(self.seletor.cget("text"), "A  ▾")

    def test_destroy_remove_o_trace_da_variavel(self):
        self.assertGreaterEqual(len(self.variavel.trace_info()), 1)
        self.seletor.destroy()
        self._bombear()
        self.assertEqual(
            [info for info in self.variavel.trace_info() if info[1] == "write"],
            [],
        )

    def test_popup_fica_dentro_da_area_virtual_da_tela(self):
        self._abrir()
        popup = self.seletor._popup
        self.assertGreaterEqual(popup.winfo_rootx(), self.raiz.winfo_vrootx())
        self.assertGreaterEqual(popup.winfo_rooty(), self.raiz.winfo_vrooty())
        self.assertLessEqual(
            popup.winfo_rootx() + popup.winfo_width(),
            self.raiz.winfo_vrootx() + self.raiz.winfo_vrootwidth(),
        )
        self.assertLessEqual(
            popup.winfo_rooty() + popup.winfo_height(),
            self.raiz.winfo_vrooty() + self.raiz.winfo_vrootheight(),
        )


if __name__ == "__main__":
    unittest.main()
