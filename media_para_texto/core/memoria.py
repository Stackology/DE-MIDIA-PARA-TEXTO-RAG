"""
Monitoramento e auditoria de memória RAM por função/módulo.

Ferramenta de diagnóstico para o empacotamento com PyInstaller: mede o
consumo de memória durante a execução, isolando quanto cada função/módulo
aloca, e aponta picos e retenção (vazamento) antes de gerar o executável.

Base: `tracemalloc` (rastrea as alocações do interpretador, com origem em
arquivo/linha) completada pela leitura do RSS do processo (`/proc/self/status`
no Linux, `resource.getrusage` como reserva). Apenas biblioteca padrão — sem
frameworks de APM, sem rede e sem custo quando a auditoria está desligada.

Uso como bloco de contexto:
    from media_para_texto.core.memoria import medidor_memoria

    with medidor_memoria("download") as medicao:
        baixar_midia(url, destino)
    print(medicao.delta, medicao.pico)

Uso como decorador (custo quase zero fora da auditoria):
    from media_para_texto.core.memoria import medir_memoria

    @medir_memoria
    def baixar_midia(...): ...

Auditoria completa sob demanda:
    python main.py --auditar-memoria --arquivo aula.mp4
    python -m media_para_texto.core.auditoria -- python main.py --arquivo aula.mp4
"""

from __future__ import annotations

import functools
import gc
import json
import os
import platform
import sys
import time
import tracemalloc
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

try:  # Unix apenas (Windows não tem o módulo resource).
    import resource
except ImportError:  # pragma: no cover - dependente da plataforma.
    resource = None  # type: ignore[assignment]

#: Quantidade de quadros de pilha capturados em cada snapshot do tracemalloc.
QUADROS_PADRAO = 25

#: Quantidade de alocações exibidas por medição.
ALOCACOES_POR_MEDICAO = 8

#: Nome padrão do relatório JSON gravado na pasta de execução.
ARQUIVO_RELATORIO_PADRAO = "memoria-relatorio.json"

#: Flag que liga a auditoria de memória pela linha de comando.
FLAG_AUDITORIA_MEMORIA = "--auditar-memoria"

#: Função instrumentada (tipagem do decorador).
F = TypeVar("F", bound=Callable[..., Any])


# ----------------------------------------------------------------------
# Medidas de processo (RSS real) — complementam o tracemalloc
# ----------------------------------------------------------------------


def memoria_rss() -> int | None:
    """
    Memória resident set size (RSS) atual do processo, em bytes.

    Lê ``/proc/self/status`` no Linux; nos demais sistemas devolve None
    (o RSS do processo não é portável).

    Returns:
        int | None: RSS em bytes ou None quando a informação não existe.
    """
    try:
        with open("/proc/self/status", encoding="utf-8") as arquivo:
            for linha in arquivo:
                if linha.startswith("VmRSS:"):
                    quilobytes = int(linha.split()[1])
                    return quilobytes * 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def pico_rss() -> int | None:
    """
    Maior RSS já atingido pelo processo desde o início, em bytes.

    Usa ``resource.getrusage`` (Unix); no Windows devolve None.

    Returns:
        int | None: Pico do RSS em bytes ou None quando indisponível.
    """
    if resource is None:
        return None
    try:
        maximo = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except (OSError, ValueError):  # pragma: no cover - dependente do sistema.
        return None
    # ru_maxrss é em kilobytes no Linux e em bytes no macOS.
    return maximo if sys.platform == "darwin" else maximo * 1024


def formatar_bytes(valor: int | None) -> str:
    """
    Formata um tamanho em bytes com unidade legível.

    Args:
        valor (int | None): Quantidade de bytes (None vira "?").

    Returns:
        str: Texto no padrão "12.3 MB" (ou "? B" quando desconhecido).
    """
    if valor is None:
        return "? B"
    negativo = valor < 0
    numero = float(abs(valor))
    for unidade in ("B", "kB", "MB", "GB"):
        if numero < 1024 or unidade == "GB":
            texto = f"{numero:.1f} {unidade}" if unidade != "B" else f"{numero:.0f} B"
            return f"-{texto}" if negativo else texto
        numero /= 1024
    return "0 B"  # pragma: no cover - inalcançável (o laço sempre retorna).


