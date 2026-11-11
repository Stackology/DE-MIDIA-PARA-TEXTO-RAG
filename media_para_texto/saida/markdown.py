"""
Geração do documento Markdown (.md) de transcrição.

Estrutura: título com o nome do arquivo original, metadados (idioma
detectado, duração, motor e modelo) e a transcrição em blocos
"[MM:SS] texto". Funções puras: mesmas entradas, mesma saída.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from media_para_texto.saida.blocos import Bloco
from media_para_texto.saida.timestamps import formatar_duracao, formatar_timestamp_mmss
from media_para_texto.transcricao.base import ResultadoTranscricao
from media_para_texto.utils import nome_idioma
from media_para_texto.versao import __versao__


@dataclass
class MetadadosTranscricao:
    """
    Metadados exibidos no cabeçalho do Markdown gerado.

    Atributos:
        idioma (str | None): Código ISO do idioma detectado.
        confianca_idioma (float | None): Probabilidade da detecção (0 a 1).
        duracao_midia (float | None): Duração da mídia original em segundos.
        motor (str): Nome do motor utilizado (ex.: "faster-whisper").
        modelo (str): Modelo utilizado (nome ou caminho).
        dispositivo (str): Dispositivo de execução ("cuda" ou "cpu").
        tarefa (str): "transcrever" ou "traduzir".
        data_geracao (date | None): Data da geração, quando o usuário optar por
            incluí-la (padrão None para manter a saída determinística).
    """

    idioma: str | None = None
    confianca_idioma: float | None = None
    duracao_midia: float | None = None
    motor: str = ""
    modelo: str = ""
    dispositivo: str = "cpu"
    tarefa: str = "transcrever"
    data_geracao: date | None = None


def gerar_markdown(
    nome_arquivo_original: str,
    blocos: list[Bloco],
    metadados: MetadadosTranscricao,
    versao_software: str | None = None,
) -> str:
    """
    Compõe o conteúdo do arquivo Markdown de transcrição.

    Estrutura: título com o nome do arquivo original, metadados (idioma
    detectado, duração, motor e modelo) e a transcrição em blocos "[MM:SS] texto".

    Args:
        nome_arquivo_original (str): Nome (com extensão) do arquivo de origem.
        blocos (list[Bloco]): Blocos já agrupados a escrever.
        metadados (MetadadosTranscricao): Metadados para o cabeçalho.
        versao_software (str | None): Versão exibida na nota de rodapé; None
            usa a versão corrente do pacote (fonte única em versao.py).

    Returns:
        str: Conteúdo completo do Markdown em UTF-8.
    """
    versao = versao_software or __versao__
    linhas: list[str] = []
    linhas.append(f"# Transcrição — {nome_arquivo_original}")
    linhas.append("")
    linhas.append(f"- **Arquivo original:** `{nome_arquivo_original}`")

    if metadados.idioma:
        descricao_idioma = nome_idioma(metadados.idioma)
        linha_idioma = f"- **Idioma detectado:** {descricao_idioma} ({metadados.idioma})"
        if metadados.confianca_idioma is not None:
            linha_idioma += f" — confiança {round(metadados.confianca_idioma * 100)}%"
        linhas.append(linha_idioma)
    else:
        linhas.append("- **Idioma detectado:** desconhecido")

    if metadados.tarefa == "traduzir":
        linhas.append("- **Tarefa:** tradução (saída em inglês)")

    linhas.append(f"- **Duração da mídia:** {formatar_duracao(metadados.duracao_midia)}")
    linhas.append(
        f"- **Motor de transcrição:** {metadados.motor} "
        f"(dispositivo: {metadados.dispositivo}) — modelo `{metadados.modelo}`"
    )
    if metadados.data_geracao is not None:
        linhas.append(f"- **Gerado em:** {metadados.data_geracao.isoformat()}")

    linhas.append("")
    linhas.append("## Transcrição")
    linhas.append("")

    if blocos:
        for bloco in blocos:
            linhas.append(f"{formatar_timestamp_mmss(bloco.inicio)} {bloco.texto}")
            linhas.append("")
    else:
        linhas.append("_(Nenhuma fala detectada no áudio.)_")
        linhas.append("")

    linhas.append(
        f"<!-- Gerado localmente por media-para-texto v{versao} "
        "(execução determinística, sem nuvem e sem APIs externas). -->"
    )
    linhas.append("")
    return "\n".join(linhas)


def construir_metadados(
    resultado: ResultadoTranscricao,
    duracao_midia: float | None,
    motor: str,
    modelo: str,
    dispositivo: str,
    tarefa: str,
    incluir_data: bool = False,
) -> MetadadosTranscricao:
    """
    Monta os metadados da transcrição para o cabeçalho do Markdown.

    Args:
        resultado (ResultadoTranscricao): Resultado do motor STT (idioma e confiança).
        duracao_midia (float | None): Duração da mídia medida pelo ffprobe.
        motor (str): Nome do motor utilizado.
        modelo (str): Modelo utilizado.
        dispositivo (str): Dispositivo de execução ("cuda" ou "cpu").
        tarefa (str): "transcrever" ou "traduzir".
        incluir_data (bool): Se True, registra a data local de hoje no cabeçalho
            (torna a saída não determinística entre dias). Padrão False.

    Returns:
        MetadadosTranscricao: Metadados prontos para gerar o Markdown.
    """
    return MetadadosTranscricao(
        idioma=resultado.idioma,
        confianca_idioma=resultado.confianca_idioma,
        duracao_midia=duracao_midia if duracao_midia is not None else resultado.duracao_audio,
        motor=motor,
        modelo=modelo,
        dispositivo=dispositivo,
        tarefa=tarefa,
        data_geracao=date.today() if incluir_data else None,
    )
