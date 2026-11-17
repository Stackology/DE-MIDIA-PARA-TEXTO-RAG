"""
Orquestração do pipeline: extração -> transcrição -> arquivos de saída.

Coordena os módulos independentes (FFmpeg, motor STT, geradores Markdown/SRT)
para processar um arquivo ou um lote de mídias. É a camada reutilizável por
diferentes frentes (CLI, GUI, automações), sem depender de apresentação.
"""

from __future__ import annotations

import gc
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from media_para_texto.core.caminhos import nome_seguro
from media_para_texto.core.ingestao import (
    ErroIngestao,
    limite_midia_bytes,
    validar_arquivo,
)
from media_para_texto.core.memoria import medir_memoria
from media_para_texto.extracao import (
    EXTENSOES_SUPORTADAS,
    ErroExtracao,
    e_midia_suportada,
    extrair_audio,
    obter_duracao,
    tem_fluxo_video,
)
from media_para_texto.legenda import (
    EXTENSAO_VIDEO_SAIDA,
    SUFIXO_VIDEO_LEGENDADO,
    ErroLegenda,
    queimar_legendas,
)
from media_para_texto.saida import (
    agrupar_segmentos,
    construir_metadados,
    gerar_markdown,
    gerar_srt,
    gravar_arquivo_texto,
)
from media_para_texto.transcricao import (
    ErroMotor,
    MotorTranscricao,
    ResultadoTranscricao,
)


@dataclass
class OpcoesSaida:
    """
    Parâmetros de saída do pipeline.

    Atributos:
        destino (Path | None): Pasta de destino dos .md/.srt. None grava ao lado
            de cada arquivo de origem.
        segundos_bloco (int): Duração alvo de cada bloco "[MM:SS]" no Markdown.
        caracteres_bloco (int): Tamanho de texto alvo de cada bloco.
        gerar_srt (bool): Se True, gera também o arquivo de legendas .srt.
        legendar (bool): Se True, queima a legenda no vídeo (gera .mp4 legendado).
            Mídias sem fluxo de vídeo recebem apenas um aviso (impossível queimar).
        sobrescrever (bool): Se True, reprocessa arquivos cujo .md já exista.
            Padrão False (permite retomar lotes longos sem retrabalho).
        incluir_data (bool): Se True, inclui a data de geração no cabeçalho.
        verbose (bool): Se True, repassa a saída de diagnóstico do FFmpeg.
    """

    destino: Path | None = None
    segundos_bloco: int = 30
    caracteres_bloco: int = 500
    gerar_srt: bool = True
    legendar: bool = False
    sobrescrever: bool = False
    incluir_data: bool = False
    verbose: bool = False


@dataclass
class RelatorioProcessamento:
    """
    Resultado do processamento de uma mídia.

    Atributos:
        origem (Path): Arquivo de mídia processado.
        status (str): "ok", "pulado" ou "erro".
        caminho_md (Path | None): Arquivo Markdown gerado/existente, se aplicável.
        caminho_srt (Path | None): Arquivo SRT gerado, se aplicável.
        caminho_video_legendado (Path | None): Vídeo MP4 com legenda queimada, se aplicável.
        idioma (str | None): Código ISO do idioma detectado.
        duracao_midia (float | None): Duração da mídia em segundos.
        segundos_gastos (float): Tempo de processamento (0 quando pulado).
        erro (str | None): Mensagem de erro quando status == "erro".
        aviso (str | None): Aviso não fatal (ex.: --legendar em mídia sem vídeo).
    """

    origem: Path
    status: str
    caminho_md: Path | None = None
    caminho_srt: Path | None = None
    caminho_video_legendado: Path | None = None
    idioma: str | None = None
    duracao_midia: float | None = None
    segundos_gastos: float = 0.0
    erro: str | None = None
    aviso: str | None = None


def _caminho_saida_livre(
    destino: Path,
    origem: Path,
    caminhos_reservados: set[Path],
) -> tuple[Path, bool]:
    """
    Calcula o caminho de saída .md de uma origem, evitando colisões.

    Regras: nome base = nome do arquivo original sem extensão, higienizado
    (fonte não confiável: pode conter caracteres de controle). Quando outro
    arquivo do mesmo lote já reservou esse nome (ex.: "video.mp4" e "video.mkv"
    na mesma pasta), anexa sufixos numéricos determinísticos (_2, _3, ...).

    Args:
        destino (Path): Pasta de destino.
        origem (Path): Arquivo de origem.
        caminhos_reservados (set[Path]): Caminhos já reservidos neste lote.

    Returns:
        tuple[Path, bool]: Par (caminho .md, já_existe_no_disco).
    """
    nome_base = nome_seguro(origem.stem)
    caminho = destino / f"{nome_base}.md"
    sufixo = 1
    while caminho in caminhos_reservados:
        sufixo += 1
        caminho = destino / f"{nome_base}_{sufixo}.md"
    return caminho, caminho.exists()