# ----------------------------------------------------------------------
# Estruturas de dados da auditoria
# ----------------------------------------------------------------------


@dataclass(frozen=True)
class AlocacaoMemoria:
    """
    Alocação de memória agrupada por arquivo e linha.

    Atributos:
        arquivo (str): Caminho do arquivo que alocou.
        linha (int): Número da linha.
        tamanho (int): Variação de bytes naquela linha (pode ser negativa).
        contagem (int): Variação da quantidade de objetos.
    """

    arquivo: str
    linha: int
    tamanho: int
    contagem: int

    @property
    def origem(self) -> str:
        """str: Origem da alocação no formato "arquivo:linha"."""
        return f"{self.arquivo}:{self.linha}"


@dataclass
class MedicaoMemoria:
    """
    Resultado da medição de memória de um trecho de código.

    Atributos:
        rotulo (str): Nome do trecho medido (função ou etapa).
        delta (int): Variação da memória alocada (negativo = liberada).
        pico (int): Maior memória rastreada durante o trecho (bytes).
        memoria_inicial (int): Memória rastreada no início do trecho.
        rss (int | None): RSS do processo ao final do trecho.
        duracao (float): Duração do trecho em segundos.
        alocacoes (tuple[AlocacaoMemoria, ...]): Maiores alocações do trecho.
    """

    rotulo: str
    delta: int = 0
    pico: int = 0
    memoria_inicial: int = 0
    rss: int | None = None
    duracao: float = 0.0
    alocacoes: tuple[AlocacaoMemoria, ...] = ()

    @property
    def pico_delta(self) -> int:
        """int: Crescimento da memória no pico (pico - memória inicial)."""
        return self.pico - self.memoria_inicial


@dataclass
class RelatorioMemoria:
    """
    Auditoria completa de uma execução.

    Atributos:
        rotulo (str): Nome da execução auditada (ex.: "cli").
        inicio (str): Momento de início (ISO 8601).
        duracao (float): Duração total em segundos.
        rss_inicial (int | None): RSS no início da auditoria.
        rss_final (int | None): RSS ao final da auditoria.
        pico_rss (int | None): Maior RSS do processo durante a auditoria.
        memoria_inicial (int): Memória rastreada no início da auditoria.
        memoria_final (int): Memória rastreada ao final da auditoria.
        medicoes (list[MedicaoMemoria]): Medições individuais, em ordem.
        arquivo (Path | None): Arquivo JSON gravado (quando houver).
    """

    rotulo: str
    inicio: str
    duracao: float
    rss_inicial: int | None
    rss_final: int | None
    pico_rss: int | None
    memoria_inicial: int
    memoria_final: int
    medicoes: list[MedicaoMemoria] = field(default_factory=list)
    arquivo: Path | None = None

    @property
    def retencao(self) -> int:
        """int: Variação líquida da memória rastreada durante a auditoria."""
        return self.memoria_final - self.memoria_inicial

    def para_dicionario(self) -> dict[str, Any]:
        """
        Converte o relatório em dicionário serializável (JSON).

        Returns:
            dict[str, Any]: Estrutura pronta para ``json.dump``.
        """
        return {
            "rotulo": self.rotulo,
            "inicio": self.inicio,
            "duracao_s": round(self.duracao, 3),
            "rss_inicial": self.rss_inicial,
            "rss_final": self.rss_final,
            "pico_rss": self.pico_rss,
            "memoria_inicial": self.memoria_inicial,
            "memoria_final": self.memoria_final,
            "retencao": self.retencao,
            "medicoes": [
                {
                    "rotulo": medicao.rotulo,
                    "delta": medicao.delta,
                    "pico": medicao.pico,
                    "pico_delta": medicao.pico_delta,
                    "rss": medicao.rss,
                    "duracao_s": round(medicao.duracao, 3),
                    "alocacoes": [
                        {
                            "origem": alocacao.origem,
                            "arquivo": alocacao.arquivo,
                            "linha": alocacao.linha,
                            "tamanho": alocacao.tamanho,
                            "contagem": alocacao.contagem,
                        }
                        for alocacao in medicao.alocacoes
                    ],
                }
                for medicao in self.medicoes
            ],
        }


