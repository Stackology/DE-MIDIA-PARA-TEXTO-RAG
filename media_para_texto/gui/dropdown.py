"""
Seletor de opções suspenso feito apenas com widgets do CustomTkinter.

Os widgets ``CTkComboBox`` e ``CTkOptionMenu`` do customtkinter delegam o
menu suspenso ao ``tkinter.Menu`` nativo (``tk_popup``). No Linux esse menu
nativo pode deixar o cursor do sistema invertido ou preso após a seleção.
Este módulo implementa o mesmo comportamento com ``CTkToplevel`` +
``CTkScrollableFrame`` + ``CTkButton``, sem menus nativos e sem dependências
externas, mantendo o cursor padrão do sistema consistente.

A API pública reproduz o subconjunto usado pela janela principal:
``get()``, ``set()``, ``configure(values=..., state=..., command=...)``,
``cget("values")`` e ``cget("state")``.
"""

from __future__ import annotations

import tkinter
from collections.abc import Callable, Sequence

import customtkinter as ctk

#: Rótulo do seletor fechado: valor corrente seguido da seta para baixo.
_SETA = "  ▾"

#: Altura máxima (px) da lista suspensa; acima disso o quadro rola.
_ALTURA_MAXIMA_POPUP = 280

#: Altura (px) de cada opção dentro da lista suspensa.
_ALTURA_OPCAO = 28


