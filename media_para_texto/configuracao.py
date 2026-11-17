"""
Parâmetros finos de hardware e motor (motor, dispositivo, precisão, modelo).

Módulo puro (sem widgets), compartilhado pela interface gráfica e pela linha
de comando: define os catálogos de opções, a configuração resultante e as
conversões para o backend (OpcoesMotor) e para os equivalentes de terminal.

Os valores aceitos são exatamente os das flags da CLI (--motor, --dispositivo,
--tipo-computacao, --modelo e --threads), de modo que a escolha feita no
painel avançado da interface possa ser reproduzida no terminal sem traduções
ou conversões.
"""

from __future__ import annotations

from dataclasses import dataclass

from media_para_texto.hardware import AmbienteHardware
from media_para_texto.transcricao import OpcoesMotor

#: Valores aceitos pela flag --motor da CLI.
MOTORES = ("auto", "faster-whisper", "whisper.cpp")
#: Valores aceitos pela flag --dispositivo da CLI.
DISPOSITIVOS = ("auto", "cuda", "cpu")
#: Valores aceitos pela flag --tipo-computacao da CLI.
PRECISOES = ("float16", "int8", "int8_float16", "float32")


@dataclass(frozen=True)
class OpcaoDispositivo:
    """
    Opção do seletor de dispositivo de execução.

    Atributos:
        rotulo (str): Texto exibido no seletor (ex.: "GPU (CUDA)").
        codigo (str): Valor repassado ao backend e à CLI ("auto", "cuda", "cpu").
    """

    rotulo: str
    codigo: str


@dataclass(frozen=True)
class OpcaoMotorTranscricao:
    """
    Opção do seletor de motor de transcrição.

    Atributos:
        rotulo (str): Texto exibido no seletor (ex.: "faster-whisper").
        codigo (str): Identificador do motor ("auto", "faster-whisper",
            "whisper.cpp").
    """

    rotulo: str
    codigo: str


@dataclass(frozen=True)
class OpcaoPrecisao:
    """
    Opção do seletor de precisão de cálculo do faster-whisper.

    Atributos:
        rotulo (str): Texto exibido no seletor (ex.: "int8_float16").
        codigo (str | None): Precisão repassada ao backend; None significa
            "automático" (float16 na GPU, int8 na CPU).
    """

    rotulo: str
    codigo: str | None


@dataclass(frozen=True)
class OpcaoModelo:
    """
    Opção do seletor de tamanho do modelo.

    Atributos:
        rotulo (str): Texto exibido no seletor (ex.: "medium").
        codigo (str | None): Tamanho repassado ao backend; None significa
            "automático" (conforme o hardware detectado).
    """

    rotulo: str
    codigo: str | None


#: Dispositivos oferecidos (a opção automática vem primeiro).
OPCIONES_DISPOSITIVO: tuple[OpcaoDispositivo, ...] = (
    OpcaoDispositivo("Automático (GPU quando disponível)", "auto"),
    OpcaoDispositivo("GPU (CUDA)", "cuda"),
    OpcaoDispositivo("CPU", "cpu"),
)

#: Opção inicial do seletor de dispositivo.
OPCION_DISPOSITIVO_PADRAO = OPCIONES_DISPOSITIVO[0]

#: Motores oferecidos (a opção automática vem primeiro).
OPCIONES_MOTOR: tuple[OpcaoMotorTranscricao, ...] = (
    OpcaoMotorTranscricao("Automático (melhor instalado)", "auto"),
    OpcaoMotorTranscricao("faster-whisper", "faster-whisper"),
    OpcaoMotorTranscricao("whisper.cpp", "whisper.cpp"),
)

#: Opção inicial do seletor de motor.
OPCION_MOTOR_PADRAO = OPCIONES_MOTOR[0]

#: Precisões de cálculo oferecidas (a opção automática vem primeiro).
OPCIONES_PRECISAO: tuple[OpcaoPrecisao, ...] = (
    OpcaoPrecisao("Automático (float16 na GPU, int8 na CPU)", None),
    OpcaoPrecisao("float16", "float16"),
    OpcaoPrecisao("int8_float16", "int8_float16"),
    OpcaoPrecisao("int8", "int8"),
    OpcaoPrecisao("float32", "float32"),
)

#: Opção inicial do seletor de precisão.
OPCION_PRECISAO_PADRAO = OPCIONES_PRECISAO[0]

#: Tamanhos de modelo oferecidos (a opção automática vem primeiro).
OPCIONES_MODELO: tuple[OpcaoModelo, ...] = (
    OpcaoModelo("Automático (conforme o hardware)", None),
    OpcaoModelo("tiny", "tiny"),
    OpcaoModelo("base", "base"),
    OpcaoModelo("small", "small"),
    OpcaoModelo("medium", "medium"),
    OpcaoModelo("large-v3", "large-v3"),
)

#: Opção inicial do seletor de modelo.
OPCION_MODELO_PADRAO = OPCIONES_MODELO[0]


