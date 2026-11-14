"""
Janela principal da interface gráfica em Flet.

Layout migrado do rascunho original:
    - barra superior: botão de menu sanduíche (configurações avançadas),
      atalhos para as pastas de saída, indicador da configuração de hardware e
      seletor do tipo de mídia (vídeo, GIF ou áudio);
    - barra de entradas: URL da mídia, seletor de idioma de destino da
      tradução, botão "Processar Mídia" e uma barra de progresso separada;
    - corpo em duas colunas: "Transcrição Original" e "Tradução Direta". No
      modo GIF, a coluna esquerda exibe o relatório dos arquivos gerados;
    - menu sanduíche: diálogo modal com as abas "Ambiente", "Motor" e "Pastas"
      (gui2.painel).

O pipeline continua sendo o mesmo da CLI: a interface apenas monta as opções,
chama gui2.trabalhador.ExecucaoPipeline em um fio separado e converte os
callbacks em atualizações da página. Nenhum fio de trabalho toca diretamente
nos controles do Flet: as atualizações passam por uma fila thread-safe e são
drenadas no laço de eventos por ``_bombear_fila``.
"""

from __future__ import annotations

import asyncio
import queue
import threading
from pathlib import Path

import flet as ft

from media_para_texto.cli.coleta import PASTA_DOWNLOADS
from media_para_texto.configuracao import ConfiguracaoAvancada
from media_para_texto.download import versao_ytdlp
from media_para_texto.gui2.botoes import criar_botao_pasta
from media_para_texto.gui2.dropdown import criar_dropdown
from media_para_texto.gui2.formatos import (
    FORMATOS,
    FORMATO_PADRAO,
    formato_por_rotulo,
)
from media_para_texto.gui2.idiomas import (
    OPCOES_IDIOMA,
    OPCAO_IDIOMA_PADRAO,
    opcao_por_rotulo,
    texto_painel_traducao,
)
from media_para_texto.gui2.painel import PainelAvancado
from media_para_texto.gui2.pastas import ErroAberturaPasta, abrir_pasta
from media_para_texto.gui2.trabalhador import (
    PASTA_MIDIAS,
    PASTA_TRADUCOES,
    PASTA_TRANSCRICOES,
    ExecucaoPipeline,
    ResultadoExecucao,
)
from media_para_texto.hardware import AmbienteHardware, detectar_ambiente
from media_para_texto.preferencias import (
    carregar_preferencias,
    salvar_preferencias,
)
from media_para_texto.versao import __versao__

#: Texto inicial da caixa de transcrição (mesmo rascunho da GUI original).
TEXTO_AGUARDANDO = "[Aguardando execução...]\nO texto transcrito aparecerá aqui."

#: Intervalo (segundos) entre drenagens da fila de atualizações da interface.
INTERVALO_ATUALIZACOES_S = 0.05

#: Atalhos de pasta exibidos na aba "Pastas" do painel avançado.
PASTAS_MENU: tuple[tuple[str, Path], ...] = (
    ("Abrir Pasta de Transcrições", PASTA_TRANSCRICOES),
    ("Abrir Pasta de Vídeos/Temporários", PASTA_DOWNLOADS),
    ("Abrir Pasta de Traduções", PASTA_TRADUCOES),
)