@dataclass
class AuditoriaMemoria:
    """
    Auditoria em andamento.

    Atributos:
        relatorio (RelatorioMemoria | None): Relatório completo, disponível
            depois que o bloco da auditoria termina.
    """

    relatorio: RelatorioMemoria | None = None


# ----------------------------------------------------------------------
# Estado do módulo (a auditoria só liga o rastreio quando é pedida)
# ----------------------------------------------------------------------

#: Indica se há uma auditoria em andamento (liga o decorador).
_AUDITORIA_ATIVA = False
#: Medições coletadas na auditoria em andamento.
_MEDICOES_ATIVAS: list[MedicaoMemoria] = []
#: Profundidade das medições aninhadas (protege o pico da medição externa).
_PROFUNDIDADE = 0


def auditoria_ativa() -> bool:
    """
    Informa se existe uma auditoria de memória em andamento.

    Returns:
        bool: True quando o rastreio está ligado.
    """
    return _AUDITORIA_ATIVA


def deve_auditar_memoria(argumentos: list[str]) -> bool:
    """
    Decide se a execução deve ser auditada (flag explícita do terminal).

    Args:
        argumentos (list[str]): Argumentos da linha de comando.

    Returns:
        bool: True quando a flag ``--auditar-memoria`` está presente.
    """
    return FLAG_AUDITORIA_MEMORIA in argumentos


# ----------------------------------------------------------------------
# Bloco de contexto e decorador
# ----------------------------------------------------------------------


@contextmanager
def medidor_memoria(rotulo: str) -> Iterator[MedicaoMemoria]:
    """
    Mede o consumo de memória durante o bloco executado.

    O contexto liga o ``tracemalloc`` se ele não estiver ativo (e desliga ao
    final, quando foi ele quem ligou) — assim o bloco pode ser usado isolado,
    sem a auditoria completa. A medição é preenchida ao final do bloco.

    Args:
        rotulo (str): Nome do trecho medido (função ou etapa).

    Yields:
        MedicaoMemoria: Medição (delta, pico, RSS e alocações) do trecho.
    """
    ligado_por_aqui = _ligar_tracemalloc()
    global _PROFUNDIDADE
    aninhada = _PROFUNDIDADE > 0
    _PROFUNDIDADE += 1
    try:
        if not aninhada:
            # Só a medição mais externa zera o pico: assim uma medição
            # aninhada não corrompe o pico da medição que a contém.
            _resetar_pico()
        instantaneo_inicial = tracemalloc.take_snapshot()
        memoria_inicial = tracemalloc.get_traced_memory()[0]
        inicio = time.perf_counter()
        medicao = MedicaoMemoria(rotulo=rotulo, memoria_inicial=memoria_inicial)
        try:
            yield medicao
        finally:
            _PROFUNDIDADE -= 1
            medicao.duracao = time.perf_counter() - inicio
            memoria_final, pico = tracemalloc.get_traced_memory()
            medicao.delta = memoria_final - memoria_inicial
            medicao.pico = pico
            medicao.rss = memoria_rss()
            medicao.alocacoes = _top_alocacoes(instantaneo_inicial)
            if _AUDITORIA_ATIVA:
                _MEDICOES_ATIVAS.append(medicao)
    finally:
        if ligado_por_aqui:
            tracemalloc.stop()