@medir_memoria
def processar_arquivo(
    origem: Path,
    motor: MotorTranscricao,
    opcoes: OpcoesSaida,
    caminhos_reservados: set[Path] | None = None,
    ao_progresso: Callable[[float], None] | None = None,
) -> RelatorioProcessamento:
    """
    Processa uma única mídia: extrai áudio, transcreve e grava .md (+ .srt).

    Fluxo: a entrada passa pela barreira Zero Trust (``core.ingestao``);
    FFmpeg normaliza o áudio em WAV mono 16 kHz em diretório temporário
    (removido ao final), o motor STT transcreve e os geradores de saída gravam
    os arquivos definitivos na pasta de destino. Rejeições da barreira viram
    relatório com status "erro" (nunca exceção para o chamador).

    A função é instrumentada com ``@medir_memoria``: durante uma auditoria
    (``--auditar-memoria``) o consumo de memória deste passo é medido e
    entra no relatório; fora dela, o custo é nulo.

    Args:
        origem (Path): Arquivo de mídia (vídeo ou áudio) suportado.
        motor (MotorTranscricao): Motor STT já carregado.
        opcoes (OpcoesSaida): Parâmetros de saída e blocos.
        caminhos_reservados (set[Path] | None): Caminhos reservados no lote
            corrente (controle interno de colisão de nomes). Padrão None.
        ao_progresso (Callable[[float], None] | None): Callback opcional de
            progresso da transcrição (fração de 0 a 1). Padrão None.

    Returns:
        RelatorioProcessamento: Relatório com status, caminhos gerados e erro.
    """
    reservados = caminhos_reservados if caminhos_reservados is not None else set()

    if not e_midia_suportada(origem):
        return RelatorioProcessamento(
            origem=origem,
            status="erro",
            erro=(
                f"Extensão não suportada: '{origem.suffix or '(sem extensão)'}'. "
                "Formatos aceitos: vídeo (mp4, mkv, mov...) e áudio (mp3, wav, flac...)."
            ),
        )

    # Barreira Zero Trust: só chega ao FFmpeg/motor o arquivo que passou por
    # contenção de caminho, teto de tamanho e conferência de magic bytes.
    try:
        origem_validada = validar_arquivo(
            origem,
            extensoes=EXTENSOES_SUPORTADAS,
            limite_bytes=limite_midia_bytes(),
        )
    except ErroIngestao as exc:
        return RelatorioProcessamento(origem=origem, status="erro", erro=str(exc))

    destino = opcoes.destino or origem_validada.parent
    try:
        destino.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return RelatorioProcessamento(
            origem=origem, status="erro", erro=f"Pasta de destino inacessível: {exc}"
        )

    # Reserva o nome ANTES de transcrever: evita que dois arquivos com o mesmo
    # nome base (ex.: aula.mp4 e aula.mkv) disputem o mesmo .md no lote.
    caminho_md, ja_existe = _caminho_saida_livre(destino, origem_validada, reservados)
    reservados.add(caminho_md)

    if ja_existe and not opcoes.sobrescrever:
        return RelatorioProcessamento(
            origem=origem,
            status="pulado",
            caminho_md=caminho_md,
            erro=None,
        )

    inicio_processamento = time.perf_counter()

    # A extração e o motor trabalham sobre um WAV temporário; ao sair do bloco
    # with o diretório é removido, sem deixar resíduos no disco.
    with tempfile.TemporaryDirectory(prefix="media_para_texto_") as pasta_temporaria:
        caminho_wav = Path(pasta_temporaria) / "audio.wav"

        try:
            extrair_audio(origem_validada, caminho_wav, verbose=opcoes.verbose)
            if ao_progresso is not None:
                ao_progresso(0.0)
                resultado: ResultadoTranscricao = motor.transcrever(
                    caminho_wav, ao_progresso=ao_progresso
                )
            else:
                resultado = motor.transcrever(caminho_wav)
        except (ErroExtracao, ErroMotor) as exc:
            return RelatorioProcessamento(
                origem=origem,
                status="erro",
                erro=str(exc),
                segundos_gastos=time.perf_counter() - inicio_processamento,
            )

    duracao_midia = obter_duracao(origem_validada)
    blocos = agrupar_segmentos(
        resultado.segmentos,
        segundos_bloco=opcoes.segundos_bloco,
        caracteres_bloco=opcoes.caracteres_bloco,
    )
    metadados = construir_metadados(
        resultado=resultado,
        duracao_midia=duracao_midia,
        motor=motor.nome,
        modelo=motor.modelo,
        dispositivo=motor.dispositivo,
        tarefa=motor.tarefa,
        incluir_data=opcoes.incluir_data,
    )

    conteudo_md = gerar_markdown(origem.name, blocos, metadados)
    try:
        gravar_arquivo_texto(caminho_md, conteudo_md)
    except OSError as exc:
        return RelatorioProcessamento(
            origem=origem,
            status="erro",
            erro=f"Falha ao gravar '{caminho_md}': {exc}",
            segundos_gastos=time.perf_counter() - inicio_processamento,
        )

    # O SRT é gerado quando pedido, e também quando --legendar estiver ativo
    # (a legenda queimada é renderizada a partir dele).
    caminho_srt: Path | None = None
    if opcoes.gerar_srt or opcoes.legendar:
        caminho_srt = caminho_md.with_suffix(".srt")
        try:
            gravar_arquivo_texto(caminho_srt, gerar_srt(resultado.segmentos))
        except OSError as exc:
            return RelatorioProcessamento(
                origem=origem,
                status="erro",
                caminho_md=caminho_md,
                erro=f"Falha ao gravar '{caminho_srt}': {exc}",
                segundos_gastos=time.perf_counter() - inicio_processamento,
            )

    # Queima da legenda no vídeo: só é possível quando a mídia tem imagem.
    # Falhas aqui não invalidam a transcrição — viram aviso no relatório.
    caminho_video_legendado: Path | None = None
    aviso: str | None = None
    if opcoes.legendar:
        if tem_fluxo_video(origem_validada):
            try:
                # Usa o mesmo nome base do .md (já único no lote) para o vídeo.
                caminho_video_legendado = caminho_md.with_name(
                    caminho_md.stem + SUFIXO_VIDEO_LEGENDADO + EXTENSAO_VIDEO_SAIDA
                )
                queimar_legendas(
                    origem_validada,
                    caminho_srt or caminho_md.with_suffix(".srt"),
                    caminho_video_legendado,
                    verbose=opcoes.verbose,
                )
            except ErroLegenda as exc:
                caminho_video_legendado = None
                aviso = str(exc)
        else:
            aviso = (
                "mídia sem fluxo de vídeo: legenda não queimada "
                "(apenas o arquivo .srt foi gerado)"
            )

    return RelatorioProcessamento(
        origem=origem,
        status="ok",
        caminho_md=caminho_md,
        caminho_srt=caminho_srt,
        caminho_video_legendado=caminho_video_legendado,
        idioma=resultado.idioma,
        duracao_midia=duracao_midia,
        segundos_gastos=time.perf_counter() - inicio_processamento,
        aviso=aviso,
    )


def processar_lote(
    origens: list[Path],
    motor: MotorTranscricao,
    opcoes: OpcoesSaida,
) -> list[RelatorioProcessamento]:
    """
    Processa uma lista de mídias em sequência com o mesmo motor carregado.

    Args:
        origens (list[Path]): Arquivos a processar (ordem dada pelo chamador).
        motor (MotorTranscricao): Motor STT já carregado (compartilhado pelo lote).
        opcoes (OpcoesSaida): Parâmetros de saída.

    Returns:
        list[RelatorioProcessamento]: Relatórios na mesma ordem das origens.
    """
    reservados: set[Path] = set()
    relatorios: list[RelatorioProcessamento] = []
    for origem in origens:
        relatorios.append(
            processar_arquivo(origem, motor, opcoes, caminhos_reservados=reservados)
        )
        # Coleta imediata entre itens: libera buffers do FFmpeg, do WAV e do
        # motor antes de iniciar a próxima mídia (importante em lotes longos
        # rodando em notebook/iGPU, onde cada centena de MB conta).
        gc.collect()
    motor.fechar()
    return relatorios