@dataclass(frozen=True)
class ConfiguracaoAvancada:
    """
    Escolhas de motor, dispositivo, precisão, modelo e núcleos da CPU.

    Atributos:
        motor (str): Motor de transcrição ("auto", "faster-whisper" ou
            "whisper.cpp").
        dispositivo (str): Dispositivo de execução ("auto", "cuda" ou "cpu").
        tipo_computacao (str | None): Precisão de cálculo; None = automático.
        modelo (str | None): Tamanho do modelo; None = automático.
        threads (int | None): Núcleos de CPU em execução CPU; None = automático.
        permitir_download_modelo (bool): Se True, o faster-whisper pode baixar
            o modelo ausente do cache; False (padrão) exige o modelo local.
    """

    motor: str = "auto"
    dispositivo: str = "auto"
    tipo_computacao: str | None = None
    modelo: str | None = None
    threads: int | None = None
    permitir_download_modelo: bool = False

    def para_opcoes_motor(
        self,
        idioma: str | None = None,
        tarefa: str = "transcrever",
    ) -> OpcoesMotor:
        """
        Converte a configuração nas opções do motor (backend).

        Args:
            idioma (str | None): Idioma forçado; None detecta automaticamente.
            tarefa (str): "transcrever" ou "traduzir".

        Returns:
            OpcoesMotor: Opções equivalentes às flags da CLI.
        """
        return OpcoesMotor(
            motor=self.motor,
            modelo=self.modelo,
            dispositivo=self.dispositivo,
            tipo_computacao=self.tipo_computacao,
            idioma=idioma,
            tarefa=tarefa,
            threads=self.threads,
            permitir_download_modelo=self.permitir_download_modelo,
        )

    def para_argumentos_cli(self) -> dict[str, str]:
        """
        Flags equivalentes da CLI para as escolhas que divergem do padrão.

        Returns:
            dict[str, str]: Mapa flag -> valor (vazio quando tudo é automático).
        """
        argumentos: dict[str, str] = {}
        if self.motor != "auto":
            argumentos["--motor"] = self.motor
        if self.dispositivo != "auto":
            argumentos["--dispositivo"] = self.dispositivo
        if self.tipo_computacao:
            argumentos["--tipo-computacao"] = self.tipo_computacao
        if self.modelo:
            argumentos["--modelo"] = self.modelo
        if self.threads is not None:
            argumentos["--threads"] = str(self.threads)
        if self.permitir_download_modelo:
            # Flag booleana (store_true): valor vazio vira só o nome da flag.
            argumentos["--baixar-modelo"] = ""
        return argumentos

    def comando_cli(self, url: str | None = None) -> str:
        """
        Monta o comando de terminal equivalente às escolhas da interface.

        Args:
            url (str | None): URL da mídia a incluir no comando.

        Returns:
            str: Comando pronto para copiar no terminal.
        """
        partes = ["python main.py"]
        if url:
            partes.append(f'--url "{url}"')
        for flag, valor in self.para_argumentos_cli().items():
            partes.append(f"{flag} {valor}" if valor else flag)
        return " ".join(partes)

    def para_dicionario(self) -> dict[str, object]:
        """
        Serializa a configuração (usada na persistência em JSON).

        Returns:
            dict[str, object]: Campos da configuração, prontos para o disco.
        """
        return {
            "motor": self.motor,
            "dispositivo": self.dispositivo,
            "tipo_computacao": self.tipo_computacao,
            "modelo": self.modelo,
            "threads": self.threads,
            "permitir_download_modelo": self.permitir_download_modelo,
        }

    def resumo(self, ambiente: AmbienteHardware | None = None) -> str:
        """
        Descreve a configuração efetiva (resolvendo "auto" quando possível).

        Args:
            ambiente (AmbienteHardware | None): Ambiente detectado; usado para
                resolver as opções automáticas.

        Returns:
            str: Resumo em uma linha.
        """
        if self.motor != "auto":
            motor = self.motor
        else:
            motor = ambiente.motor if ambiente else "auto"
        if self.dispositivo != "auto":
            dispositivo = self.dispositivo
        else:
            dispositivo = ambiente.dispositivo if ambiente else "auto"
        if self.tipo_computacao:
            precisao = self.tipo_computacao
        elif ambiente:
            precisao = ambiente.tipo_computacao
        else:
            precisao = "auto"
        if self.modelo:
            modelo = self.modelo
        elif ambiente:
            modelo = ambiente.modelo_recomendado
        else:
            modelo = "auto"
        return (
            f"Motor: {motor} | Dispositivo: {dispositivo} | "
            f"Precisão: {precisao} | Modelo: {modelo}"
        )

    def resumo_curto(self) -> str:
        """
        Descreve apenas as escolhas do usuário (sem resolver o "auto").

        Returns:
            str: Resumo compacto para a barra principal.
        """
        partes = [
            f"motor {self.motor}",
            f"disp. {self.dispositivo}",
            f"prec. {self.tipo_computacao or 'auto'}",
        ]
        if self.modelo:
            partes.append(f"modelo {self.modelo}")
        if self.threads is not None:
            partes.append(f"threads {self.threads}")
        if self.permitir_download_modelo:
            partes.append("download de modelos permitido")
        return " · ".join(partes)

    def validar(self) -> None:
        """
        Confere os valores nos mesmos domínios aceitos pela CLI.

        Raises:
            ValueError: Se algum valor estiver fora do intervalo aceito.
        """
        if self.motor not in MOTORES:
            raise ValueError(
                f"Motor desconhecido: '{self.motor}'. Use auto, faster-whisper "
                "ou whisper.cpp."
            )
        if self.dispositivo not in DISPOSITIVOS:
            raise ValueError(
                f"Dispositivo desconhecido: '{self.dispositivo}'. Use auto, cuda "
                "ou cpu."
            )
        if self.tipo_computacao is not None and self.tipo_computacao not in PRECISOES:
            raise ValueError(
                f"Precisão desconhecida: '{self.tipo_computacao}'. Use "
                f"{', '.join(PRECISOES)}."
            )
        if self.threads is not None and self.threads < 1:
            raise ValueError("O número de núcleos da CPU deve ser maior que zero.")


