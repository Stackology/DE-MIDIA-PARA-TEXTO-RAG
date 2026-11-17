"""
Execução centralizada e segura de processos externos (subprocess).

Ponto único do programa que cria processos filhos: FFmpeg, ffprobe, yt-dlp e
whisper.cpp passam por aqui. O contrato é sempre o mesmo:

    entrada  -> lista de argumentos (sem shell), diretório de trabalho e opções;
    saída    -> ResultadoComando (código de saída + stdout + stderr em UTF-8);
    erros    -> ErroExecutavelNaoEncontrado, ErroComandoFalhou ou ErroTempoEsgotado.

A leitura de stdout/stderr é feita linha a linha em fios separados (versão
síncrona) ou tarefas concorrentes (versão assíncrona), evitando dois problemas
clássicos: buffers cheios que travam o processo filho e saída que só aparece no
final. Os callbacks permitem alimentar barras de progresso ou o terminal em
tempo real, enquanto o texto completo continua disponível no resultado.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from media_para_texto.core.excecoes import (
    ErroComando,
    ErroComandoFalhou,
    ErroComandoInvalido,
    ErroExecutavelNaoEncontrado,
    ErroTempoEsgotado,
)

#: Codificação usada para interpretar a saída das ferramentas externas.
CODIFICACAO_SAIDA = "utf-8"

#: Erros de decodificação são substituídos em vez de derrubar a execução:
#: consoles antigos do Windows podem emitir bytes fora do UTF-8.
TRATAMENTO_ERROS = "replace"

#: Tempo limite padrão (segundos) de um processo externo que não informe um
#: valor próprio. Evita que uma ferramenta travada bloqueie a CLI/GUI para
#: sempre; operações longas (FFmpeg, whisper.cpp) passam limites explícitos.
TIMEOUT_PADRAO_SEGUNDOS = 300.0


@dataclass(frozen=True)
class ResultadoComando:
    """
    Resultado completo de um processo externo concluído.

    Atributos:
        comando (tuple[str, ...]): Argumentos efetivamente executados.
        returncode (int): Código de saída do processo (0 = sucesso).
        stdout (str): Saída padrão capturada, decodificada em UTF-8.
        stderr (str): Saída de erro capturada, decodificada em UTF-8.
    """

    comando: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    @property
    def sucesso(self) -> bool:
        """
        Indica se o processo terminou com código de saída zero.

        Returns:
            bool: True quando returncode == 0.
        """
        return self.returncode == 0

    @property
    def saida_combinada(self) -> str:
        """
        Reúne stdout e stderr na ordem stdout -> stderr (sem duplicar streams).

        Returns:
            str: Texto completo disponível para diagnóstico.
        """
        return f"{self.stdout}{self.stderr}"


def _normalizar_cmd(cmd: Sequence[str | os.PathLike[str]]) -> tuple[str, ...]:
    """
    Valida e converte a lista de argumentos para strings nativas do sistema.

    Rejeita uma string solta (que sugeriria uso de shell) e aceita Path/PathLike
    em qualquer posição, convertendo com ``os.fspath`` — o que preserva as
    regras de separador do Windows e do Linux.

    Args:
        cmd (Sequence[str | os.PathLike[str]]): Argumentos do processo.

    Returns:
        tuple[str, ...]: Argumentos prontos para subprocess.

    Raises:
        ErroComandoInvalido: Se o comando não for uma sequência não vazia ou
            contiver argumentos inválidos (incluindo NUL).
    """
    if isinstance(cmd, (str, bytes, os.PathLike)):
        raise ErroComandoInvalido(
            "O comando deve ser uma lista de argumentos (sem shell), e não "
            f"uma string ou caminho único: {cmd!r}."
        )
    try:
        partes = list(cmd)
    except TypeError as exc:
        raise ErroComandoInvalido(
            f"O comando deve ser uma sequência de argumentos: {cmd!r}."
        ) from exc

    if not partes:
        raise ErroComandoInvalido("O comando não pode estar vazio.")

    normalizados: list[str] = []
    for parte in partes:
        try:
            if isinstance(parte, bytes):
                valor = os.fsdecode(parte)
            elif isinstance(parte, str):
                valor = parte
            else:
                valor = os.fsdecode(os.fspath(parte))
        except (TypeError, ValueError) as exc:
            raise ErroComandoInvalido(
                f"Argumento inválido no comando: {parte!r}."
            ) from exc
        if not valor:
            raise ErroComandoInvalido("O comando contém um argumento vazio.")
        if "\x00" in valor:
            raise ErroComandoInvalido("O comando contém um caractere NUL inválido.")
        normalizados.append(valor)

    return tuple(normalizados)


def _normalizar_cwd(cwd: str | os.PathLike[str] | None) -> str | None:
    """
    Converte o diretório de trabalho em caminho nativo absoluto.

    Args:
        cwd (str | os.PathLike[str] | None): Diretório de trabalho ou None.

    Returns:
        str | None: Caminho nativo pronto para subprocess, ou None.

    Raises:
        ErroComandoInvalido: Se o diretório informado for inválido.
    """
    if cwd is None:
        return None
    try:
        return os.fspath(Path(cwd).expanduser().resolve(strict=False))
    except (TypeError, ValueError, OSError) as exc:
        raise ErroComandoInvalido(f"Diretório de trabalho inválido: {cwd!r}.") from exc


def _validar_timeout(timeout: float | None) -> float | None:
    """
    Valida o limite de execução informado.

    Args:
        timeout (float | None): Tempo máximo em segundos (None = sem limite).

    Returns:
        float | None: O próprio valor validado.

    Raises:
        ErroComandoInvalido: Se o limite não for positivo.
    """
    if timeout is not None and timeout <= 0:
        raise ErroComandoInvalido(
            f"O tempo limite deve ser maior que zero: {timeout!r}."
        )
    return timeout


def _ambiente_processo(
    ambiente: Mapping[str, str] | None,
) -> dict[str, str]:
    """
    Monta o ambiente do processo filho com UTF-8 como padrão.

    O ambiente atual é herdado; ``PYTHONIOENCODING``/``PYTHONUTF8`` só são
    definidos quando ainda não existem (importante para o yt-dlp executado via
    ``python -m yt_dlp`` no Windows). Valores explícitos do chamador têm
    precedência.

    Args:
        ambiente (Mapping[str, str] | None): Variáveis extras ou substitutas.

    Returns:
        dict[str, str]: Ambiente completo pronto para subprocess.
    """
    resultado = dict(os.environ)
    resultado.setdefault("PYTHONIOENCODING", CODIFICACAO_SAIDA)
    resultado.setdefault("PYTHONUTF8", "1")
    if ambiente:
        for chave, valor in ambiente.items():
            resultado[str(chave)] = str(valor)
    return resultado


def _bombear_fluxo(
    fluxo: Any,
    ao_linha: Callable[[str], None] | None,
    *,
    verbose: bool,
    destino: Any,
    coletor: list[str],
    falhas: list[Exception],
) -> None:
    """
    Lê um fluxo de texto linha a linha até o EOF (executado em um fio).

    O texto bruto é acumulado no coletor; o callback e o terminal recebem a
    linha sem o terminador. Exceções do callback são registradas para não
    interromper a drenagem do pipe (o que poderia travar o processo filho).

    Args:
        fluxo (Any): Stream de texto aberto (stdout ou stderr).
        ao_linha (Callable[[str], None] | None): Callback de tempo real.
        verbose (bool): Se True, imprime a linha no destino indicado.
        destino (Any): Stream de saída do processo pai (sys.stdout/sys.stderr).
        coletor (list[str]): Acumulador do texto bruto lido.
        falhas (list[Exception]): Acumulador de exceções dos callbacks.
    """
    try:
        while True:
            linha = fluxo.readline()
            if linha == "":
                break
            coletor.append(linha)
            texto = linha.rstrip("\r\n")
            if verbose:
                print(texto, file=destino, flush=True)
            if ao_linha is not None:
                try:
                    ao_linha(texto)
                except Exception as exc:  # Callback não pode travar a leitura.
                    falhas.append(exc)
    except Exception as exc:  # Erro de I/O: registra e encerra o fio.
        falhas.append(exc)
    finally:
        try:
            fluxo.close()
        except Exception:
            pass


async def _bombear_fluxo_async(
    fluxo: Any,
    ao_linha: Callable[[str], None] | None,
    *,
    verbose: bool,
    destino: Any,
    coletor: list[str],
    falhas: list[Exception],
) -> None:
    """
    Versão assíncrona de ``_bombear_fluxo`` (linha a linha, UTF-8).

    Args:
        fluxo (Any): Stream assíncrono de bytes (asyncio.StreamReader).
        ao_linha (Callable[[str], None] | None): Callback de tempo real.
        verbose (bool): Se True, imprime a linha no destino indicado.
        destino (Any): Stream de saída do processo pai (sys.stdout/sys.stderr).
        coletor (list[str]): Acumulador do texto bruto decodificado.
        falhas (list[Exception]): Acumulador de exceções dos callbacks.
    """
    try:
        while True:
            bytes_linha = await fluxo.readline()
            if not bytes_linha:
                break
            texto_bruto = bytes_linha.decode(
                CODIFICACAO_SAIDA, errors=TRATAMENTO_ERROS
            )
            coletor.append(texto_bruto)
            texto = texto_bruto.rstrip("\r\n")
            if verbose:
                print(texto, file=destino, flush=True)
            if ao_linha is not None:
                try:
                    ao_linha(texto)
                except Exception as exc:  # Callback não pode travar a leitura.
                    falhas.append(exc)
    except Exception as exc:
        falhas.append(exc)


def _aguardar_threads(threads: Sequence[threading.Thread]) -> None:
    """
    Aguarda o fim dos fios de leitura, sem permitir bloqueio indefinido.

    Args:
        threads (Sequence[threading.Thread]): Fios de stdout/stderr já iniciados.
    """
    for thread in threads:
        thread.join(timeout=5)


def _levantar_falhas_callback(falhas: Sequence[Exception]) -> None:
    """
    Propaga a primeira exceção ocorrida em callbacks de saída.

    Args:
        falhas (Sequence[Exception]): Exceções acumuladas durante a leitura.

    Raises:
        ErroComando: Se houver ao menos uma exceção de callback.
    """
    if falhas:
        primeira = falhas[0]
        raise ErroComando(
            f"Falha ao processar a saída do comando: {primeira}"
        ) from primeira


def executar_comando(
    cmd: Sequence[str | os.PathLike[str]],
    *,
    cwd: str | os.PathLike[str] | None = None,
    timeout: float | None = TIMEOUT_PADRAO_SEGUNDOS,
    ambiente: Mapping[str, str] | None = None,
    ao_stdout: Callable[[str], None] | None = None,
    ao_stderr: Callable[[str], None] | None = None,
    verbose: bool = False,
    mesclar_saida: bool = False,
    verificar: bool = True,
    descricao: str | None = None,
) -> ResultadoComando:
    """
    Executa um processo externo de forma segura, com saída em tempo real.

    Garantias:
        - nunca usa shell (``shell=False``): argumentos são passados como lista,
          eliminando injeção de comando por nomes de arquivo ou URLs;
        - stdin é fechado (``DEVNULL``), evitando que a ferramenta espere
          entrada do usuário e trave a GUI/CLI;
        - stdout e stderr são lidos em fios separados, linha a linha, em UTF-8;
        - o código de saída é verificado e vira exceção personalizada quando
          ``verificar=True`` (padrão);
        - ``Path``/``PathLike`` são aceitos em qualquer argumento, com conversão
          nativa multiplataforma.

    Args:
        cmd (Sequence[str | os.PathLike[str]]): Lista de argumentos; o primeiro
            item é o executável.
        cwd (str | os.PathLike[str] | None): Diretório de trabalho do processo.
        timeout (float | None): Tempo máximo em segundos. O padrão é
            ``TIMEOUT_PADRAO_SEGUNDOS`` (5 min); None desativa o limite e deve
            ser usado apenas por quem realmente não tem prazo.
        ambiente (Mapping[str, str] | None): Variáveis de ambiente extras.
        ao_stdout (Callable[[str], None] | None): Callback por linha de stdout.
        ao_stderr (Callable[[str], None] | None): Callback por linha de stderr
            (ignorado quando ``mesclar_saida=True``).
        verbose (bool): Se True, reproduz as linhas no terminal em tempo real.
        mesclar_saida (bool): Se True, stderr é redirecionado para stdout (útil
            para ferramentas como o whisper.cpp que reportam tudo em um fluxo).
        verificar (bool): Se True (padrão), código de saída != 0 levanta
            ErroComandoFalhou. Use False quando o chamador precisa inspecionar
            o resultado por conta própria.
        descricao (str | None): Rótulo amigável da ferramenta nas mensagens
            de erro (ex.: "FFmpeg", "yt-dlp").

    Returns:
        ResultadoComando: Código de saída e saídas completas em UTF-8.

    Raises:
        ErroComandoInvalido: Comando vazio/inválido ou opções inconsistentes.
        ErroExecutavelNaoEncontrado: Executável ausente no PATH/caminho.
        ErroTempoEsgotado: Processo encerrado por exceder ``timeout``.
        ErroComandoFalhou: Código de saída diferente de zero (com verificar=True).
        ErroComando: Falha de baixo nível ou exceção em callback de saída.
    """
    comando = _normalizar_cmd(cmd)
    diretorio = _normalizar_cwd(cwd)
    limite = _validar_timeout(timeout)
    ambiente_final = _ambiente_processo(ambiente)

    try:
        processo = subprocess.Popen(
            list(comando),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if mesclar_saida else subprocess.PIPE,
            text=True,
            encoding=CODIFICACAO_SAIDA,
            errors=TRATAMENTO_ERROS,
            bufsize=1,
            cwd=diretorio,
            env=ambiente_final,
            shell=False,
        )
    except FileNotFoundError as exc:
        raise ErroExecutavelNaoEncontrado(comando[0]) from exc
    except OSError as exc:
        raise ErroComando(
            f"Falha ao iniciar '{comando[0]}': {exc}"
        ) from exc

    coletor_stdout: list[str] = []
    coletor_stderr: list[str] = []
    falhas: list[Exception] = []
    threads: list[threading.Thread] = []

    if processo.stdout is not None:
        threads.append(
            threading.Thread(
                target=_bombear_fluxo,
                args=(processo.stdout, ao_stdout),
                kwargs={
                    "verbose": verbose,
                    "destino": sys.stdout,
                    "coletor": coletor_stdout,
                    "falhas": falhas,
                },
                daemon=True,
                name="core-stdout",
            )
        )
    if not mesclar_saida and processo.stderr is not None:
        threads.append(
            threading.Thread(
                target=_bombear_fluxo,
                args=(processo.stderr, ao_stderr),
                kwargs={
                    "verbose": verbose,
                    "destino": sys.stderr,
                    "coletor": coletor_stderr,
                    "falhas": falhas,
                },
                daemon=True,
                name="core-stderr",
            )
        )

    for thread in threads:
        thread.start()

    try:
        returncode = processo.wait(timeout=limite)
    except subprocess.TimeoutExpired as exc:
        processo.kill()
        processo.wait()
        _aguardar_threads(threads)
        raise ErroTempoEsgotado(
            comando,
            limite if limite is not None else 0.0,
            "".join(coletor_stdout),
            "".join(coletor_stderr),
            descricao,
        ) from exc

    _aguardar_threads(threads)

    stdout_texto = "".join(coletor_stdout)
    stderr_texto = "".join(coletor_stderr)

    if verificar and returncode != 0:
        raise ErroComandoFalhou(
            comando,
            returncode,
            stdout_texto,
            stderr_texto,
            descricao,
        )

    _levantar_falhas_callback(falhas)

    return ResultadoComando(
        comando=comando,
        returncode=returncode,
        stdout=stdout_texto,
        stderr=stderr_texto,
    )


async def executar_comando_async(
    cmd: Sequence[str | os.PathLike[str]],
    *,
    cwd: str | os.PathLike[str] | None = None,
    timeout: float | None = TIMEOUT_PADRAO_SEGUNDOS,
    ambiente: Mapping[str, str] | None = None,
    ao_stdout: Callable[[str], None] | None = None,
    ao_stderr: Callable[[str], None] | None = None,
    verbose: bool = False,
    mesclar_saida: bool = False,
    verificar: bool = True,
    descricao: str | None = None,
) -> ResultadoComando:
    """
    Versão assíncrona de ``executar_comando`` (asyncio).

    Mesmo contrato e mesmas garantias de segurança da versão síncrona, mas sem
    bloquear o fio de quem aguarda: indicado para GUIs, servidores e pipelines
    que executam várias mídias em paralelo. A leitura de stdout/stderr ocorre
    em tarefas independentes, com decodificação UTF-8 tolerante a falhas.

    Args:
        cmd (Sequence[str | os.PathLike[str]]): Lista de argumentos; o primeiro
            item é o executável.
        cwd (str | os.PathLike[str] | None): Diretório de trabalho do processo.
        timeout (float | None): Tempo máximo em segundos. O padrão é
            ``TIMEOUT_PADRAO_SEGUNDOS`` (5 min); None desativa o limite.
        ambiente (Mapping[str, str] | None): Variáveis de ambiente extras.
        ao_stdout (Callable[[str], None] | None): Callback por linha de stdout.
        ao_stderr (Callable[[str], None] | None): Callback por linha de stderr
            (ignorado quando ``mesclar_saida=True``).
        verbose (bool): Se True, reproduz as linhas no terminal em tempo real.
        mesclar_saida (bool): Se True, stderr é redirecionado para stdout.
        verificar (bool): Se True (padrão), código de saída != 0 levanta
            ErroComandoFalhou.
        descricao (str | None): Rótulo amigável da ferramenta nas mensagens.

    Returns:
        ResultadoComando: Código de saída e saídas completas em UTF-8.

    Raises:
        ErroComandoInvalido: Comando vazio/inválido ou opções inconsistentes.
        ErroExecutavelNaoEncontrado: Executável ausente no PATH/caminho.
        ErroTempoEsgotado: Processo encerrado por exceder ``timeout``.
        ErroComandoFalhou: Código de saída diferente de zero (com verificar=True).
        ErroComando: Falha de baixo nível ou exceção em callback de saída.
    """
    comando = _normalizar_cmd(cmd)
    diretorio = _normalizar_cwd(cwd)
    limite = _validar_timeout(timeout)
    ambiente_final = _ambiente_processo(ambiente)

    try:
        processo = await asyncio.create_subprocess_exec(
            *comando,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=(
                asyncio.subprocess.STDOUT
                if mesclar_saida
                else asyncio.subprocess.PIPE
            ),
            cwd=diretorio,
            env=ambiente_final,
            limit=1024 * 1024,
        )
    except FileNotFoundError as exc:
        raise ErroExecutavelNaoEncontrado(comando[0]) from exc
    except OSError as exc:
        raise ErroComando(
            f"Falha ao iniciar '{comando[0]}': {exc}"
        ) from exc

    coletor_stdout: list[str] = []
    coletor_stderr: list[str] = []
    falhas: list[Exception] = []
    tarefas: list[asyncio.Task[None]] = []

    if processo.stdout is not None:
        tarefas.append(
            asyncio.create_task(
                _bombear_fluxo_async(
                    processo.stdout,
                    ao_stdout,
                    verbose=verbose,
                    destino=sys.stdout,
                    coletor=coletor_stdout,
                    falhas=falhas,
                )
            )
        )
    if not mesclar_saida and processo.stderr is not None:
        tarefas.append(
            asyncio.create_task(
                _bombear_fluxo_async(
                    processo.stderr,
                    ao_stderr,
                    verbose=verbose,
                    destino=sys.stderr,
                    coletor=coletor_stderr,
                    falhas=falhas,
                )
            )
        )

    try:
        if limite is None:
            returncode = await processo.wait()
        else:
            returncode = await asyncio.wait_for(processo.wait(), timeout=limite)
    except asyncio.TimeoutError as exc:
        processo.kill()
        await processo.wait()
        await asyncio.gather(*tarefas, return_exceptions=True)
        raise ErroTempoEsgotado(
            comando,
            limite if limite is not None else 0.0,
            "".join(coletor_stdout),
            "".join(coletor_stderr),
            descricao,
        ) from exc
    except asyncio.CancelledError:
        processo.kill()
        await processo.wait()
        for tarefa in tarefas:
            tarefa.cancel()
        await asyncio.gather(*tarefas, return_exceptions=True)
        raise

    await asyncio.gather(*tarefas, return_exceptions=True)

    stdout_texto = "".join(coletor_stdout)
    stderr_texto = "".join(coletor_stderr)

    if verificar and returncode != 0:
        raise ErroComandoFalhou(
            comando,
            returncode,
            stdout_texto,
            stderr_texto,
            descricao,
        )

    _levantar_falhas_callback(falhas)

    return ResultadoComando(
        comando=comando,
        returncode=returncode,
        stdout=stdout_texto,
        stderr=stderr_texto,
    )