class SeletorOpcoes(ctk.CTkButton):
    """
    Seletor fechado (botão) com lista suspensa moderna e rolável.

    O botão exibe o valor corrente da variável associada e, ao ser clicado,
    abre um ``CTkToplevel`` sem moldura com uma opção por linha. A seleção
    atualiza a variável e dispara o comando opcional. Não usa
    ``tkinter.Menu``/``tk_popup``, evitando o bug de cursor do menu nativo
    no Linux.

    Args:
        master (tkinter.Misc): Widget pai.
        values (Sequence[str]): Rótulos exibidos na lista.
        variable (tkinter.StringVar): Variável que guarda o valor escolhido.
        width (int): Largura do seletor fechado.
        height (int): Altura do seletor fechado.
        command (Callable[[str], None] | None): Callback chamado com o
            rótulo selecionado pelo usuário (não é chamado por ``set()``).
        state (str): ``"readonly"`` (padrão, abre a lista) ou ``"disabled"``.
        **kwargs (object): Demais opções repassadas ao ``CTkButton``.
    """

    def __init__(
        self,
        master: tkinter.Misc,
        *,
        values: Sequence[str],
        variable: tkinter.StringVar,
        width: int = 200,
        height: int = 28,
        command: Callable[[str], None] | None = None,
        state: str = "readonly",
        **kwargs: object,
    ) -> None:
        # Atributos definidos antes de super().__init__ porque o construtor
        # do CTkButton pode acionar callbacks internos de desenho.
        self._valores: list[str] = [str(valor) for valor in values]
        self._variavel = variable
        self._comando = command
        self._estado_logico = "disabled" if state == "disabled" else "readonly"
        self._popup: ctk.CTkToplevel | None = None
        self._id_trace: str | None = None
        self._id_configurar: str | None = None
        self._toplevel_principal: tkinter.Misc | None = None

        super().__init__(
            master,
            text=self._texto_atual(),
            width=width,
            height=height,
            anchor="w",
            command=self._abrir,
            state="disabled" if self._estado_logico == "disabled" else "normal",
            **kwargs,
        )
        self._id_trace = self._variavel.trace_add("write", self._ao_variavel_mudar)

    # ------------------------------------------------------------------
    # API compatível com o subconjunto usado da CTkComboBox
    # ------------------------------------------------------------------

    def get(self) -> str:
        """
        Valor corrente do seletor.

        Returns:
            str: Rótulo guardado na variável associada.
        """
        return self._variavel.get()

    def set(self, valor: str) -> None:
        """
        Define o valor corrente sem disparar o comando de seleção.

        Args:
            valor (str): Rótulo a exibir e guardar na variável.
        """
        self._variavel.set(valor)

    def configure(self, **kwargs: object) -> None:
        """
        Configura o seletor mantendo a API da ``CTkComboBox``.

        Aceita ``values`` (nova lista de opções), ``state`` (``"readonly"``
        ou ``"disabled"``), ``command`` (callback de seleção) e qualquer
        opção nativa do ``CTkButton`` (``text``, ``fg_color`` etc.).

        Args:
            **kwargs (object): Opções a alterar.
        """
        if "values" in kwargs:
            valores = kwargs.pop("values")
            self._valores = [str(valor) for valor in valores]
        if "command" in kwargs:
            self._comando = kwargs.pop("command")
        if "state" in kwargs:
            estado = str(kwargs.pop("state"))
            self._estado_logico = "disabled" if estado == "disabled" else "readonly"
            if self._estado_logico == "disabled":
                self._fechar()
            kwargs["state"] = (
                "disabled" if self._estado_logico == "disabled" else "normal"
            )
        if "variable" in kwargs:
            nova_variavel = kwargs.pop("variable")
            self._trocar_variavel(nova_variavel)
            kwargs["text"] = self._texto_atual()
        super().configure(**kwargs)

    def cget(self, attribute_name: str) -> object:
        """
        Lê uma opção do seletor.

        Args:
            attribute_name (str): Nome da opção (``"values"``, ``"state"``,
                ``"command"`` ou qualquer atributo do ``CTkButton``).

        Returns:
            object: Valor correspondente.
        """
        if attribute_name == "values":
            return list(self._valores)
        if attribute_name == "state":
            return self._estado_logico
        if attribute_name == "command":
            return self._comando
        return super().cget(attribute_name)

    @property
    def aberto(self) -> bool:
        """
        Indica se a lista suspensa está aberta.

        Returns:
            bool: True quando o popup existe e está visível.
        """
        return self._popup is not None and self._popup.winfo_exists()

    # ------------------------------------------------------------------
    # Sincronização com a variável
    # ------------------------------------------------------------------

    def _texto_atual(self) -> str:
        """
        Monta o rótulo do seletor fechado.

        Returns:
            str: Valor corrente seguido da seta para baixo.
        """
        return f"{self._variavel.get()}{_SETA}"

    def _ao_variavel_mudar(self, *_argumentos: str) -> None:
        """
        Atualiza o texto do botão quando a variável muda por qualquer via.

        Args:
            *_argumentos (str): Argumentos do trace do Tk (ignorados).
        """
        try:
            if self.winfo_exists():
                self.configure(text=self._texto_atual())
        except tkinter.TclError:
            pass  # Widget já destruído durante o fechamento da janela.

    def _trocar_variavel(self, nova_variavel: tkinter.StringVar) -> None:
        """
        Passa a observar uma nova variável, removendo o trace da anterior.

        Args:
            nova_variavel (tkinter.StringVar): Variável a associar.
        """
        if self._id_trace is not None:
            try:
                self._variavel.trace_remove("write", self._id_trace)
            except tkinter.TclError:
                pass
        self._variavel = nova_variavel
        self._id_trace = self._variavel.trace_add("write", self._ao_variavel_mudar)

    # ------------------------------------------------------------------
    # Abertura, posicionamento e fechamento da lista suspensa
    # ------------------------------------------------------------------

    def _abrir(self) -> None:
        """Abre a lista suspensa abaixo do seletor (ou fecha se já aberta)."""
        if self._estado_logico == "disabled":
            return
        if self._popup is not None and self._popup.winfo_exists():
            self._fechar()
            return

        popup = ctk.CTkToplevel(self)
        self._popup = popup
        popup.overrideredirect(True)
        popup.configure(fg_color=("#ffffff", "#2b2b2b"))

        largura = max(self.winfo_width(), 140)
        altura = min(
            len(self._valores) * (_ALTURA_OPCAO + 2) + 10, _ALTURA_MAXIMA_POPUP
        )

        quadro = ctk.CTkScrollableFrame(
            popup,
            fg_color=("#ffffff", "#2b2b2b"),
            corner_radius=8,
            border_width=1,
            border_color=("gray70", "gray30"),
            scrollbar_button_color=("gray70", "gray30"),
            scrollbar_button_hover_color=("gray60", "gray20"),
        )
        quadro.pack(fill="both", expand=True)

        atual = self.get()
        for valor in self._valores:
            selecionado = valor == atual
            ctk.CTkButton(
                quadro,
                text=("✓  " if selecionado else "   ") + valor,
                anchor="w",
                height=_ALTURA_OPCAO,
                fg_color=("#d7e8f8", "#1f4e75") if selecionado else "transparent",
                hover_color=("#e5e5e5", "#3a3a3a"),
                text_color=("#1a1a1a", "#e5e5e5"),
                corner_radius=4,
                command=lambda escolha=valor: self._selecionar(escolha),
            ).pack(fill="x", padx=4, pady=1)

        x, y = self._posicao_popup(largura, altura)
        popup.geometry(f"{largura}x{altura}+{x}+{y}")

        popup.update_idletasks()
        popup.lift()
        try:
            popup.grab_set()
        except tkinter.TclError:
            pass  # Sem grab o popup ainda fecha por seleção/Escape.
        try:
            popup.focus_force()
        except tkinter.TclError:
            pass

        popup.bind("<Button-1>", self._ao_clique_popup, add="+")
        popup.bind("<Escape>", self._ao_escape, add="+")

        # A lista segue a janela principal quando ela se move.
        self._toplevel_principal = self.winfo_toplevel()
        self._id_configurar = self._toplevel_principal.bind(
            "<Configure>", self._ao_configurar_janela, add="+"
        )

    def _posicao_popup(self, largura: int, altura: int) -> tuple[int, int]:
        """
        Calcula a posição do popup, preferindo abaixo e dentro da tela.

        Usa as dimensões do root virtual do Tk para funcionar também em
        configurações com múltiplos monitores.

        Args:
            largura (int): Largura do popup em pixels.
            altura (int): Altura do popup em pixels.

        Returns:
            tuple[int, int]: Coordenadas ``(x, y)`` do canto superior esquerdo.
        """
        x = self.winfo_rootx()
        y = self.winfo_rooty() + self.winfo_height() + 2
        vroot_x = self.winfo_vrootx()
        vroot_y = self.winfo_vrooty()
        vroot_largura = self.winfo_vrootwidth()
        vroot_altura = self.winfo_vrootheight()

        if y + altura > vroot_y + vroot_altura:
            y = self.winfo_rooty() - altura - 2

        x = min(max(x, vroot_x), vroot_x + vroot_largura - largura)
        y = min(max(y, vroot_y), vroot_y + vroot_altura - altura)
        return x, y

    def _ao_clique_popup(self, evento: tkinter.Event) -> None:
        """
        Fecha a lista quando o usuário clica fora dos seus limites.

        Args:
            evento (tkinter.Event): Evento de clique capturado pelo grab.
        """
        popup = self._popup
        if popup is None or not popup.winfo_exists():
            return
        x, y = evento.x_root, evento.y_root
        px, py = popup.winfo_rootx(), popup.winfo_rooty()
        if not (
            px <= x < px + popup.winfo_width()
            and py <= y < py + popup.winfo_height()
        ):
            self._fechar()

    def _ao_escape(self, _evento: tkinter.Event) -> str:
        """
        Fecha a lista ao pressionar Escape.

        Args:
            _evento (tkinter.Event): Evento de teclado (ignorado).

        Returns:
            str: ``"break"`` para impedir que o evento continue propagando.
        """
        self._fechar()
        return "break"

    def _ao_configurar_janela(self, evento: tkinter.Event) -> None:
        """
        Reposiciona a lista quando a janela principal se move ou redimensiona.

        Args:
            evento (tkinter.Event): Evento de configuração da janela.
        """
        if (
            self._toplevel_principal is not None
            and evento.widget is self._toplevel_principal
        ):
            self._reposicionar_popup()

    def _reposicionar_popup(self) -> None:
        """Recalcula a posição do popup (segue a janela principal)."""
        popup = self._popup
        if popup is None or not popup.winfo_exists():
            return
        largura = max(self.winfo_width(), 140)
        altura = min(
            len(self._valores) * (_ALTURA_OPCAO + 2) + 10, _ALTURA_MAXIMA_POPUP
        )
        x, y = self._posicao_popup(largura, altura)
        try:
            popup.geometry(f"{largura}x{altura}+{x}+{y}")
        except tkinter.TclError:
            pass  # Popup já destruído.

    def _selecionar(self, valor: str) -> None:
        """
        Aplica a escolha do usuário, fecha a lista e dispara o comando.

        Args:
            valor (str): Rótulo escolhido.
        """
        self._variavel.set(valor)
        self._fechar()
        if self._comando is not None:
            self._comando(valor)

    def _fechar(self) -> None:
        """Fecha e destrói a lista suspensa, liberando o grab e os binds."""
        popup = self._popup
        self._popup = None
        if popup is not None:
            try:
                popup.grab_release()
            except tkinter.TclError:
                pass
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except tkinter.TclError:
                pass

        if self._id_configurar is not None and self._toplevel_principal is not None:
            try:
                self._toplevel_principal.unbind("<Configure>", self._id_configurar)
            except tkinter.TclError:
                pass
        self._id_configurar = None
        self._toplevel_principal = None

        try:
            if self.winfo_exists():
                self.focus_set()
        except tkinter.TclError:
            pass

    def destroy(self) -> None:
        """Destrói o seletor, fechando o popup e removendo o trace da variável."""
        self._fechar()
        if self._id_trace is not None:
            try:
                self._variavel.trace_remove("write", self._id_trace)
            except tkinter.TclError:
                pass
            self._id_trace = None
        super().destroy()
