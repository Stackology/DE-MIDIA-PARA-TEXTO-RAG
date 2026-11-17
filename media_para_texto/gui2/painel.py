"""
Painel de configurações avançadas da interface gráfica em Flet.

O painel é exibido em um ``AlertDialog`` modal com três abas:
    - **Ambiente**: hardware detectado (GPU/CPU, VRAM, núcleos) e botão para
      repetir a detecção (a varredura roda em um fio separado);
    - **Motor**: seletores de motor, dispositivo, precisão de cálculo, modelo
      e núcleos da CPU;
    - **Pastas**: atalhos para as pastas de saída.

Como na GUI anterior, o painel não conhece o backend: apenas publica as
escolhas (via ``ao_mudar``) e exibe o comando de terminal equivalente. A janela
principal continua dona do estado, da persistência e do uso no pipeline.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import flet as ft

from media_para_texto.configuracao import (
    OPCION_DISPOSITIVO_PADRAO,
    OPCION_MODELO_PADRAO,
    OPCION_MOTOR_PADRAO,
    OPCION_PRECISAO_PADRAO,
    OPCIONES_DISPOSITIVO,
    OPCIONES_MODELO,
    OPCIONES_MOTOR,
    OPCIONES_PRECISAO,
    ConfiguracaoAvancada,
    configuracao_de_rotulos,
)
from media_para_texto.gui2.botoes import criar_botao_pasta
from media_para_texto.gui2.dropdown import criar_dropdown

#: Nomes das abas do painel (na ordem em que aparecem).
ABA_AMBIENTE = "Ambiente"
ABA_MOTOR = "Motor"
ABA_PASTAS = "Pastas"

#: Índice de cada aba em ``Tabs.selected_index``.
_INDICE_ABA = {ABA_AMBIENTE: 0, ABA_MOTOR: 1, ABA_PASTAS: 2}


class PainelAvancado:
    """
    Painel interativo de configurações avançadas.

    Monta o diálogo com as abas e os seletores. Toda alteração dispara o
    callback ``ao_mudar`` com a nova configuração — a janela principal é a
    dona do estado (memória, persistência e uso no pipeline).

    Atributos:
        dialogo (ft.AlertDialog): Diálogo que contém o painel.
        seletor_motor (ft.Dropdown): Seletor de motor de transcrição.
        seletor_dispositivo (ft.Dropdown): Seletor de dispositivo.
        seletor_precisao (ft.Dropdown): Seletor de precisão de cálculo.
        seletor_modelo (ft.Dropdown): Seletor de tamanho do modelo.
        entrada_threads (ft.TextField): Campo de núcleos da CPU (vazio = auto).
        rotulo_ambiente (ft.Text): Resumo do hardware detectado.
        rotulo_comando (ft.Text): Comando de terminal equivalente.
    """

    def __init__(
        self,
        pagina: ft.Page,
        configuracao: ConfiguracaoAvancada,
        ao_mudar: Callable[[ConfiguracaoAvancada], None],
        ao_detectar: Callable[[], None],
        ao_abrir_pasta: Callable[[Path], None],
        pastas: tuple[tuple[str, Path], ...] = (),
        versao: str = "",
    ) -> None:
        """
        Constrói o painel (diálogo, abas e controles).

        Args:
            pagina (ft.Page): Página Flet que hospeda o diálogo.
            configuracao (ConfiguracaoAvancada): Configuração inicial.
            ao_mudar (Callable[[ConfiguracaoAvancada], None]): Callback das
                alterações feitas pelo usuário.
            ao_detectar (Callable[[], None]): Callback para repetir a detecção
                de hardware (executada em segundo plano pela janela).
            ao_abrir_pasta (Callable[[Path], None]): Callback dos atalhos de
                pasta.
            pastas (tuple[tuple[str, Path], ...]): Atalhos exibidos na aba
                "Pastas", no formato (rótulo, pasta).
            versao (str): Versão do programa exibida no subtítulo.
        """
        self.pagina = pagina
        self._ao_mudar = ao_mudar
        self._ao_detectar = ao_detectar
        self._ao_abrir_pasta = ao_abrir_pasta
        self._pastas = pastas
        self._configuracao = configuracao

        self._montar_abas()
        self.dialogo = self._montar_dialogo(versao)
        self.atualizar_configuracao(configuracao)

    # ------------------------------------------------------------------
    # Montagem da interface
    # ------------------------------------------------------------------

    def _montar_dialogo(self, versao: str) -> ft.AlertDialog:
        """
        Cria o diálogo modal que hospeda as abas e o rodapé.

        Args:
            versao (str): Versão do programa exibida no subtítulo.

        Returns:
            ft.AlertDialog: Diálogo pronto para ``page.show_dialog``.
        """
        subtitulo = "Ajuste fino do motor de transcrição e do hardware usado."
        if versao:
            subtitulo += f"  (versão {versao})"

        self.rotulo_comando = ft.Text(
            "",
            size=11,
            color=ft.Colors.ON_SURFACE_VARIANT,
            selectable=True,
        )
        restaurar = ft.OutlinedButton(
            "Restaurar padrões",
            icon=ft.Icons.RESTORE,
            on_click=lambda _evento: self._restaurar_padroes(),
        )

        conteudo = ft.Container(
            width=680,
            height=560,
            padding=ft.Padding(left=8, right=8, top=4, bottom=4),
            content=ft.Column(
                controls=[
                    ft.Text(subtitulo, color=ft.Colors.ON_SURFACE_VARIANT),
                    self._abas,
                    self.rotulo_comando,
                    ft.Row([restaurar]),
                ],
                expand=True,
                spacing=10,
            ),
        )
        return ft.AlertDialog(
            modal=True,
            title=ft.Text("Configurações avançadas"),
            content=conteudo,
            actions=[
                ft.TextButton(
                    "Fechar",
                    on_click=lambda _evento: self.fechar(),
                )
            ],
        )

    def _montar_abas(self) -> None:
        """Cria as abas do painel (Ambiente, Motor e Pastas)."""
        self._abas = ft.Tabs(
            length=3,
            selected_index=0,
            expand=True,
            content=ft.Column(
                controls=[
                    ft.TabBar(
                        tabs=[
                            ft.Tab(label=ABA_AMBIENTE),
                            ft.Tab(label=ABA_MOTOR),
                            ft.Tab(label=ABA_PASTAS),
                        ]
                    ),
                    ft.TabBarView(
                        expand=True,
                        controls=[
                            self._montar_aba_ambiente(),
                            self._montar_aba_motor(),
                            self._montar_aba_pastas(),
                        ],
                    ),
                ],
                expand=True,
                spacing=0,
            ),
        )

    def _montar_aba_ambiente(self) -> ft.Container:
        """
        Monta a aba "Ambiente" (resumo do hardware detectado).

        Returns:
            ft.Container: Conteúdo da aba.
        """
        self.rotulo_ambiente = ft.Text(
            "Detectando ambiente...",
            selectable=True,
        )
        return ft.Container(
            padding=16,
            expand=True,
            content=ft.Column(
                controls=[
                    self.rotulo_ambiente,
                    ft.FilledTonalButton(
                        "Atualizar detecção",
                        icon=ft.Icons.REFRESH,
                        on_click=lambda _evento: self._ao_detectar(),
                    ),
                    ft.Text(
                        "A detecção consulta o driver da GPU e o CTranslate2: "
                        "ela roda em segundo plano e nunca trava a interface.",
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                ],
                spacing=14,
                scroll=ft.ScrollMode.AUTO,
            ),
        )

    def _montar_aba_motor(self) -> ft.Container:
        """
        Monta a aba "Motor" (seletores interativos de hardware).

        Returns:
            ft.Container: Conteúdo da aba.
        """
        self.seletor_motor = self._criar_seletor(OPCIONES_MOTOR)
        self.seletor_dispositivo = self._criar_seletor(OPCIONES_DISPOSITIVO)
        self.seletor_precisao = self._criar_seletor(OPCIONES_PRECISAO)
        self.seletor_modelo = self._criar_seletor(OPCIONES_MODELO)
        self.entrada_threads = ft.TextField(
            value="",
            hint_text="automático",
            width=150,
            on_submit=lambda _evento: self._ao_alterar(),
            on_blur=lambda _evento: self._ao_alterar(),
        )
        # Opt-in explícito: por padrão, nenhum modelo é baixado da internet.
        self.caixa_download_modelo = ft.Checkbox(
            label="Permitir download de modelos ausentes do cache local",
            value=False,
            on_change=lambda _evento: self._ao_alterar(),
        )

        return ft.Container(
            padding=16,
            expand=True,
            content=ft.Column(
                controls=[
                    self._linha_seletor("Motor de transcrição", self.seletor_motor),
                    self._linha_seletor(
                        "Dispositivo de execução", self.seletor_dispositivo
                    ),
                    self._linha_seletor("Precisão de cálculo", self.seletor_precisao),
                    self._linha_seletor("Modelo", self.seletor_modelo),
                    ft.Row(
                        controls=[
                            ft.Text("Núcleos da CPU", width=220),
                            self.entrada_threads,
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    self.caixa_download_modelo,
                    ft.Text(
                        "As escolhas valem para as próximas execuções e são "
                        "aplicadas ao motor quando a transcrição começa (fora do "
                        "fio da interface). O motor whisper.cpp exige um modelo "
                        "GGML local (equivalente ao --modelo da CLI). Sem o "
                        "download autorizado, o faster-whisper só usa modelos "
                        "já presentes no cache local.",
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                ],
                spacing=10,
                scroll=ft.ScrollMode.AUTO,
            ),
        )

    def _montar_aba_pastas(self) -> ft.Container:
        """
        Monta a aba "Pastas" (atalhos para as pastas de saída).

        Returns:
            ft.Container: Conteúdo da aba.
        """
        botoes: list[ft.Control] = [
            ft.Text(
                "Abrir as pastas de saída no gerenciador de arquivos do sistema:",
                color=ft.Colors.ON_SURFACE_VARIANT,
            )
        ]
        for rotulo, pasta in self._pastas:
            botoes.append(
                criar_botao_pasta(
                    rotulo,
                    pasta,
                    self._ao_abrir_pasta,
                    destaque=True,
                )
            )
        return ft.Container(
            padding=16,
            expand=True,
            content=ft.Column(
                controls=botoes,
                spacing=10,
                scroll=ft.ScrollMode.AUTO,
            ),
        )

    @staticmethod
    def _linha_seletor(rotulo: str, seletor: ft.Dropdown) -> ft.Row:
        """
        Cria uma linha com rótulo fixo e seletor.

        Args:
            rotulo (str): Texto descritivo do controle.
            seletor (ft.Dropdown): Seletor que recebe as opções.

        Returns:
            ft.Row: Linha pronta para a aba "Motor".
        """
        return ft.Row(
            controls=[ft.Text(rotulo, width=220), seletor],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def _criar_seletor(self, opcoes: tuple) -> ft.Dropdown:
        """
        Cria um seletor fechado a partir de um catálogo de opções.

        Args:
            opcoes (tuple): Catálogo com atributos ``rotulo`` e ``codigo``.

        Returns:
            ft.Dropdown: Seletor que publica cada mudança em ``_ao_alterar``.
        """
        return criar_dropdown(
            (opcao.rotulo for opcao in opcoes),
            opcoes[0].rotulo,
            lambda _evento: self._ao_alterar(),
            largura=330,
        )

    # ------------------------------------------------------------------
    # Reações do painel
    # ------------------------------------------------------------------

    def _ao_alterar(self, _escolha: object | None = None) -> None:
        """
        Lê os controles, monta a configuração e publica a mudança.

        Args:
            _escolha (object | None): Evento ou valor selecionado (ignorado: a
                configuração é lida inteira dos controles).
        """
        try:
            configuracao = configuracao_de_rotulos(
                motor=str(self.seletor_motor.value),
                dispositivo=str(self.seletor_dispositivo.value),
                precisao=str(self.seletor_precisao.value),
                modelo=str(self.seletor_modelo.value),
                threads=self.entrada_threads.value,
                permitir_download_modelo=bool(self.caixa_download_modelo.value),
            )
        except ValueError as exc:
            self.rotulo_comando.value = f"Opção inválida: {exc}"
            self.rotulo_comando.color = ft.Colors.ERROR
            self._atualizar_tela()
            return
        self._configuracao = configuracao
        self._atualizar_comando()
        self._ao_mudar(configuracao)
        self._atualizar_tela()

    def _atualizar_comando(self) -> None:
        """Atualiza o rodapé com o comando de terminal equivalente."""
        self.rotulo_comando.value = (
            f"Equivalente na CLI: {self._configuracao.comando_cli()}"
        )
        self.rotulo_comando.color = ft.Colors.ON_SURFACE_VARIANT

    def _restaurar_padroes(self) -> None:
        """Restaura a configuração padrão (tudo automático)."""
        self.atualizar_configuracao(ConfiguracaoAvancada())
        self._ao_alterar()

    def atualizar_configuracao(self, configuracao: ConfiguracaoAvancada) -> None:
        """
        Reposiciona os controles conforme a configuração informada.

        Args:
            configuracao (ConfiguracaoAvancada): Configuração a exibir.
        """
        self._configuracao = configuracao
        self.seletor_motor.value = _rotulo_de(
            OPCIONES_MOTOR, configuracao.motor, OPCION_MOTOR_PADRAO
        )
        self.seletor_dispositivo.value = _rotulo_de(
            OPCIONES_DISPOSITIVO,
            configuracao.dispositivo,
            OPCION_DISPOSITIVO_PADRAO,
        )
        self.seletor_precisao.value = _rotulo_de(
            OPCIONES_PRECISAO,
            configuracao.tipo_computacao,
            OPCION_PRECISAO_PADRAO,
        )
        self.seletor_modelo.value = _rotulo_de(
            OPCIONES_MODELO, configuracao.modelo, OPCION_MODELO_PADRAO
        )
        self.entrada_threads.value = (
            str(configuracao.threads) if configuracao.threads is not None else ""
        )
        self.caixa_download_modelo.value = configuracao.permitir_download_modelo
        self._atualizar_comando()

    def atualizar_ambiente(self, texto: str) -> None:
        """
        Atualiza o resumo do hardware detectado.

        Args:
            texto (str): Resumo do ambiente detectado.
        """
        self.rotulo_ambiente.value = texto

    def selecionar_aba(self, nome: str) -> None:
        """
        Troca a aba exibida.

        Args:
            nome (str): Nome da aba (ABA_AMBIENTE, ABA_MOTOR ou ABA_PASTAS).

        Raises:
            ValueError: Se o nome não corresponder a uma aba conhecida.
        """
        try:
            self._abas.selected_index = _INDICE_ABA[nome]
        except KeyError as exc:
            raise ValueError(f"Aba desconhecida: '{nome}'.") from exc
        self._atualizar_tela()

    def abrir(self) -> None:
        """Exibe o diálogo do painel (ou mantém o já aberto)."""
        if not self.dialogo.open:
            self.pagina.show_dialog(self.dialogo)

    def fechar(self) -> None:
        """Fecha o diálogo do painel, se estiver aberto."""
        if self.dialogo.open:
            self.pagina.pop_dialog()

    def destruir(self) -> None:
        """Fecha o painel (usado ao encerrar o programa)."""
        self.fechar()

    def _atualizar_tela(self) -> None:
        """Publica as mudanças do painel na página Flet."""
        self.pagina.update()


def _rotulo_de(opcoes: tuple, codigo: str | None, padrao: object) -> str:
    """
    Localiza o rótulo de uma opção pelo código (ou devolve o padrão).

    Args:
        opcoes (tuple): Catálogo de opções.
        codigo (str | None): Código procurado.
        padrao (object): Opção usada quando o código não existe no catálogo.

    Returns:
        str: Rótulo correspondente.
    """
    for opcao in opcoes:
        if opcao.codigo == codigo:
            return opcao.rotulo
    return padrao.rotulo
