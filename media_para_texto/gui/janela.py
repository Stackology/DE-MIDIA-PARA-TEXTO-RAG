"""
Janela principal da interface gráfica (customtkinter).

Layout conforme o rascunho do projeto:
    - barra superior: botão de menu sanduíche (configurações avançadas) à
      esquerda e seletor do tipo de mídia a baixar (vídeo completo ou apenas
      áudio) à direita;
    - barra de entradas: URL da mídia, idioma (padrão "pt") e o botão de ação
      destacado "Processar Mídia";
    - corpo em duas colunas: "Transcrição Original" (esquerda) e "Tradução
      Direta" (direita — painel reservado: o pipeline local ainda não traduz,
      o painel está pronto para recebê-la quando isso existir).

Todo o processamento pesado roda em um fio separado (gui.trabalhador); como
o tkinter não admite acesso concorrente aos widgets (nem agendamento via
after() de outro fio — o interpretador Tcl levanta "main thread is not in
main loop" fora do mainloop), as atualizações produzidas pelos fios de
trabalho são enfileiradas em _agendar() e drenadas no fio da interface por
um after() periódico (_bombear_fila). Nenhum fio de trabalho toca a janela,
e a janela pode ser fechada no meio do processamento sem propagar erros.
"""

from __future__ import annotations

import queue
import subprocess
import threading
import tkinter
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from media_para_texto.cli.coleta import PASTA_DOWNLOADS
from media_para_texto.download import versao_ytdlp
from media_para_texto.hardware import AmbienteHardware, detectar_ambiente
from media_para_texto.versao import __versao__
from media_para_texto.gui.trabalhador import (
    ErroEntradaInvalida,
    ExecucaoPipeline,
    PASTA_TRANSCRICOES,
    validar_idioma,
)

# Configuração inicial do tema do CustomTkinter (rascunho do projeto).
ctk.set_appearance_mode("System")  # Segue o tema do OS (Dark/Light).
ctk.set_default_color_theme("dark-blue")

# Opções do seletor de tipo de mídia (rascunho do projeto).
TIPO_MIDIA_VIDEO = "Vídeo Completo (MP4)"
TIPO_MIDIA_AUDIO = "Apenas Áudio (MP3)"

# Textos iniciais das caixas do corpo (rascunho do projeto).
TEXTO_AGUARDANDO = "[Aguardando execução...]\nO texto transcrito aparecerá aqui."
TEXTO_TRADUCAO_RESERVADA = (
    "[Aguardando execução...]\n"
    "A tradução direta aparecerá aqui.\n\n"
    "(A tradução ainda não faz parte do pipeline local — este painel está "
    "reservado para a futura integração.)"
)

# Intervalo (ms) entre drenagens da fila de atualizações na interface:
# invisível ao olho humano e suficiente para manter a janela fluida.
INTERVALO_ATUALIZACOES_MS = 50


def _descrever_ambiente(ambiente: AmbienteHardware) -> str:
    """
    Resume o ambiente detectado para exibição no menu avançado.

    Args:
        ambiente (AmbienteHardware): Ambiente detectado por detectar_ambiente().

    Returns:
        str: Resumo legível (motor, dispositivo, modelo e precisão).
    """
    dispositivo = (
        f"GPU (CUDA) — {ambiente.nome_gpu}"
        if ambiente.dispositivo == "cuda"
        else "CPU"
    )
    return (
        f"Motor: {ambiente.motor}\n"
        f"Dispositivo: {dispositivo}\n"
        f"Modelo recomendado: {ambiente.modelo_recomendado}\n"
        f"Precisão de cálculo: {ambiente.tipo_computacao}"
    )


