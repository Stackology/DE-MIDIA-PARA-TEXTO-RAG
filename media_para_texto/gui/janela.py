"""
Janela principal da interface gráfica (customtkinter).

Layout conforme o rascunho do projeto:
    - barra superior: botão de menu sanduíche (configurações avançadas) e
      atalhos para as pastas de saída à esquerda, e seletor do tipo de mídia
      (vídeo em MP4/MKV/WEBM/MOV, GIF animado para WhatsApp ou apenas áudio
      em MP3/WAV/M4A/OPUS/FLAC) à direita;
    - barra de entradas: URL da mídia, seletor de idioma de destino da
      tradução (apenas idiomas puros: a transcrição original detecta o
      idioma do áudio automaticamente), botão "Processar Mídia" e uma barra
      de progresso separada com percentual que surge durante o processamento;
    - corpo em duas colunas: "Transcrição Original" (esquerda, sempre no
      idioma detectado) e "Tradução Direta" (direita, no idioma de destino
      escolhido no seletor). No modo "GIF Animado", o corpo exibe o relatório
      dos .gif gerados em 'midias' (não há transcrição nem tradução);
    - menu sanduíche: painel de configurações avançadas (gui.painel) com abas
      "Ambiente", "Motor" e "Pastas" — a aba "Motor" permite escolher
      dispositivo, precisão de cálculo e modelo do motor, e a escolha vale
      para as execuções seguintes (é repassada ao backend como OpcoesMotor).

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
import threading
import tkinter
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from media_para_texto.cli.coleta import PASTA_DOWNLOADS
from media_para_texto.configuracao import ConfiguracaoAvancada
from media_para_texto.core.recursos import caminho_recurso
from media_para_texto.download import versao_ytdlp
from media_para_texto.hardware import AmbienteHardware, detectar_ambiente
from media_para_texto.preferencias import (
    carregar_preferencias,
    salvar_preferencias,
)
from media_para_texto.versao import __versao__
from media_para_texto.gui.botoes import criar_botoo_pasta
from media_para_texto.gui.dropdown import SeletorOpcoes
from media_para_texto.gui.formatos import (
    FORMATOS,
    FORMATO_PADRAO,
    formato_por_rotulo,
)
from media_para_texto.gui.idiomas import (
    OPCOES_IDIOMA,
    OPCAO_IDIOMA_PADRAO,
    opcao_por_rotulo,
    texto_painel_traducao,
)
from media_para_texto.gui.painel import PainelAvancado
from media_para_texto.gui.pastas import ErroAberturaPasta, abrir_pasta
from media_para_texto.gui.trabalhador import (
    PASTA_MIDIAS,
    PASTA_TRADUCOES,
    PASTA_TRANSCRICOES,
    ExecucaoPipeline,
    ResultadoExecucao,
)

# Configuração inicial do tema do CustomTkinter (rascunho do projeto).
ctk.set_appearance_mode("System")  # Segue o tema do OS (Dark/Light).
ctk.set_default_color_theme("dark-blue")

# Texto inicial da caixa de transcrição (rascunho do projeto).
TEXTO_AGUARDANDO = "[Aguardando execução...]\nO texto transcrito aparecerá aqui."

# Intervalo (ms) entre drenagens da fila de atualizações na interface:
# invisível ao olho humano e suficiente para manter a janela fluida.
INTERVALO_ATUALIZACOES_MS = 50

#: Atalhos de pasta exibidos na aba "Pastas" do painel avançado.
PASTAS_MENU: tuple[tuple[str, Path], ...] = (
    ("Abrir Pasta de Transcrições", PASTA_TRANSCRICOES),
    ("Abrir Pasta de Vídeos/Temporários", PASTA_DOWNLOADS),
    ("Abrir Pasta de Traduções", PASTA_TRADUCOES),
)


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

    def _aplicar_icone(self) -> None:
        """
        Aplica o ícone do aplicativo quando o recurso está disponível.

        O ícone é opcional: em ambientes sem Tk gráfico ou quando o asset não
        foi empacotado, a janela continua abrindo normalmente. A referência ao
        ``PhotoImage`` é mantida na instância para o Tk não descartá-la.
        """
        try:
            icone = caminho_recurso("assets", "media-para-texto.png")
            if not icone.is_file():
                return
            self._icone = tkinter.PhotoImage(file=str(icone))
            self.iconphoto(True, self._icone)
        except (tkinter.TclError, OSError):
            # Ícone é cosmético: nunca impede o uso da interface.
            return

    def __init__(self) -> None:
        super().__init__()

        # Configurações da janela principal.
        self.title("Conversor e Transcritor Local de Mídia")
        self.geometry("950x650")
        self.minsize(800, 500)
        self._aplicar_icone()

        # Grid principal (linhas e colunas): a área de texto (linha 2) é a
        # única que expande verticalmente.
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Execução corrente (quando o pipeline está rodando em segundo plano).
        self._execucao: ExecucaoPipeline | None = None
        # Janela secundária do menu de configurações/sanduíche (se aberta).
        self._janela_menu: ctk.CTkToplevel | None = None
        # Painel de configurações avançadas (motor, dispositivo, precisão...).
        self._painel_avancado: PainelAvancado | None = None
        # Configuração de hardware vigente (carregada das preferências).
        self._configuracao: ConfiguracaoAvancada = carregar_preferencias()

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

        # Atalhos de acesso rápido às pastas de saída: transcrições e mídias
        # (GIFs). Todos passam pelo mesmo construtor, que delega a abertura ao
        # utilitário gui.pastas (comando nativo da plataforma, sem bloquear).
        self.frame_atalhos = ctk.CTkFrame(self.frame_topo, fg_color="transparent")
        self.frame_atalhos.grid(row=0, column=1, sticky="w", padx=(10, 10))
        self.btn_pasta_transcricoes = criar_botoo_pasta(
            self.frame_atalhos,
            "📁 Transcrições",
            PASTA_TRANSCRICOES,
            self._abrir_pasta,
            largura=125,
        )
        self.btn_pasta_transcricoes.grid(row=0, column=0)
        self.btn_pasta_midias = criar_botoo_pasta(
            self.frame_atalhos,
            "📁 Mídias",
            PASTA_MIDIAS,
            self._abrir_pasta,
            largura=100,
        )
        self.btn_pasta_midias.grid(row=0, column=1, padx=(6, 0))

        # Indicador da configuração de hardware vigente (alterada no painel
        # sanduíche): mostra, em resumo, o que será usado na próxima execução.
        self.lbl_configuracao = ctk.CTkLabel(
            self.frame_atalhos,
            text=self._configuracao.resumo_curto(),
            text_color=("gray40", "gray60"),
        )
        self.lbl_configuracao.grid(row=0, column=2, padx=(14, 0))

        # Seletor de Tipo de Mídia (vídeo completo, GIF animado ou apenas
        # áudio, em vários formatos: MP4/MKV/WEBM/MOV, GIF e MP3/WAV/M4A/
        # OPUS/FLAC).
        self.tipo_midia_var = tkinter.StringVar(value=FORMATO_PADRAO.rotulo)
        self.dropdown_midia = SeletorOpcoes(
            self.frame_topo,
            values=[formato.rotulo for formato in FORMATOS],
            variable=self.tipo_midia_var,
            width=220,
            height=28,
            state="readonly",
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

        # Seletor de Idioma de Destino da Tradução (menu fechado com idiomas
        # puros: o idioma da mídia original é detectado automaticamente).
        self.idioma_var = tkinter.StringVar(value=OPCAO_IDIOMA_PADRAO.rotulo)
        self.combo_idioma = SeletorOpcoes(
            self.frame_input,
            values=[opcao.rotulo for opcao in OPCOES_IDIOMA],
            variable=self.idioma_var,
            width=210,
            height=35,
            state="readonly",
            command=self._ao_trocar_idioma,
        )
        self.combo_idioma.grid(row=0, column=1, padx=(0, 10))

        # Botão de processamento principal (somente botão, separado da
        # barra de progresso; permanece visível durante toda a execução).
        self.btn_processar = ctk.CTkButton(
            self.frame_input,
            text="Processar Mídia",
            fg_color="#1f6aa5",
            hover_color="#144870",
            width=150,
            height=35,
            command=self.executar_pipeline,
        )
        self.btn_processar.grid(row=0, column=2)

        # Barra de progresso separada do botão: aparece durante o processamento
        # na linha 1 do frame de entrada, ocupando toda a largura. Começa oculta.
        self.barra_progresso = ctk.CTkProgressBar(
            self.frame_input, height=18, corner_radius=6
        )
        self.barra_progresso.set(0.0)
        self.lbl_progresso = ctk.CTkLabel(
            self.barra_progresso,
            text="0%",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=("black", "white"),
            fg_color="transparent",
        )
        self.lbl_progresso.place(relx=0.5, rely=0.5, anchor="center")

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
        self.txt_traducao.insert(
            "0.0", texto_painel_traducao(OPCAO_IDIOMA_PADRAO)
        )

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
            except Exception:
                # Blindagem contra erros inesperados em callbacks agendados:
                # garante que a bomba continue ativa e não congele a interface.
                pass
        try:
            self.after(INTERVALO_ATUALIZACOES_MS, self._bombear_fila)
        except tkinter.TclError:
            pass  # Janela destruída: a bomba morre junto.

    def executar_pipeline(self) -> None:
        """
        Coleta as entradas da tela e dispara o pipeline em segundo plano.

        Valida URL e as opções dos seletores (falha cedo, na própria janela,
        com alerta) e então entrega o trabalho ao ExecucaoPipeline em um fio
        separado — a janela permanece responsiva e o botão dá lugar à barra
        de progresso durante download e transcrição.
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

        # Seletores são menus fechados; a validação defensiva cobre qualquer
        # valor inesperado sem deixar a janela em estado inconsistente.
        try:
            formato = formato_por_rotulo(self.tipo_midia_var.get())
            opcao_idioma = opcao_por_rotulo(self.idioma_var.get())
        except ValueError as exc:
            messagebox.showwarning("Seleção inválida", str(exc))
            return

        self._definir_em_execucao(True)
        self._definir_status("Iniciando...")

        # Callbacks já marshaled: o fio de trabalho apenas chama funções que
        # agendam a atualização no fio da interface. A transcrição original é
        # sempre detectada automaticamente; o seletor define o destino da
        # tradução (segunda passagem) — "Automático" não traduz.
        self._execucao = ExecucaoPipeline(
            url=url,
            idioma=None,
            idioma_traducao=opcao_idioma.destino,
            formato=formato,
            configuracao=self._configuracao,
            ao_progresso=lambda mensagem: self._agendar(self._definir_status, mensagem),
            ao_avanco=lambda fracao, mensagem: self._agendar(
                self._atualizar_progresso, fracao, mensagem
            ),
            ao_concluir=lambda resultado: self._agendar(
                self._ao_concluir, resultado
            ),
            ao_falhar=lambda mensagem: self._agendar(self._ao_falhar, mensagem),
        )
        self._execucao.iniciar()

    def _ao_concluir(self, resultado: ResultadoExecucao) -> None:
        """
        Exibe o resultado da execução (chamado no fio da interface).

        No fluxo de transcrição, preenche a caixa esquerda com o original e a
        direita com a tradução (ou o aviso de indisponibilidade). No modo GIF,
        a caixa esquerda mostra o relatório dos arquivos gerados e a direita
        explica que não houve transcrição/tradução.

        Args:
            resultado (ResultadoExecucao): Textos e caminhos gerados pelo
                trabalhador.
        """
        self.txt_transcricao.delete("0.0", "end")
        self.txt_transcricao.insert("0.0", resultado.texto_original)

        self.txt_traducao.delete("0.0", "end")
        if resultado.texto_traducao is not None:
            self.txt_traducao.insert("0.0", resultado.texto_traducao)
        elif resultado.caminhos_midias:
            self.txt_traducao.insert(
                "0.0",
                "Modo GIF: conversão concluída.\n\n"
                "Nenhuma transcrição ou tradução foi gerada.",
            )
        else:
            self.txt_traducao.insert(
                "0.0",
                self._texto_painel_traducao_atual(
                    nota=resultado.aviso_traducao, aguardando=False
                ),
            )

        if resultado.caminhos_midias:
            self._definir_status(
                f"Concluído: {len(resultado.caminhos_midias)} GIF(s) em "
                f"'{PASTA_MIDIAS}'."
            )
        else:
            resumo = (
                f"{len(resultado.caminhos_originais)} transcrição(ões) em "
                f"'{PASTA_TRANSCRICOES}'"
            )
            if resultado.caminhos_traducao:
                resumo += (
                    f" e {len(resultado.caminhos_traducao)} tradução(ões) em "
                    f"'{PASTA_TRADUCOES}'"
                )
            self._definir_status(f"Concluído: {resumo}.")
        self._definir_em_execucao(False)

    def _ao_trocar_idioma(self, _escolha: str | None = None) -> None:
        """
        Atualiza o painel de tradução quando o usuário altera a seleção.

        Se ainda estiver no estado de espera (sem transcrição concluída),
        o texto de espera é atualizado para exibir o novo idioma de destino.
        """
        if self._execucao is not None and self._execucao.em_execucao:
            return
        conteudo = self.txt_traducao.get("0.0", "end").strip()
        if not conteudo or "[Aguardando execução...]" in conteudo:
            self.txt_traducao.delete("0.0", "end")
            self.txt_traducao.insert(
                "0.0", self._texto_painel_traducao_atual(aguardando=True)
            )

    def _texto_painel_traducao_atual(
        self, nota: str | None = None, aguardando: bool = True
    ) -> str:
        """
        Monta o texto do painel de tradução para a opção selecionada.

        Args:
            nota (str | None): Aviso adicional a exibir no painel.
            aguardando (bool): True antes da execução; False após concluir.

        Returns:
            str: Aviso do painel (com o destino escolhido).
        """
        try:
            opcao = opcao_por_rotulo(self.idioma_var.get())
        except ValueError:
            return texto_painel_traducao(
                OPCAO_IDIOMA_PADRAO, nota=nota, aguardando=aguardando
            )
        return texto_painel_traducao(opcao, nota=nota, aguardando=aguardando)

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
        Alterna o estado de processamento da interface.

        O botão de processamento é mantido como botão independente (apenas
        desabilitado durante a execução). A barra de progresso aparece em uma
        linha própria durante o processamento e é ocultada ao término.

        Args:
            em_execucao (bool): True exibe a barra e desabilita os controles;
                False oculta a barra e reabilita o botão e as entradas.
        """
        if em_execucao:
            self.btn_processar.configure(state="disabled")
            self.barra_progresso.grid(
                row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0)
            )
            self._atualizar_progresso(0.0, "Iniciando...")
        else:
            self.barra_progresso.grid_remove()
            self.barra_progresso.set(0.0)
            self.lbl_progresso.configure(text="0%")
            self.btn_processar.configure(state="normal")
        self._definir_controles_ativos(not em_execucao)

    def _definir_controles_ativos(self, ativo: bool) -> None:
        """
        Habilita ou bloqueia os campos de entrada e os seletores.

        Args:
            ativo (bool): True restaura a edição; False bloqueia durante a
                execução (os seletores voltam ao modo somente-leitura).
        """
        estado_campo = "normal" if ativo else "disabled"
        estado_seletor = "readonly" if ativo else "disabled"
        self.entry_url.configure(state=estado_campo)
        self.dropdown_midia.configure(state=estado_seletor)
        self.combo_idioma.configure(state=estado_seletor)

    def _atualizar_progresso(self, fracao: float, mensagem: str) -> None:
        """
        Atualiza a barra de progresso e o rodapé (no fio da interface).

        Args:
            fracao (float): Fração concluída do pipeline (0 a 1).
            mensagem (str): Etapa corrente exibida na barra de status.
        """
        valor = min(max(fracao, 0.0), 1.0)
        self.barra_progresso.set(valor)
        self.lbl_progresso.configure(text=f"{int(round(valor * 100))}%")
        self._definir_status(mensagem)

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
        if self._painel_avancado is not None:
            self._painel_avancado.destruir()
            self._painel_avancado = None
        elif self._janela_menu is not None and self._janela_menu.winfo_exists():
            try:
                self._janela_menu.destroy()
            except Exception:
                pass
        self.destroy()

    # ------------------------------------------------------------------
    # Menu sanduíche (configurações avançadas)
    # ------------------------------------------------------------------

    def abrir_menu_avancado(self) -> None:
        """
        Abre (ou foca) o painel de configurações avançadas.

        O painel (gui.painel) tem três abas: "Ambiente" (hardware detectado),
        "Motor" (seletores de motor, dispositivo, precisão, modelo e núcleos
        da CPU) e "Pastas" (atalhos para as pastas de saída). As escolhas são
        aplicadas à próxima execução e persistidas em disco.

        Se o painel já estiver aberto, apenas o traz para o primeiro plano.
        """
        if (
            self._painel_avancado is not None
            and self._painel_avancado.janela.winfo_exists()
        ):
            self._painel_avancado.janela.lift()
            self._painel_avancado.janela.focus_set()
            return

        painel = PainelAvancado(
            self,
            configuracao=self._configuracao,
            ao_mudar=self._ao_mudar_configuracao,
            ao_detectar=self._detectar_ambiente_painel,
            ao_abrir_pasta=self._abrir_pasta,
            pastas=PASTAS_MENU,
            versao=__versao__,
        )
        self._painel_avancado = painel
        self._janela_menu = painel.janela
        self._detectar_ambiente_painel()

    def _ao_mudar_configuracao(self, configuracao: ConfiguracaoAvancada) -> None:
        """
        Aplica a configuração escolhida no painel (memória, tela e disco).

        A gravação em disco acontece em um fio próprio: a interface nunca
        espera por entrada/saída de disco.

        Args:
            configuracao (ConfiguracaoAvancada): Configuração escolhida.
        """
        self._configuracao = configuracao
        self.lbl_configuracao.configure(text=configuracao.resumo_curto())
        threading.Thread(
            target=salvar_preferencias,
            args=(configuracao,),
            daemon=True,
        ).start()

    def _detectar_ambiente_painel(self) -> None:
        """Dispara a detecção de hardware (em segundo plano) para o painel."""
        painel = self._painel_avancado
        if painel is None:
            return
        painel.atualizar_ambiente("Detectando ambiente...")
        threading.Thread(
            target=self._preencher_informacoes_ambiente,
            args=(painel,),
            daemon=True,
        ).start()

    def _preencher_informacoes_ambiente(self, painel: PainelAvancado) -> None:
        """
        Detecta o ambiente em segundo plano e publica o resumo no painel.

        Args:
            painel (PainelAvancado): Painel a preencher (a atualização é
                agendada de volta ao fio da interface).
        """
        try:
            ambiente = detectar_ambiente()
            resumo = _descrever_ambiente(ambiente)
        except Exception as exc:  # Painel informativo: falha não derruba a GUI.
            ambiente = None
            resumo = f"Não foi possível detectar o ambiente: {exc}"
        texto = (
            f"Versão do programa: {__versao__}\n"
            f"yt-dlp: {versao_ytdlp() or 'não instalado'}\n\n{resumo}\n\n"
            f"Configuração vigente: {self._configuracao.resumo(ambiente)}"
        )
        self._agendar(painel.atualizar_ambiente, texto)

    def _abrir_pasta(self, pasta: Path) -> None:
        """
        Abre uma pasta de saída no gerenciador de arquivos nativo.

        A lógica multiplataforma vive em gui.pastas (os.startfile no Windows,
        "open" no macOS e "xdg-open" no Linux). Se a abertura falhar, exibe o
        caminho absoluto em um diálogo para o usuário localizar a pasta.

        Args:
            pasta (Path): Pasta a abrir (criada automaticamente se não existir).
        """
        try:
            abrir_pasta(pasta)
        except ErroAberturaPasta as exc:
            messagebox.showinfo("Caminho da pasta", str(exc))
