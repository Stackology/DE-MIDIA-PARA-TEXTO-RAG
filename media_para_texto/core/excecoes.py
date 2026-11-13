"""
Exceções da camada de chamadas de sistema.

Centraliza a hierarquia de erros de subprocesso para que os domínios (FFmpeg,
yt-dlp, whisper.cpp) possam traduzir a falha para a mensagem do seu próprio
contexto sem depender de ``subprocess`` diretamente.
"""

from __future__ import annotations

from collections.abc import Sequence

from media_para_texto.utils import truncar_texto


def _formatar_comando(comando: Sequence[str], limite: int = 200) -> str:
    """
    Formata um comando para exibição segura em mensagens de erro.

    Args:
        comando (Sequence[str]): Argumentos normalizados do processo.
        limite (int): Tamanho máximo do texto exibido. Padrão 200.

    Returns:
        str: Comando em uma linha, truncado quando necessário.
    """
    return truncar_texto(" ".join(comando), limite=limite)


class ErroComando(RuntimeError):
    """Erro base da camada de execução de comandos externos."""


class ErroComandoInvalido(ErroComando):
    """Comando vazio, argumento inválido ou opção de execução inconsistente."""


class ErroExecutavelNaoEncontrado(ErroComando):
    """
    Executável não localizado no PATH ou no caminho informado.

    Atributos:
        executavel (str): Nome ou caminho do executável que não foi encontrado.
    """

    def __init__(self, executavel: str, mensagem: str | None = None) -> None:
        self.executavel = executavel
        detalhe = mensagem or (
            f"Executável '{executavel}' não encontrado. Verifique a instalação "
            "e se ele está no PATH do sistema."
        )
        super().__init__(detalhe)


class ErroComandoFalhou(ErroComando):
    """
    Processo executado, mas terminou com código de saída diferente de zero.

    Atributos:
        comando (tuple[str, ...]): Comando executado.
        returncode (int): Código de saída devolvido pelo processo.
        stdout (str): Saída padrão capturada (UTF-8).
        stderr (str): Saída de erro capturada (UTF-8).
        descricao (str | None): Rótulo amigável da ferramenta (ex.: "FFmpeg").
    """

    def __init__(
        self,
        comando: Sequence[str],
        returncode: int,
        stdout: str = "",
        stderr: str = "",
        descricao: str | None = None,
    ) -> None:
        self.comando = tuple(comando)
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.descricao = descricao

        ferramenta = descricao or _formatar_comando(self.comando, limite=120)
        detalhe = truncar_texto(stderr or stdout) or "sem detalhes de saída"
        super().__init__(
            f"{ferramenta} falhou (código de saída {returncode}): {detalhe}"
        )


class ErroTempoEsgotado(ErroComando):
    """
    Processo excedeu o tempo máximo configurado e foi encerrado.

    Atributos:
        comando (tuple[str, ...]): Comando executado.
        timeout (float): Limite em segundos que foi excedido.
        stdout (str): Saída padrão capturada até o encerramento.
        stderr (str): Saída de erro capturada até o encerramento.
    """

    def __init__(
        self,
        comando: Sequence[str],
        timeout: float,
        stdout: str = "",
        stderr: str = "",
        descricao: str | None = None,
    ) -> None:
        self.comando = tuple(comando)
        self.timeout = timeout
        self.stdout = stdout
        self.stderr = stderr
        self.descricao = descricao

        ferramenta = descricao or _formatar_comando(self.comando, limite=120)
        super().__init__(
            f"{ferramenta} excedeu o tempo limite de {timeout:g} segundos "
            "e foi encerrado."
        )