class AppConversorMidia(ctk.CTk):
    """Janela principal do Conversor e Transcritor Local de Mídia."""

    def __init__(self) -> None:
        super().__init__()

        # Configurações da janela principal.
        self.title("Conversor e Transcritor Local de Mídia")
        self.geometry("950x650")
        self.minsize(800, 500)

        # Grid principal (linhas e colunas): a área de texto (linha 2) é a
        # única que expande verticalmente.
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Execução corrente (quando o pipeline está rodando em segundo plano).
        self._execucao: ExecucaoPipeline | None = None

        # ---------------------------------------------------------
        # 1. BARRA SUPERIOR (Menu Sanduíche + Seletor de Mídia)
        # ---------------------------------------------------------
        self.frame_topo = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_topo.grid(row=0, column=0, sticky="ew", padx=20, pady=(15, 5))
        self.frame_topo.grid_columnconfigure(1, weight=1)

        # Botão Menu Sanduíche (☰) para opções avançadas.
        self.btn_menu = ctk.CTkButton(
            self.frame_topo,
            text="☰ Menu",
            width=80,
            fg_color="#333333",
            hover_color="#444444",
            command=self.abrir_menu_avancado,
        )
        self.btn_menu.grid(row=0, column=0, sticky="w")

        # Seletor de Tipo de Mídia (Vídeo Completo vs. Apenas Áudio/MP3).
        self.tipo_midia_var = tkinter.StringVar(value=TIPO_MIDIA_VIDEO)
        self.dropdown_midia = ctk.CTkComboBox(
            self.frame_topo,
            values=[TIPO_MIDIA_VIDEO, TIPO_MIDIA_AUDIO],
            variable=self.tipo_midia_var,
            width=200,
        )
        self.dropdown_midia.grid(row=0, column=2, sticky="e")

        # ---------------------------------------------------------
        # 2. BARRA DE ENTRADA (URL + Idioma + Botão Processar)
        # ---------------------------------------------------------
        self.frame_input = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_input.grid(row=1, column=0, sticky="ew", padx=20, pady=10)
        self.frame_input.grid_columnconfigure(0, weight=1)

        # Campo de URL.
        self.entry_url = ctk.CTkEntry(
            self.frame_input,
            placeholder_text="Cole o link do YouTube, Instagram ou mídia aqui...",
            height=35,
        )
        self.entry_url.grid(row=0, column=0, sticky="ew", padx=(0, 10))

        # Seleção de Idioma (padrão PT).
        self.entry_idioma = ctk.CTkEntry(
            self.frame_input, placeholder_text="Idioma", width=80, height=35
        )
        self.entry_idioma.insert(0, "pt")
        self.entry_idioma.grid(row=0, column=1, padx=(0, 10))

        # Botão de processamento principal.
        self.btn_processar = ctk.CTkButton(
            self.frame_input,
            text="Processar Mídia",
            fg_color="#1f6aa5",
            hover_color="#144870",
            height=35,
            command=self.executar_pipeline,
        )
        self.btn_processar.grid(row=0, column=2)

        # ---------------------------------------------------------
        # 3. CORPO DIVIDIDO (A: Transcrição | B: Tradução)
        # ---------------------------------------------------------
        self.frame_corpo = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_corpo.grid(row=2, column=0, sticky="nsew", padx=20, pady=(5, 20))
        self.frame_corpo.grid_rowconfigure(1, weight=1)
        self.frame_corpo.grid_columnconfigure(0, weight=1)
        self.frame_corpo.grid_columnconfigure(1, weight=1)

        # Títulos das colunas.
        fonte_titulo = ctk.CTkFont(size=15, weight="bold")
        self.lbl_coluna_a = ctk.CTkLabel(
            self.frame_corpo, text="Transcrição Original", font=fonte_titulo
        )
        self.lbl_coluna_a.grid(row=0, column=0, sticky="w", pady=(0, 5))

        self.lbl_coluna_b = ctk.CTkLabel(
            self.frame_corpo, text="Tradução Direta", font=fonte_titulo
        )
        self.lbl_coluna_b.grid(
            row=0, column=1, sticky="w", pady=(0, 5), padx=(10, 0)
        )

        # Caixa de texto A (Transcrição).
        self.txt_transcricao = ctk.CTkTextbox(self.frame_corpo, wrap="word")
        self.txt_transcricao.grid(row=1, column=0, sticky="nsew", padx=(0, 5))
        self.txt_transcricao.insert("0.0", TEXTO_AGUARDANDO)

        # Caixa de texto B (Tradução).
        self.txt_traducao = ctk.CTkTextbox(self.frame_corpo, wrap="word")
        self.txt_traducao.grid(row=1, column=1, sticky="nsew", padx=(5, 0))
        self.txt_traducao.insert("0.0", TEXTO_TRADUCAO_RESERVADA)

        # ---------------------------------------------------------
        # 4. BARRA DE STATUS (rodapé: andamento do processamento)
        # ---------------------------------------------------------
        self.lbl_status = ctk.CTkLabel(
            self,
            text="Pronto.",
            anchor="w",
            justify="left",
            text_color=("gray40", "gray60"),
        )
        self.lbl_status.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 10))

        # Fila thread-safe de atualizações: os fios de trabalho (pipeline,
        # detecção do menu) depositam aqui; a drenagem acontece no fio da
        # interface, agendada logo abaixo.
        self._fila_atualizacoes: queue.Queue[
            tuple[object, tuple[object, ...], dict[str, object]]
        ] = queue.Queue()
        self.after(INTERVALO_ATUALIZACOES_MS, self._bombear_fila)

        # Fechamento educado: pergunta quando há processamento em andamento.
        self.protocol("WM_DELETE_WINDOW", self._ao_fechar)

    # ------------------------------------------------------------------
    # Ponte com o fio de trabalho (threading)
    # ------------------------------------------------------------------

    def _agendar(self, funcao: object, *argumentos: object, **nomeados: object) -> None:
        """
        Enfileira uma atualização de tela para execução no fio da interface.

        O tkinter não é seguro para acesso concorrente: nenhum widget pode
        ser tocado por outro fio — nem sequer via after(), que fora do
        mainloop levanta "main thread is not in main loop". O fio de
        trabalho apenas deposita (funcao, argumentos, nomeados) na fila
        thread-safe; _bombear_fila, agendado por after() no fio da
        interface, executa as chamadas de fato. Assim a janela pode ser
        fechada no meio do processamento sem propagar erros ao fio de
        trabalho (a fila morre junto com o processo).

        Args:
            funcao (object): Callable a executar no fio da interface (ex.:
                método que altera widgets).
            *argumentos (object): Argumentos posicionais repassados à callable.
            **nomeados (object): Argumentos nomeados repassados à callable
                (ex.: o text=... do rotulo.configure do menu avançado).
        """
        self._fila_atualizacoes.put((funcao, argumentos, nomeados))

    def _bombear_fila(self) -> None:
        """
        Drena a fila de atualizações no fio da interface (via after()).

        Executa tudo o que os fios de trabalho enfileiraram desde a última
        drenagem e agenda a próxima: enquanto a janela viver, este é o único
        ponto por onde outros fios chegam aos widgets.
        """
        while True:
            try:
                funcao, argumentos, nomeados = self._fila_atualizacoes.get_nowait()
            except queue.Empty:
                break
            try:
                if funcao and callable(funcao):
                    funcao(*argumentos, **nomeados)
            except tkinter.TclError:
                pass  # Widget destruído entre o agendamento e a execução.
        try:
            self.after(INTERVALO_ATUALIZACOES_MS, self._bombear_fila)
        except tkinter.TclError:
            pass  # Janela destruída: a bomba morre junto.

    def executar_pipeline(self) -> None:
        """
        Coleta as entradas da tela e dispara o pipeline em segundo plano.

        Valida URL e idioma (falha cedo, na própria janela, com alerta) e
        então entrega o trabalho ao ExecucaoPipeline em um fio separado —
        a janela permanece responsiva durante download e transcrição.
        """
        if self._execucao is not None and self._execucao.em_execucao:
            return  # Duplo clique no botão: mantém uma única execução.

        url = self.entry_url.get().strip()
        if not url:
            messagebox.showwarning(
                "URL obrigatória",
                "Cole o link da mídia (YouTube, Instagram etc.) antes de processar.",
            )
            self.entry_url.focus_set()
            return

        try:
            idioma = validar_idioma(self.entry_idioma.get())
        except ErroEntradaInvalida as exc:
            messagebox.showwarning("Idioma inválido", str(exc))
            self.entry_idioma.focus_set()
            return

        so_audio = self.tipo_midia_var.get() == TIPO_MIDIA_AUDIO

        self._definir_em_execucao(True)
        self._definir_status("Iniciando...")

        # Callbacks já marshaled: o fio de trabalho apenas chama funções que
        # agendam a atualização no fio da interface.
        self._execucao = ExecucaoPipeline(
            url=url,
            idioma=idioma,
            so_audio=so_audio,
            ao_progresso=lambda mensagem: self._agendar(self._definir_status, mensagem),
            ao_concluir=lambda texto, caminhos: self._agendar(
                self._ao_concluir, texto, caminhos
            ),
            ao_falhar=lambda mensagem: self._agendar(self._ao_falhar, mensagem),
        )
        self._execucao.iniciar()

    def _ao_concluir(self, texto: str, caminhos: list[Path]) -> None:
        """
        Exibe a transcrição concluída (chamado no fio da interface).

        Args:
            texto (str): Conteúdo dos .md gerados (concatenados).
            caminhos (list[Path]): Caminhos dos arquivos .md gravados.
        """
        self.txt_transcricao.delete("0.0", "end")
        self.txt_transcricao.insert("0.0", texto)
        self.txt_traducao.delete("0.0", "end")
        self.txt_traducao.insert("0.0", TEXTO_TRADUCAO_RESERVADA)
        self._definir_status(
            f"Concluído: {len(caminhos)} transcrição(ões) em '{PASTA_TRANSCRICOES}'."
        )
        self._definir_em_execucao(False)

    def _ao_falhar(self, mensagem: str) -> None:
        """
        Exibe a falha do processamento (chamado no fio da interface).

        Args:
            mensagem (str): Mensagem de erro reportada pelo fio de trabalho.
        """
        self._definir_status("Falha no processamento.")
        self._definir_em_execucao(False)
        messagebox.showerror("Falha no processamento", mensagem)

    def _definir_em_execucao(self, em_execucao: bool) -> None:
        """
        Alterna o botão principal entre habilitado e "em processamento".

        Args:
            em_execucao (bool): True desabilita o botão e muda o texto,
                evitando execuções concorrentes; False restaura o estado.
        """
        self.btn_processar.configure(
            text="Processando..." if em_execucao else "Processar Mídia",
            state="disabled" if em_execucao else "normal",
        )

    def _definir_status(self, mensagem: str) -> None:
        """
        Atualiza a barra de status.

        Args:
            mensagem (str): Mensagem de andamento exibida no rodapé.
        """
        self.lbl_status.configure(text=mensagem)

    def _ao_fechar(self) -> None:
        """Fecha a janela, confirmando quando há processamento em andamento."""
        if self._execucao is not None and self._execucao.em_execucao:
            prosseguir = messagebox.askyesno(
                "Processamento em andamento",
                "A transcrição ainda está rodando em segundo plano.\n"
                "Encerrar o programa mesmo assim?",
            )
            if not prosseguir:
                return
        self.destroy()

    # ------------------------------------------------------------------
    # Menu sanduíche (configurações avançadas)
    # ------------------------------------------------------------------

    def abrir_menu_avancado(self) -> None:
        """Abre o painel do menu sanduíche: ambiente detectado e atalhos.

        As opções finas de hardware/quantização estão reservadas para versões
        futuras (rascunho do projeto); hoje o painel informa o ambiente que o
        programa detectou automaticamente e abre as pastas de trabalho.
        """
        menu = ctk.CTkToplevel(self)
        menu.title("Configurações avançadas")
        menu.geometry("470x400")
        menu.minsize(430, 340)
        menu.transient(self)
        menu.lift()

        ctk.CTkLabel(
            menu,
            text="Configurações avançadas",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(padx=24, pady=(20, 4), anchor="w")

        ctk.CTkLabel(
            menu,
            text=(
                "Opções finas de hardware e quantização chegarão em versões "
                "futuras; por enquanto o programa detecta o melhor ambiente "
                "automaticamente."
            ),
            justify="left",
            wraplength=420,
            text_color=("gray40", "gray60"),
        ).pack(padx=24, pady=(0, 10), anchor="w")

        quadro_info = ctk.CTkFrame(menu)
        quadro_info.pack(padx=24, pady=4, fill="x")
        rotulo_info = ctk.CTkLabel(
            quadro_info, text="Detectando ambiente...", justify="left", anchor="w"
        )
        rotulo_info.pack(padx=12, pady=10, fill="x")

        # A detecção consulta o driver da GPU e o CTranslate2: roda fora do
        # fio da interface para não congelar a janela (nem o painel).
        threading.Thread(
            target=self._preencher_informacoes_ambiente,
            args=(rotulo_info,),
            daemon=True,
        ).start()

        ctk.CTkButton(
            menu,
            text="Abrir pasta de transcrições",
            command=lambda: self._abrir_pasta(PASTA_TRANSCRICOES),
        ).pack(padx=24, pady=(10, 6), fill="x")

        ctk.CTkButton(
            menu,
            text="Abrir pasta de downloads (temp_downloads)",
            fg_color="#333333",
            hover_color="#444444",
            command=lambda: self._abrir_pasta(PASTA_DOWNLOADS),
        ).pack(padx=24, pady=(0, 8), fill="x")

    def _preencher_informacoes_ambiente(self, rotulo: ctk.CTkLabel) -> None:
        """
        Detecta o ambiente em segundo plano e publica o resumo no painel.

        Args:
            rotulo (ctk.CTkLabel): Rótulo do painel a preencher (a atualização
                é agendada de volta ao fio da interface).
        """
        try:
            resumo = _descrever_ambiente(detectar_ambiente())
        except Exception as exc:  # Painel informativo: falha não derruba a GUI.
            resumo = f"Não foi possível detectar o ambiente: {exc}"
        texto = (
            f"Versão do programa: {__versao__}\n"
            f"yt-dlp: {versao_ytdlp() or 'não instalado'}\n\n{resumo}"
        )
        self._agendar(rotulo.configure, text=texto)

    def _abrir_pasta(self, pasta: Path) -> None:
        """
        Abre uma pasta do projeto no gerenciador de arquivos do sistema.

        Args:
            pasta (Path): Pasta a abrir (criada quando não existir).
        """
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            subprocess.Popen(["xdg-open", str(pasta)])
        except OSError:
            # Sem gerenciador integrado disponível: exibe o caminho absoluto.
            messagebox.showinfo("Caminho da pasta", str(pasta.resolve()))