def _descrever_ambiente(ambiente: AmbienteHardware) -> str:
    """
    Resume o ambiente detectado para exibição no painel avançado.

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


class AppConversorMidia:
    """
    Janela principal do Conversor e Transcritor Local de Mídia em Flet.

    A classe recebe a ``ft.Page`` já criada pelo ``ft.run`` e monta os
    controles nela. O estado de execução, a configuração avançada e o painel de
    preferências são equivalentes aos da GUI anterior; apenas a tecnologia de
    apresentação mudou.
    """

    def __init__(self, pagina: ft.Page) -> None:
        """
        Monta a página principal.

        Args:
            pagina (ft.Page): Página Flet fornecida pelo ``ft.run``.
        """
        self.page = pagina

        # Execução corrente (quando o pipeline está rodando em segundo plano).
        self._execucao: ExecucaoPipeline | None = None
        # Painel de configurações avançadas (motor, dispositivo, precisão...).
        self._painel_avancado: PainelAvancado | None = None
        # Alias do diálogo do painel, mantendo o nome usado pela GUI anterior.
        self._janela_menu: ft.AlertDialog | None = None
        # Configuração de hardware vigente (carregada das preferências).
        self._configuracao: ConfiguracaoAvancada = carregar_preferencias()
        # Fila thread-safe: fios de trabalho depositam; o laço Flet drena.
        self._fila_atualizacoes: queue.Queue[
            tuple[object, tuple[object, ...], dict[str, object]]
        ] = queue.Queue()
        # Referências fortes às tarefas assíncronas (o laço mantém apenas
        # referências fracas e uma tarefa sem dono pode ser coletada).
        self._tarefa_bombear: object | None = None
        self._tarefa_fechamento: object | None = None

        self._configurar_pagina()
        self._montar_layout()
        self._tarefa_bombear = self.page.run_task(self._bombear_fila)

    # ------------------------------------------------------------------
    # Configuração da página e montagem do layout
    # ------------------------------------------------------------------

    def _configurar_pagina(self) -> None:
        """Aplica título, dimensões, tema e fechamento educado à página."""
        self.page.title = "Conversor e Transcritor Local de Mídia"
        self.page.theme_mode = ft.ThemeMode.SYSTEM
        self.page.theme = ft.Theme(color_scheme_seed=ft.Colors.BLUE)
        self.page.dark_theme = ft.Theme(color_scheme_seed=ft.Colors.BLUE)
        self.page.padding = 20
        self.page.window.width = 950
        self.page.window.height = 650
        self.page.window.min_width = 800
        self.page.window.min_height = 500
        # O fechamento é interceptado para confirmar quando há processamento.
        self.page.window.prevent_close = True
        self.page.window.on_event = self._ao_evento_janela

    def _montar_layout(self) -> None:
        """Cria e adiciona a árvore principal de controles à página."""
        topo = self._montar_barra_topo()
        entradas = self._montar_barra_entrada()
        corpo = self._montar_corpo()
        rodape = self._montar_rodape()
        self.page.add(
            ft.Column(
                controls=[topo, entradas, self.area_progresso, corpo, rodape],
                expand=True,
                spacing=10,
            )
        )

    def _montar_barra_topo(self) -> ft.Row:
        """
        Monta a barra superior (menu, pastas, configuração e formato).

        Returns:
            ft.Row: Barra superior pronta para o layout principal.
        """
        self.btn_menu = ft.OutlinedButton(
            "Menu",
            icon=ft.Icons.MENU,
            on_click=lambda _evento: self.abrir_menu_avancado(),
        )
        self.btn_pasta_transcricoes = criar_botao_pasta(
            "Transcrições",
            PASTA_TRANSCRICOES,
            self._abrir_pasta,
            largura=145,
        )
        self.btn_pasta_midias = criar_botao_pasta(
            "Mídias",
            PASTA_MIDIAS,
            self._abrir_pasta,
            largura=105,
        )
        self.lbl_configuracao = ft.Text(
            self._configuracao.resumo_curto(),
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        self.dropdown_midia = criar_dropdown(
            (formato.rotulo for formato in FORMATOS),
            FORMATO_PADRAO.rotulo,
            largura=240,
        )
        # O grupo da esquerda pode quebrar em duas linhas em janelas estreitas;
        # o seletor de mídia permanece alinhado à direita na linha principal.
        grupo_esquerdo = ft.Row(
            controls=[
                self.btn_menu,
                self.btn_pasta_transcricoes,
                self.btn_pasta_midias,
                self.lbl_configuracao,
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            wrap=True,
            spacing=8,
            expand=True,
        )
        return ft.Row(
            controls=[grupo_esquerdo, self.dropdown_midia],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        )

    def _montar_barra_entrada(self) -> ft.Column:
        """
        Monta a barra de URL, idioma, botão de processamento e progresso.

        Returns:
            ft.Column: Coluna com a linha de entradas e a área de progresso.
        """
        self.campo_url = ft.TextField(
            hint_text="Cole o link do YouTube, Instagram ou mídia aqui...",
            expand=True,
            on_submit=lambda _evento: self.executar_pipeline(),
        )
        self.dropdown_idioma = criar_dropdown(
            (opcao.rotulo for opcao in OPCOES_IDIOMA),
            OPCAO_IDIOMA_PADRAO.rotulo,
            self._ao_trocar_idioma,
            largura=210,
        )
        self.btn_processar = ft.FilledButton(
            "Processar Mídia",
            icon=ft.Icons.PLAY_ARROW,
            width=170,
            height=44,
            on_click=lambda _evento: self.executar_pipeline(),
        )
        self.barra_progresso = ft.ProgressBar(
            value=0.0,
            bar_height=18,
            border_radius=6,
            expand=True,
        )
        self.lbl_progresso = ft.Text(
            "0%",
            size=11,
            weight=ft.FontWeight.BOLD,
        )
        self.area_progresso = ft.Row(
            controls=[self.barra_progresso, self.lbl_progresso],
            visible=False,
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        return ft.Column(
            controls=[
                ft.Row(
                    controls=[
                        self.campo_url,
                        self.dropdown_idioma,
                        self.btn_processar,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=8,
                ),
            ],
            spacing=8,
        )

    def _montar_corpo(self) -> ft.Row:
        """
        Monta as duas colunas de resultado (original e tradução).

        Returns:
            ft.Row: Corpo expansível da janela.
        """
        self.txt_transcricao = ft.TextField(
            value=TEXTO_AGUARDANDO,
            multiline=True,
            read_only=True,
            min_lines=8,
            text_size=13,
            content_padding=12,
            expand=True,
        )
        self.txt_traducao = ft.TextField(
            value=texto_painel_traducao(OPCAO_IDIOMA_PADRAO),
            multiline=True,
            read_only=True,
            min_lines=8,
            text_size=13,
            content_padding=12,
            expand=True,
        )
        coluna_original = ft.Column(
            controls=[
                ft.Text(
                    "Transcrição Original",
                    size=15,
                    weight=ft.FontWeight.BOLD,
                ),
                self.txt_transcricao,
            ],
            expand=True,
            spacing=4,
        )
        coluna_traducao = ft.Column(
            controls=[
                ft.Text(
                    "Tradução Direta",
                    size=15,
                    weight=ft.FontWeight.BOLD,
                ),
                self.txt_traducao,
            ],
            expand=True,
            spacing=4,
        )
        return ft.Row(
            controls=[coluna_original, coluna_traducao],
            expand=True,
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

    def _montar_rodape(self) -> ft.Text:
        """
        Monta a barra de status (rodapé).

        Returns:
            ft.Text: Rótulo de status expansível.
        """
        self.lbl_status = ft.Text(
            "Pronto.",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        return self.lbl_status

    # ------------------------------------------------------------------
    # Ponte com o fio de trabalho (threading)
    # ------------------------------------------------------------------

    def _agendar(
        self, funcao: object, *argumentos: object, **nomeados: object
    ) -> None:
        """
        Enfileira uma atualização de tela para execução no laço do Flet.

        Args:
            funcao (object): Callable a executar no fio da interface.
            *argumentos (object): Argumentos posicionais repassados à callable.
            **nomeados (object): Argumentos nomeados repassados à callable.
        """
        self._fila_atualizacoes.put((funcao, argumentos, nomeados))

    async def _bombear_fila(self) -> None:
        """
        Drena a fila de atualizações no laço de eventos do Flet.

        Executa tudo o que os fios de trabalho enfileiraram desde a última
        drenagem e publica as mudanças na página. O laço é cancelado junto com
        a sessão Flet quando a janela é fechada.
        """
        while True:
            await asyncio.sleep(INTERVALO_ATUALIZACOES_S)
            atualizou = False
            while True:
                try:
                    funcao, argumentos, nomeados = (
                        self._fila_atualizacoes.get_nowait()
                    )
                except queue.Empty:
                    break
                try:
                    if funcao and callable(funcao):
                        funcao(*argumentos, **nomeados)
                except Exception:
                    # Blindagem: um callback com problema não pode parar a
                    # bomba nem congelar as demais atualizações da interface.
                    pass
                atualizou = True
            if atualizou:
                try:
                    self.page.update()
                except Exception:
                    # Sessão encerrada entre a drenagem e a publicação.
                    pass

    def executar_pipeline(self) -> None:
        """
        Coleta as entradas da tela e dispara o pipeline em segundo plano.

        Valida URL e opções (falha cedo, com alerta) e então entrega o trabalho
        ao ExecucaoPipeline em um fio separado — a janela permanece responsiva
        e o botão dá lugar à barra de progresso durante download e transcrição.
        """
        if self._execucao is not None and self._execucao.em_execucao:
            return  # Duplo clique: mantém uma única execução.

        url = (self.campo_url.value or "").strip()
        if not url:
            self._mostrar_alerta(
                "URL obrigatória",
                "Cole o link da mídia (YouTube, Instagram etc.) antes de "
                "processar.",
            )
            return

        # Seletores são menus fechados; a validação defensiva cobre qualquer
        # valor inesperado sem deixar a janela em estado inconsistente.
        try:
            formato = formato_por_rotulo(str(self.dropdown_midia.value))
            opcao_idioma = opcao_por_rotulo(str(self.dropdown_idioma.value))
        except ValueError as exc:
            self._mostrar_alerta("Seleção inválida", str(exc))
            return

        self._definir_em_execucao(True)
        self._definir_status("Iniciando...")

        # Callbacks já marshaled: o fio de trabalho apenas chama funções que
        # enfileiram a atualização para o laço do Flet. A transcrição original
        # é sempre detectada automaticamente; o seletor define o destino da
        # tradução (segunda passagem) — "Automático" não traduz.
        self._execucao = ExecucaoPipeline(
            url=url,
            idioma=None,
            idioma_traducao=opcao_idioma.destino,
            formato=formato,
            configuracao=self._configuracao,
            ao_progresso=lambda mensagem: self._agendar(
                self._definir_status, mensagem
            ),
            ao_avanco=lambda fracao, mensagem: self._agendar(
                self._atualizar_progresso, fracao, mensagem
            ),
            ao_concluir=lambda resultado: self._agendar(
                self._ao_concluir, resultado
            ),
            ao_falhar=lambda mensagem: self._agendar(
                self._ao_falhar, mensagem
            ),
        )
        self._execucao.iniciar()
        self.page.update()

    def _ao_concluir(self, resultado: ResultadoExecucao) -> None:
        """
        Exibe o resultado da execução (chamado no laço da interface).

        Args:
            resultado (ResultadoExecucao): Textos e caminhos gerados pelo
                trabalhador.
        """
        self.txt_transcricao.value = resultado.texto_original

        if resultado.texto_traducao is not None:
            self.txt_traducao.value = resultado.texto_traducao
        elif resultado.caminhos_midias:
            self.txt_traducao.value = (
                "Modo GIF: conversão concluída.\n\n"
                "Nenhuma transcrição ou tradução foi gerada."
            )
        else:
            self.txt_traducao.value = self._texto_painel_traducao_atual(
                nota=resultado.aviso_traducao, aguardando=False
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

    def _ao_trocar_idioma(self, _evento: object | None = None) -> None:
        """
        Atualiza o painel de tradução quando o usuário altera a seleção.

        Args:
            _evento (object | None): Evento do seletor (ignorado).
        """
        if self._execucao is not None and self._execucao.em_execucao:
            return
        conteudo = (self.txt_traducao.value or "").strip()
        if not conteudo or "[Aguardando execução...]" in conteudo:
            self.txt_traducao.value = self._texto_painel_traducao_atual(
                aguardando=True
            )
            self.page.update()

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
            opcao = opcao_por_rotulo(str(self.dropdown_idioma.value))
        except ValueError:
            return texto_painel_traducao(
                OPCAO_IDIOMA_PADRAO, nota=nota, aguardando=aguardando
            )
        return texto_painel_traducao(opcao, nota=nota, aguardando=aguardando)

    def _ao_falhar(self, mensagem: str) -> None:
        """
        Exibe a falha do processamento (chamado no laço da interface).

        Args:
            mensagem (str): Mensagem de erro reportada pelo fio de trabalho.
        """
        self._definir_status("Falha no processamento.")
        self._definir_em_execucao(False)
        self._mostrar_alerta(
            "Falha no processamento",
            mensagem,
            erro=True,
        )

    def _definir_em_execucao(self, em_execucao: bool) -> None:
        """
        Alterna o estado de processamento da interface.

        Args:
            em_execucao (bool): True exibe a barra e desabilita os controles;
                False oculta a barra e reabilita o botão e as entradas.
        """
        if em_execucao:
            self.btn_processar.disabled = True
            self.area_progresso.visible = True
            self._atualizar_progresso(0.0, "Iniciando...")
        else:
            self.area_progresso.visible = False
            self.barra_progresso.value = 0.0
            self.lbl_progresso.value = "0%"
            self.btn_processar.disabled = False
        self._definir_controles_ativos(not em_execucao)

    def _definir_controles_ativos(self, ativo: bool) -> None:
        """
        Habilita ou bloqueia os campos de entrada e os seletores.

        Args:
            ativo (bool): True restaura a edição; False bloqueia durante a
                execução.
        """
        self.campo_url.disabled = not ativo
        self.dropdown_midia.disabled = not ativo
        self.dropdown_idioma.disabled = not ativo

    def _atualizar_progresso(self, fracao: float, mensagem: str) -> None:
        """
        Atualiza a barra de progresso e o rodapé.

        Args:
            fracao (float): Fração concluída do pipeline (0 a 1).
            mensagem (str): Etapa corrente exibida na barra de status.
        """
        valor = min(max(fracao, 0.0), 1.0)
        self.barra_progresso.value = valor
        self.lbl_progresso.value = f"{int(round(valor * 100))}%"
        self._definir_status(mensagem)

    def _definir_status(self, mensagem: str) -> None:
        """
        Atualiza a barra de status.

        Args:
            mensagem (str): Mensagem de andamento exibida no rodapé.
        """
        self.lbl_status.value = mensagem

    def _mostrar_alerta(
        self, titulo: str, mensagem: str, *, erro: bool = False
    ) -> None:
        """
        Exibe um alerta modal simples.

        Args:
            titulo (str): Título do alerta.
            mensagem (str): Texto explicativo.
            erro (bool): True usa o ícone de erro; False usa informação.
        """
        dialogo = ft.AlertDialog(
            modal=True,
            icon=ft.Icons.ERROR if erro else ft.Icons.INFO,
            title=ft.Text(titulo),
            content=ft.Text(mensagem, selectable=True),
            actions=[
                ft.TextButton(
                    "OK",
                    on_click=lambda _evento: self.page.pop_dialog(),
                )
            ],
        )
        self.page.show_dialog(dialogo)

    # ------------------------------------------------------------------
    # Fechamento da janela
    # ------------------------------------------------------------------

    def _ao_evento_janela(self, evento: ft.WindowEvent) -> None:
        """
        Intercepta o pedido de fechamento nativo da janela.

        Args:
            evento (ft.WindowEvent): Evento emitido pela janela.
        """
        if evento.type != ft.WindowEventType.CLOSE:
            return
        if self._execucao is not None and self._execucao.em_execucao:
            self._pedir_confirmacao_de_fechamento()
            return
        self._tarefa_fechamento = self.page.run_task(self._encerrar_janela)

    def _pedir_confirmacao_de_fechamento(self) -> None:
        """Exibe o diálogo de confirmação quando há processamento em curso."""

        def encerrar(_evento: object) -> None:
            self.page.pop_dialog()
            self._tarefa_fechamento = self.page.run_task(self._encerrar_janela)

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text("Processamento em andamento"),
            content=ft.Text(
                "A transcrição ainda está rodando em segundo plano.\n"
                "Encerrar o programa mesmo assim?"
            ),
            actions=[
                ft.TextButton(
                    "Cancelar",
                    on_click=lambda _evento: self.page.pop_dialog(),
                ),
                ft.FilledButton("Encerrar", on_click=encerrar),
            ],
        )
        self.page.show_dialog(dialogo)

    async def _encerrar_janela(self) -> None:
        """Libera a interceptação e destrói a janela do aplicativo."""
        self.page.window.prevent_close = False
        await self.page.window.destroy()

    # ------------------------------------------------------------------
    # Menu sanduíche (configurações avançadas)
    # ------------------------------------------------------------------

    def abrir_menu_avancado(self) -> None:
        """
        Abre (ou traz para frente) o painel de configurações avançadas.

        O painel (gui2.painel) tem três abas: "Ambiente", "Motor" e "Pastas".
        As escolhas são aplicadas à próxima execução e persistidas em disco.
        """
        if self._painel_avancado is not None:
            self._painel_avancado.abrir()
            return

        painel = PainelAvancado(
            self.page,
            configuracao=self._configuracao,
            ao_mudar=self._ao_mudar_configuracao,
            ao_detectar=self._detectar_ambiente_painel,
            ao_abrir_pasta=self._abrir_pasta,
            pastas=PASTAS_MENU,
            versao=__versao__,
        )
        self._painel_avancado = painel
        self._janela_menu = painel.dialogo
        painel.abrir()
        self._detectar_ambiente_painel()

    def _ao_mudar_configuracao(self, configuracao: ConfiguracaoAvancada) -> None:
        """
        Aplica a configuração escolhida no painel (memória, tela e disco).

        Args:
            configuracao (ConfiguracaoAvancada): Configuração escolhida.
        """
        self._configuracao = configuracao
        self.lbl_configuracao.value = configuracao.resumo_curto()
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
        self.page.update()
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
                agendada de volta ao laço da interface).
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

        Args:
            pasta (Path): Pasta a abrir (criada automaticamente se não existir).
        """
        try:
            abrir_pasta(pasta)
        except ErroAberturaPasta as exc:
            self._mostrar_alerta("Caminho da pasta", str(exc))


def main(pagina: ft.Page) -> None:
    """
    Ponto de entrada do aplicativo Flet.

    Args:
        pagina (ft.Page): Página criada pelo ``ft.run``.
    """
    AppConversorMidia(pagina)