def medir_memoria(funcao: F | None = None, *, rotulo: str | None = None) -> Any:
    """
    Decorador que mede a memória alocada por uma função.

    Fora de uma auditoria, o decorador custa apenas uma consulta a uma
    variável global e repassa a chamada sem qualquer medição — a produção
    não sente o efeito. Durante a auditoria, a medição entra no relatório.

    Pode ser usado direto (``@medir_memoria``) ou com rótulo próprio
    (``@medir_memoria(rotulo="download")``).

    Args:
        funcao (F | None): Função a instrumentar (uso direto do decorador).
        rotulo (str | None): Rótulo da medição; None usa o nome da função.

    Returns:
        Any: A função instrumentada ou o decorador, conforme o uso.
    """

    def instrumentar(alvo: F) -> F:
        nome = rotulo or getattr(alvo, "__qualname__", repr(alvo))

        @functools.wraps(alvo)
        def envolvida(*args: Any, **kwargs: Any) -> Any:
            if not _AUDITORIA_ATIVA:
                return alvo(*args, **kwargs)
            with medidor_memoria(nome):
                return alvo(*args, **kwargs)

        return envolvida  # type: ignore[return-value]

    if funcao is None:
        return instrumentar
    return instrumentar(funcao)


# ----------------------------------------------------------------------
# Auditoria completa
# ----------------------------------------------------------------------


@contextmanager
def auditoria_memoria(
    rotulo: str = "execucao",
    arquivo_saida: Path | str | None = None,
    quadros: int = QUADROS_PADRAO,
    imprimir: bool = True,
    salvar: bool = True,
) -> Iterator[AuditoriaMemoria]:
    """
    Audita a memória da execução e devolve o relatório consolidado.

    Enquanto este contexto está ativo, o decorador ``@medir_memoria`` e o
    bloco ``medidor_memoria`` registram suas medições e o relatório é
    impresso e (opcionalmente) salvo em JSON ao final do bloco.

    Args:
        rotulo (str): Nome da execução auditada.
        arquivo_saida (Path | str | None): Arquivo JSON do relatório; None
            usa ARQUIVO_RELATORIO_PADRAO (na pasta de execução).
        quadros (int): Quadros de pilha capturados pelo tracemalloc
            (25 equilibra precisão e sobrecarga).
        imprimir (bool): True imprime o relatório ao final.
        salvar (bool): True grava o relatório JSON.

    Yields:
        AuditoriaMemoria: Auditoria em andamento (o relatório completo fica
            disponível em ``auditoria.relatorio`` ao final do bloco).
    """
    auditoria = AuditoriaMemoria()

    global _AUDITORIA_ATIVA, _MEDICOES_ATIVAS
    auditoria_anterior_ativa = _AUDITORIA_ATIVA
    medicoes_anteriores = _MEDICOES_ATIVAS
    _AUDITORIA_ATIVA = True
    _MEDICOES_ATIVAS = []

    ligado_por_aqui = _ligar_tracemalloc(quadros=quadros)
    gc.collect()
    inicio = time.perf_counter()
    rotulo_inicio = datetime.now().isoformat(timespec="seconds")
    memoria_inicial = tracemalloc.get_traced_memory()[0]
    rss_inicial = memoria_rss()
    try:
        yield auditoria
    finally:
        duracao = time.perf_counter() - inicio
        memoria_final = tracemalloc.get_traced_memory()[0]
        relatorio = RelatorioMemoria(
            rotulo=rotulo,
            inicio=rotulo_inicio,
            duracao=duracao,
            rss_inicial=rss_inicial,
            rss_final=memoria_rss(),
            pico_rss=pico_rss(),
            memoria_inicial=memoria_inicial,
            memoria_final=memoria_final,
            medicoes=list(_MEDICOES_ATIVAS),
        )
        _AUDITORIA_ATIVA = auditoria_anterior_ativa
        _MEDICOES_ATIVAS = medicoes_anteriores

        if salvar:
            destino = Path(
                arquivo_saida
                if arquivo_saida is not None
                else ARQUIVO_RELATORIO_PADRAO
            ).expanduser()
            if salvar_relatorio_json(relatorio, destino):
                relatorio.arquivo = destino

        auditoria.relatorio = relatorio
        if imprimir:
            imprimir_relatorio(relatorio)
        if ligado_por_aqui:
            # O rastreio só é desligado quando esta auditoria o ligou: sem
            # isso, o processo continuaria pagando a Sobrecarga do
            # tracemalloc pelo resto da vida.
            tracemalloc.stop()


# ----------------------------------------------------------------------
# Apresentação do relatório
# ----------------------------------------------------------------------