#: Configuração padrão: tudo automático (equivalente ao comportamento atual).
CONFIGURACAO_PADRAO = ConfiguracaoAvancada()


def dispositivo_por_rotulo(rotulo: str) -> OpcaoDispositivo:
    """
    Resolve a opção de dispositivo a partir do rótulo exibido.

    Args:
        rotulo (str): Texto da opção (ex.: "GPU (CUDA)").

    Returns:
        OpcaoDispositivo: Opção correspondente.

    Raises:
        ValueError: Se o rótulo não corresponder a nenhuma opção conhecida.
    """
    for opcao in OPCIONES_DISPOSITIVO:
        if opcao.rotulo == rotulo:
            return opcao
    raise ValueError(f"Dispositivo desconhecido: '{rotulo}'.")


def motor_por_rotulo(rotulo: str) -> OpcaoMotorTranscricao:
    """
    Resolve a opção de motor a partir do rótulo exibido.

    Args:
        rotulo (str): Texto da opção (ex.: "faster-whisper").

    Returns:
        OpcaoMotorTranscricao: Opção correspondente.

    Raises:
        ValueError: Se o rótulo não corresponder a nenhuma opção conhecida.
    """
    for opcao in OPCIONES_MOTOR:
        if opcao.rotulo == rotulo:
            return opcao
    raise ValueError(f"Motor desconhecido: '{rotulo}'.")


def precisao_por_rotulo(rotulo: str) -> OpcaoPrecisao:
    """
    Resolve a opção de precisão a partir do rótulo exibido.

    Args:
        rotulo (str): Texto da opção (ex.: "int8_float16").

    Returns:
        OpcaoPrecisao: Opção correspondente.

    Raises:
        ValueError: Se o rótulo não corresponder a nenhuma opção conhecida.
    """
    for opcao in OPCIONES_PRECISAO:
        if opcao.rotulo == rotulo:
            return opcao
    raise ValueError(f"Precisão desconhecida: '{rotulo}'.")


def modelo_por_rotulo(rotulo: str) -> OpcaoModelo:
    """
    Resolve a opção de modelo a partir do rótulo exibido.

    Args:
        rotulo (str): Texto da opção (ex.: "medium").

    Returns:
        OpcaoModelo: Opção correspondente.

    Raises:
        ValueError: Se o rótulo não corresponder a nenhuma opção conhecida.
    """
    for opcao in OPCIONES_MODELO:
        if opcao.rotulo == rotulo:
            return opcao
    raise ValueError(f"Modelo desconhecido: '{rotulo}'.")


def configuracao_de_rotulos(
    motor: str,
    dispositivo: str,
    precisao: str,
    modelo: str,
    threads: str | None = None,
    permitir_download_modelo: bool = False,
) -> ConfiguracaoAvancada:
    """
    Monta a configuração a partir dos rótulos exibidos nos seletores.

    Args:
        motor (str): Rótulo do motor escolhido.
        dispositivo (str): Rótulo do dispositivo escolhido.
        precisao (str): Rótulo da precisão escolhida.
        modelo (str): Rótulo do modelo escolhido.
        threads (str | None): Núcleos de CPU digitados (vazio = automático).
        permitir_download_modelo (bool): Estado da caixa "Permitir download de
            modelos" (padrão False = exige modelo no cache local).

    Returns:
        ConfiguracaoAvancada: Configuração equivalente às escolhas da tela.

    Raises:
        ValueError: Se algum rótulo for desconhecido ou os núcleos inválidos.
    """
    nucleos: int | None = None
    if threads and threads.strip():
        try:
            nucleos = int(threads.strip())
        except ValueError as exc:
            raise ValueError(
                f"Número de núcleos inválido: '{threads.strip()}'."
            ) from exc

    configuracao = ConfiguracaoAvancada(
        motor=motor_por_rotulo(motor).codigo,
        dispositivo=dispositivo_por_rotulo(dispositivo).codigo,
        tipo_computacao=precisao_por_rotulo(precisao).codigo,
        modelo=modelo_por_rotulo(modelo).codigo,
        threads=nucleos,
        permitir_download_modelo=bool(permitir_download_modelo),
    )
    configuracao.validar()
    return configuracao
