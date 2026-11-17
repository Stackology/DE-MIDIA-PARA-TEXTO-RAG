"""
Painel de configurações avançadas da interface gráfica.

Janela secundária (CTkToplevel) organizada em abas (CTkTabview):
    - **Ambiente**: hardware detectado (GPU/CPU, VRAM, núcleos) e botão para
      repetir a detecção (a varredura roda em um fio separado);
    - **Motor**: seletores interativos de motor, dispositivo, precisão de
      cálculo, modelo e núcleos da CPU;
    - **Pastas**: atalhos para as pastas de saída.

O painel não conhece o backend: apenas publica as escolhas (via ao_mudar) e
exibe o comando de terminal equivalente. Os seletores usam o componente
moderno gui.dropdown (sem menus nativos do Tk, que invertiam o cursor).
"""

from __future__ import annotations

import tkinter
from collections.abc import Callable
from pathlib import Path

import customtkinter as ctk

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
from media_para_texto.gui.botoes import criar_botoo_pasta
from media_para_texto.gui.dropdown import SeletorOpcoes

#: Nomes das abas do painel (na ordem em que aparecem).
ABA_AMBIENTE = "Ambiente"
ABA_MOTOR = "Motor"
ABA_PASTAS = "Pastas"


class PainelAvancado:
    """
    Painel interativo de configurações avançadas.

    Monta a janela com as abas e os seletores. Toda alteração dispara o
    callback ``ao_mudar`` com a nova configuração — a janela principal é a
    dona do estado (memória, persistência e uso no pipeline).

    Atributos:
        janela (ctk.CTkToplevel): Janela do painel.
        seletor_motor (SeletorOpcoes): Seletor de motor de transcrição.
        seletor_dispositivo (SeletorOpcoes): Seletor de dispositivo.
        seletor_precisao (SeletorOpcoes): Seletor de precisão de cálculo.
        seletor_modelo (SeletorOpcoes): Seletor de tamanho do modelo.
        entrada_threads (ctk.CTkEntry): Campo de núcleos da CPU (vazio = auto).
        rotulo_ambiente (ctk.CTkLabel): Resumo do hardware detectado.
        rotulo_comando (ctk.CTkLabel): Comando de terminal equivalente.
    """

    def __init__(
        self,
        mestre: tkinter.Misc,
        configuracao: ConfiguracaoAvancada,
        ao_mudar: Callable[[ConfiguracaoAvancada], None],
        ao_detectar: Callable[[], None],
        ao_abrir_pasta: Callable[[Path], None],
        pastas: tuple[tuple[str, Path], ...] = (),
        versao: str = "",
    ) -> None:
        """
        Constrói o painel (janela, abas e controles).

        Args:
            mestre (tkinter.Misc): Widget pai da janela do painel.
            configuracao (ConfiguracaoAvancada): Configuração inicial.
            ao_mudar (Callable[[ConfiguracaoAvancada], None]): Callback das
                alterações feitas pelo usuário.
            ao_detectar (Callable[[], None]): Callback para repetir a detecção
                de hardware (executada em segundo plano pela janela).
            ao_abrir_pasta (Callable[[Path], None]): Callback dos atalhos de
                pasta.
            pastas (tuple[tuple[str, Path], ...]): Atalhos exibidos na aba
                "Pastas", no formato (rótulo, pasta).
            versao (str): Versão do programa exibida no cabeçalho.
        """
        self._ao_mudar = ao_mudar
        self._ao_detectar = ao_detectar
        self._ao_abrir_pasta = ao_abrir_pasta
        self._pastas = pastas
        self._configuracao = configuracao

        self.janela = ctk.CTkToplevel(mestre)
        self.janela.title("Configurações avançadas")
        self.janela.geometry("640x600")
        self.janela.minsize(560, 520)
        self.janela.transient(mestre)
        self.janela.lift()

        self._montar_cabecalho(versao)
        self._montar_abas()
        self._montar_rodape()
        self.atualizar_configuracao(configuracao)

    # ------------------------------------------------------------------
    # Montagem da interface
    # ------------------------------------------------------------------

    def _montar_cabecalho(self, versao: str) -> None:
        """
        Cria o cabeçalho do painel (título e subtítulo).

        Args:
            versao (str): Versão do programa exibida no subtítulo.
        """
        ctk.CTkLabel(
            self.janela,
            text="Configurações avançadas",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(padx=24, pady=(18, 0), anchor="w")
        subtitulo = "Ajuste fino do motor de transcrição e do hardware usado."
        if versao:
            subtitulo += f"  (versão {versao})"
        ctk.CTkLabel(
            self.janela,
            text=subtitulo,
            justify="left",
            wraplength=560,
            text_color=("gray40", "gray60"),
        ).pack(padx=24, pady=(0, 8), anchor="w")

    def _montar_abas(self) -> None:
        """Cria as abas do painel (Ambiente, Motor e Pastas)."""
        abas = ctk.CTkTabview(self.janela, fg_color="transparent")
        abas.pack(padx=20, pady=(4, 0), fill="both", expand=True)
        self._abas = abas
        self._montar_aba_ambiente(abas.add(ABA_AMBIENTE))
        self._montar_aba_motor(abas.add(ABA_MOTOR))
        self._montar_aba_pastas(abas.add(ABA_PASTAS))

    def _montar_aba_ambiente(self, aba: ctk.CTkFrame) -> None:
        """
        Monta a aba "Ambiente" (resumo do hardware detectado).

        Args:
            aba (ctk.CTkFrame): Quadro da aba.
        """
        self.rotulo_ambiente = ctk.CTkLabel(
            aba,
            text="Detectando ambiente...",
            justify="left",
            anchor="w",
            wraplength=560,
        )
        self.rotulo_ambiente.pack(padx=20, pady=(20, 10), fill="x")
        ctk.CTkButton(
            aba,
            text="Atualizar detecção",
            fg_color="#333333",
            hover_color="#444444",
            command=self._ao_detectar,
        ).pack(padx=20, pady=(0, 10), anchor="w")
        ctk.CTkLabel(
            aba,
            text=(
                "A detecção consulta o driver da GPU e o CTranslate2: ela roda "
                "em segundo plano e nunca trava a interface."
            ),
            justify="left",
            anchor="w",
            wraplength=560,
            text_color=("gray40", "gray60"),
        ).pack(padx=20, pady=(0, 20), fill="x")

    def _montar_aba_motor(self, aba: ctk.CTkFrame) -> None:
        """
        Monta a aba "Motor" (seletores interativos de hardware).

        Args:
            aba (ctk.CTkFrame): Quadro da aba.
        """
        aba.grid_columnconfigure(1, weight=1)

        self.var_motor = tkinter.StringVar(value=OPCION_MOTOR_PADRAO.rotulo)
        self.var_dispositivo = tkinter.StringVar(
            value=OPCION_DISPOSITIVO_PADRAO.rotulo
        )
        self.var_precisao = tkinter.StringVar(value=OPCION_PRECISAO_PADRAO.rotulo)
        self.var_modelo = tkinter.StringVar(value=OPCION_MODELO_PADRAO.rotulo)
        self.var_download_modelo = tkinter.BooleanVar(value=False)

        self.seletor_motor = self._criar_seletor(
            aba,
            linha=0,
            rotulo="Motor de transcrição",
            valores=[opcao.rotulo for opcao in OPCIONES_MOTOR],
            variavel=self.var_motor,
        )
        self.seletor_dispositivo = self._criar_seletor(
            aba,
            linha=1,
            rotulo="Dispositivo de execução",
            valores=[opcao.rotulo for opcao in OPCIONES_DISPOSITIVO],
            variavel=self.var_dispositivo,
        )
        self.seletor_precisao = self._criar_seletor(
            aba,
            linha=2,
            rotulo="Precisão de cálculo",
            valores=[opcao.rotulo for opcao in OPCIONES_PRECISAO],
            variavel=self.var_precisao,
        )
        self.seletor_modelo = self._criar_seletor(
            aba,
            linha=3,
            rotulo="Modelo",
            valores=[opcao.rotulo for opcao in OPCIONES_MODELO],
            variavel=self.var_modelo,
        )

        ctk.CTkLabel(aba, text="Núcleos da CPU", anchor="w").grid(
            row=4, column=0, sticky="w", padx=(20, 10), pady=8
        )
        self.entrada_threads = ctk.CTkEntry(
            aba,
            placeholder_text="automático",
            width=120,
        )
        self.entrada_threads.grid(
            row=4, column=1, sticky="w", padx=(0, 20), pady=8
        )
        self.entrada_threads.bind("<Return>", lambda _evento: self._ao_alterar())
        self.entrada_threads.bind("<FocusOut>", lambda _evento: self._ao_alterar())

        # Opt-in explícito: por padrão, nenhum modelo é baixado da internet.
        self.caixa_download_modelo = ctk.CTkCheckBox(
            aba,
            text="Permitir download de modelos ausentes do cache local",
            variable=self.var_download_modelo,
            command=lambda: self._ao_alterar(),
        )
        self.caixa_download_modelo.grid(
            row=5, column=0, columnspan=2, sticky="w", padx=20, pady=(6, 0)
        )

        ctk.CTkLabel(
            aba,
            text=(
                "As escolhas valem para as próximas execuções e são aplicadas ao "
                "motor quando a transcrição começa (fora do fio da interface). "
                "O motor whisper.cpp exige um modelo GGML local (equivalente ao "
                "--modelo da CLI). Sem o download autorizado, o faster-whisper "
                "só usa modelos já presentes no cache local."
            ),
            justify="left",
            anchor="w",
            wraplength=560,
            text_color=("gray40", "gray60"),
        ).grid(
            row=6, column=0, columnspan=2, sticky="ew", padx=20, pady=(14, 20)
        )

    def _criar_seletor(
        self,
        aba: ctk.CTkFrame,
        *,
        linha: int,
        rotulo: str,
        valores: list[str],
        variavel: tkinter.StringVar,
    ) -> SeletorOpcoes:
        """
        Cria um rótulo + seletor dentro da aba "Motor".

        Args:
            aba (ctk.CTkFrame): Quadro da aba.
            linha (int): Linha do grid.
            rotulo (str): Texto do rótulo.
            valores (list[str]): Opções do seletor.
            variavel (tkinter.StringVar): Variável ligada ao seletor.

        Returns:
            SeletorOpcoes: Seletor criado (já notifica as alterações).
        """
        ctk.CTkLabel(aba, text=rotulo, anchor="w").grid(
            row=linha, column=0, sticky="w", padx=(20, 10), pady=8
        )
        seletor = SeletorOpcoes(
            aba,
            values=valores,
            variable=variavel,
            width=260,
            height=32,
            state="readonly",
            command=self._ao_alterar,
        )
        seletor.grid(row=linha, column=1, sticky="w", padx=(0, 20), pady=8)
        return seletor

    def _montar_aba_pastas(self, aba: ctk.CTkFrame) -> None:
        """
        Monta a aba "Pastas" (atalhos para as pastas de saída).

        Args:
            aba (ctk.CTkFrame): Quadro da aba.
        """
        ctk.CTkLabel(
            aba,
            text="Abrir as pastas de saída no gerenciador de arquivos do sistema:",
            justify="left",
            anchor="w",
            wraplength=560,
        ).pack(padx=20, pady=(20, 10), fill="x")
        for rotulo, pasta in self._pastas:
            criar_botoo_pasta(
                aba,
                rotulo,
                pasta,
                self._ao_abrir_pasta,
                destaque=True,
            ).pack(padx=20, pady=(0, 8), fill="x")

    def _montar_rodape(self) -> None:
        """Cria o rodapé (comando equivalente e botão de padrões)."""
        self.rotulo_comando = ctk.CTkLabel(
            self.janela,
            text="",
            justify="left",
            anchor="w",
            wraplength=560,
            font=ctk.CTkFont(size=11),
            text_color=("gray40", "gray60"),
        )
        self.rotulo_comando.pack(padx=24, pady=(10, 0), fill="x")
        ctk.CTkButton(
            self.janela,
            text="Restaurar padrões",
            fg_color="#333333",
            hover_color="#444444",
            width=160,
            command=self._restaurar_padroes,
        ).pack(padx=24, pady=(8, 20), anchor="w")

    # ------------------------------------------------------------------
    # Reações do painel
    # ------------------------------------------------------------------

    def _ao_alterar(self, _escolha: str | None = None) -> None:
        """
        Lê os controles, monta a configuração e publica a mudança.

        Args:
            _escolha (str | None): Valor selecionado (ignorado: a configuração
                é lida inteira dos controles).
        """
        try:
            configuracao = configuracao_de_rotulos(
                motor=self.var_motor.get(),
                dispositivo=self.var_dispositivo.get(),
                precisao=self.var_precisao.get(),
                modelo=self.var_modelo.get(),
                threads=self.entrada_threads.get(),
                permitir_download_modelo=bool(self.var_download_modelo.get()),
            )
        except ValueError as exc:
            self.rotulo_comando.configure(
                text=f"Opção inválida: {exc}",
                text_color=("#b00020", "#ff6b6b"),
            )
            return
        self._configuracao = configuracao
        self._atualizar_comando()
        self._ao_mudar(configuracao)

    def _atualizar_comando(self) -> None:
        """Atualiza o rodapé com o comando de terminal equivalente."""
        self.rotulo_comando.configure(
            text=f"Equivalente na CLI: {self._configuracao.comando_cli()}",
            text_color=("gray40", "gray60"),
        )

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
        self.var_motor.set(
            _rotulo_de(OPCIONES_MOTOR, configuracao.motor, OPCION_MOTOR_PADRAO)
        )
        self.var_dispositivo.set(
            _rotulo_de(
                OPCIONES_DISPOSITIVO,
                configuracao.dispositivo,
                OPCION_DISPOSITIVO_PADRAO,
            )
        )
        self.var_precisao.set(
            _rotulo_de(
                OPCIONES_PRECISAO,
                configuracao.tipo_computacao,
                OPCION_PRECISAO_PADRAO,
            )
        )
        self.var_modelo.set(
            _rotulo_de(OPCIONES_MODELO, configuracao.modelo, OPCION_MODELO_PADRAO)
        )
        self.entrada_threads.delete(0, "end")
        if configuracao.threads is not None:
            self.entrada_threads.insert(0, str(configuracao.threads))
        self.var_download_modelo.set(configuracao.permitir_download_modelo)
        self._atualizar_comando()

    def atualizar_ambiente(self, texto: str) -> None:
        """
        Atualiza o resumo do hardware detectado (chamado no fio da interface).

        Args:
            texto (str): Resumo do ambiente detectado.
        """
        try:
            self.rotulo_ambiente.configure(text=texto)
        except tkinter.TclError:
            pass  # Painel fechado antes da atualização chegar.

    def selecionar_aba(self, nome: str) -> None:
        """
        Troca a aba exibida.

        Args:
            nome (str): Nome da aba (ABA_AMBIENTE, ABA_MOTOR ou ABA_PASTAS).
        """
        self._abas.set(nome)

    def destruir(self) -> None:
        """Fecha a janela do painel (usado ao encerrar o programa)."""
        try:
            if self.janela.winfo_exists():
                self.janela.destroy()
        except tkinter.TclError:
            pass


def _rotulo_de(
    opcoes: tuple, codigo: str | None, padrao: object
) -> str:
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