def imprimir_relatorio(relatorio: RelatorioMemoria, saida: Any = None) -> None:
    """
    Imprime o relatório de memória no terminal, de forma estruturada.

    Args:
        relatorio (RelatorioMemoria): Relatório a exibir.
        saida (Any): Stream de saída (padrão: ``sys.stdout``).
    """
    fluxo = saida if saida is not None else sys.stdout
    print("", file=fluxo)
    print("=== AUDITORIA DE MEMÓRIA (tracemalloc) ===", file=fluxo)
    print(
        f"execução: {relatorio.rotulo} | início: {relatorio.inicio} | "
        f"duração: {relatorio.duracao:.2f} s",
        file=fluxo,
    )
    print(
        f"python: {platform.python_version()} | pid: {os.getpid()} | "
        f"RSS: {formatar_bytes(relatorio.rss_inicial)} -> "
        f"{formatar_bytes(relatorio.rss_final)} "
        f"(pico do processo: {formatar_bytes(relatorio.pico_rss)})",
        file=fluxo,
    )
    print(
        f"memória rastreada: {formatar_bytes(relatorio.memoria_inicial)} -> "
        f"{formatar_bytes(relatorio.memoria_final)} "
        f"(retenção: {formatar_bytes(relatorio.retencao)})",
        file=fluxo,
    )

    if not relatorio.medicoes:
        print("nenhuma medição registrada.", file=fluxo)
    for indice, medicao in enumerate(relatorio.medicoes, start=1):
        print("", file=fluxo)
        print(
            f"[{indice}] {medicao.rotulo}  "
            f"delta: {medicao.delta:+} B ({formatar_bytes(medicao.delta)})  "
            f"pico: {formatar_bytes(medicao.pico_delta)}  "
            f"duração: {medicao.duracao:.2f} s",
            file=fluxo,
        )
        for alocacao in medicao.alocacoes:
            print(
                f"      {alocacao.origem}  {alocacao.tamanho:+} B "
                f"({formatar_bytes(alocacao.tamanho)}, "
                f"{alocacao.contagem:+d} objetos)",
                file=fluxo,
            )

    print("", file=fluxo)
    print("--- RESUMO (maiores deltas) ---", file=fluxo)
    ordenadas = sorted(relatorio.medicoes, key=lambda m: m.delta, reverse=True)
    for medicao in ordenadas[:10]:
        print(
            f"  {medicao.rotulo:<44.44s} {medicao.delta:+} B "
            f"({formatar_bytes(medicao.delta)})  "
            f"pico {formatar_bytes(medicao.pico_delta)}",
            file=fluxo,
        )
    if relatorio.arquivo is not None:
        print(f"\nrelatório JSON salvo em: {relatorio.arquivo}", file=fluxo)


def salvar_relatorio_json(relatorio: RelatorioMemoria, caminho: Path | str) -> bool:
    """
    Grava o relatório em JSON (log leve, legível por qualquer editor).

    Args:
        relatorio (RelatorioMemoria): Relatório a salvar.
        caminho (Path | str): Arquivo de destino.

    Returns:
        bool: True quando o arquivo foi gravado; False em caso de erro.
    """
    destino = Path(caminho).expanduser()
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(
            json.dumps(relatorio.para_dicionario(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        return False
    return True


# ----------------------------------------------------------------------
# Apoio interno
# ----------------------------------------------------------------------


def _ligar_tracemalloc(quadros: int = QUADROS_PADRAO) -> bool:
    """
    Liga o rastreio de alocações, se ainda não estiver ligado.

    Args:
        quadros (int): Quadros de pilha capturados.

    Returns:
        bool: True quando esta chamada ligou o rastreio.
    """
    if tracemalloc.is_tracing():
        return False
    tracemalloc.start(quadros)
    return True


def _resetar_pico() -> None:
    """Zera o pico do tracemalloc para medir o pico do trecho atual."""
    try:
        tracemalloc.reset_peak()
    except AttributeError:  # pragma: no cover - Python < 3.9.
        pass


def _top_alocacoes(
    instantaneo_inicial: tracemalloc.Snapshot,
    limite: int = ALOCACOES_POR_MEDICAO,
) -> tuple[AlocacaoMemoria, ...]:
    """
    Lista as alocações que mais cresceram desde o snapshot inicial.

    Args:
        instantaneo_inicial (tracemalloc.Snapshot): Snapshot do início.
        limite (int): Quantidade máxima de alocações devolvidas.

    Returns:
        tuple[AlocacaoMemoria, ...]: Alocações ordenadas por tamanho.
    """
    try:
        comparacao = tracemalloc.take_snapshot().compare_to(
            instantaneo_inicial, "lineno"
        )
    except (RuntimeError, MemoryError):  # pragma: no cover - ambiente限制了.
        return ()

    alocacoes: list[AlocacaoMemoria] = []
    for diferenca in comparacao:
        if diferenca.size_diff <= 0 or not diferenca.traceback:
            continue
        quadro = diferenca.traceback[0]
        alocacoes.append(
            AlocacaoMemoria(
                arquivo=str(quadro.filename),
                linha=quadro.lineno,
                tamanho=diferenca.size_diff,
                contagem=diferenca.count_diff,
            )
        )
        if len(alocacoes) >= limite:
            break
    return tuple(alocacoes)


# ----------------------------------------------------------------------
# Execução sob demanda: python -m media_para_texto.core.memoria -- <comando>
# ----------------------------------------------------------------------


def _executar_comando(comando: list[str]) -> int:
    """
    Executa um comando Python no próprio processo (para o tracemalloc ver).

    Args:
        comando (list[str]): Comando (script .py e seus argumentos).

    Returns:
        int: Código de saída do script.
    """
    import runpy

    script = comando[0]
    argumentos_anteriores = sys.argv
    sys.argv = list(comando)
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1
    finally:
        sys.argv = argumentos_anteriores
    return 0


def _executar_comando_externo(comando: list[str]) -> int:
    """
    Executa um comando externo (não Python) em um processo separado.

    Args:
        comando (list[str]): Comando e argumentos.

    Returns:
        int: Código de saída do comando.
    """
    import subprocess

    return subprocess.run(comando, check=False).returncode


def _resolver_script_python(comando: list[str]) -> list[str] | None:
    """
    Descobre se o comando é um script Python (para rodar no próprio processo).

    Aceita "script.py ..." e "python script.py ..." (qualquer interpretador
    cujo nome comece por "python").

    Args:
        comando (list[str]): Comando informado pelo usuário.

    Returns:
        list[str] | None: Argumentos do script (sem o interpretador) ou None
            quando o comando não é um script Python.
    """
    if not comando:
        return None
    if comando[0].endswith(".py"):
        return list(comando)
    nome = Path(comando[0]).name.lower()
    if nome.startswith("python") and len(comando) > 1 and comando[1].endswith(".py"):
        return list(comando[1:])
    return None


def main(argv: list[str] | None = None) -> int:
    """
    Ponto de entrada do auditor de memória ("sob demanda").

    Uso:
        python -m media_para_texto.core.auditoria -- python main.py --arquivo x.mp4

    O script Python indicado é executado no próprio processo (o tracemalloc
    enxerga todas as alocações); comandos não Python rodam em um processo
    separado e o relatório mostra o pico de RSS do filho.

    Args:
        argv (list[str] | None): Argumentos (padrão: sys.argv[1:]).

    Returns:
        int: Código de saída do comando auditado.
    """
    argumentos = sys.argv[1:] if argv is None else list(argv)
    if "--" not in argumentos:
        print(
            "uso: python -m media_para_texto.core.auditoria -- <comando> [args...]",
            file=sys.stderr,
        )
        return 2

    separador = argumentos.index("--")
    comando = argumentos[separador + 1 :]
    if not comando:
        print("nenhum comando informado após '--'.", file=sys.stderr)
        return 2

    arquivo_saida = Path.cwd() / ARQUIVO_RELATORIO_PADRAO
    with auditoria_memoria(
        rotulo=" ".join(comando[:2]), arquivo_saida=arquivo_saida
    ):
        script = _resolver_script_python(comando)
        if script is not None:
            codigo = _executar_comando(script)
        else:
            codigo = _executar_comando_externo(comando)
    return codigo
