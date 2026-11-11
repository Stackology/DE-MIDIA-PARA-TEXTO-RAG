"""
Execução do pipeline em segundo plano para a interface gráfica.

Ponte entre a camada de visualização e o backend: conhece apenas as funções
públicas já existentes (baixar_midia, criar_motor, processar_arquivo...) e
as chama a partir de um fio próprio, para que a janela nunca congele durante
download e transcrição. Nenhum widget vive aqui — o progresso é reportado
por callbacks injetados, que a janela converte em atualizações de tela (e
que os testes inspecionam diretamente, sem interface alguma).
"""

from __future__ import annotations

import argparse
import threading
from collections.abc import Callable
from pathlib import Path

from media_para_texto.cli.coleta import PASTA_DOWNLOADS, normalizar_idioma
from media_para_texto.download import (
    ErroDownload,
    baixar_midia,
    baixar_midia_apenas_audio,
)
from media_para_texto.gui.formatos import TIPO_AUDIO, FormatoMidia
from media_para_texto.hardware import detectar_ambiente
from media_para_texto.pipeline import OpcoesSaida, processar_arquivo
from media_para_texto.transcricao import ErroMotor, OpcoesMotor, criar_motor

# Pasta padrão de saída da GUI (mesma convenção do fluxo entrada/transcricoes
# do converter.sh); downloads seguem para a pasta da CLI (temp_downloads).
PASTA_TRANSCRICOES = Path("transcricoes")

# Faixas da barra de progresso (fração de 0 a 1 por etapa do pipeline):
# download até 35%, carga do motor até 40%, transcrição até 95% e o restante
# para leitura/gravação dos .md.
FIM_DOWNLOAD = 0.35
FIM_MOTOR = 0.40
FIM_TRANSCRICAO = 0.95


class ErroEntradaInvalida(ValueError):
    """Entrada do usuário rejeitada pela validação (ex.: idioma inválido)."""


class _ParserDeErros(argparse.ArgumentParser):
    """Parser que levanta exceção em vez de encerrar o programa.

    Adapta normalizar_idioma (que reporta erros via parser.error, padrão da
    CLI) ao contexto da GUI, onde um erro de entrada não pode terminar o
    processo: a exceção é capturada pela janela e exibida ao usuário.
    """

    def error(self, mensagem: str) -> None:
        raise ErroEntradaInvalida(mensagem)


def validar_idioma(valor: str) -> str | None:
    """
    Valida o idioma informado na interface (mesma regra da CLI).

    Reaproveita normalizar_idioma para manter uma única fonte de verdade:
    os códigos aceitos pela GUI e pela linha de comando são sempre os mesmos.

    Args:
        valor (str): Texto digitado (ex.: "pt", "PT" ou "auto").

    Returns:
        str | None: Código ISO minúsculo, ou None quando "auto" (detecção
            automática pelo modelo).

    Raises:
        ErroEntradaInvalida: Se o valor não for um código ISO de 2 letras
            nem "auto".
    """
    return normalizar_idioma(valor, _ParserDeErros())


class ExecucaoPipeline:
    """
    Executa download + transcrição em um fio separado, notificando a interface.

    Orquestração equivalente à da CLI (detectar ambiente -> criar motor ->
    processar cada mídia -> fechar motor), porém dirigida por callbacks:
    ao_progresso recebe mensagens de andamento, ao_avanco a fração concluída
    (0 a 1) com a etapa corrente, ao_concluir o texto das transcrições e seus
    caminhos, ao_falhar a mensagem de erro. Os callbacks são chamados a partir
    do fio de trabalho — a janela é responsável por marshalar as atualizações
    de volta ao fio da interface.
    """

    def __init__(
        self,
        url: str,
        idioma: str | None,
        formato: FormatoMidia,
        ao_progresso: Callable[[str], None],
        ao_concluir: Callable[[str, list[Path]], None],
        ao_falhar: Callable[[str], None],
        ao_avanco: Callable[[float, str], None] | None = None,
    ) -> None:
        self._url = url
        self._idioma = idioma
        self._formato = formato
        self._ao_progresso = ao_progresso
        self._ao_concluir = ao_concluir
        self._ao_falhar = ao_falhar
        self._ao_avanco = ao_avanco
        self._fio: threading.Thread | None = None
        # Última fração de download repassada (evita inundar a interface com
        # as dezenas de hooks por segundo do yt-dlp).
        self._ultima_fracao_download = 0.0

    @property
    def em_execucao(self) -> bool:
        """bool: Se a execução iniciada por iniciar() ainda está em andamento."""
        return self._fio is not None and self._fio.is_alive()

    def iniciar(self) -> threading.Thread:
        """
        Executa o pipeline em um fio daemon (não bloqueia a interface).

        Returns:
            threading.Thread: Fio criado e iniciado; é daemon, portanto morre
                junto com o processo se a janela for fechada durante o
                processamento.
        """
        self._fio = threading.Thread(
            target=self.executar, name="pipeline-gui", daemon=True
        )
        self._fio.start()
        return self._fio

    def executar(self) -> None:
        """
        Executa o fluxo completo (baixar -> transcrever -> notificar).

        Bloqueante por natureza (download e transcrição levam minutos): a
        janela o invoca via iniciar(), fora do fio da interface. Erros são
        sempre convertidos em ao_falhar — a GUI não pode travar com o botão
        desabilitado por uma exceção não tratada no fio de trabalho.
        """
        try:
            texto, caminhos, erros = self._processar()
        except ErroDownload as exc:
            self._ao_falhar(f"Falha no download: {exc}")
            return
        except ErroMotor as exc:
            self._ao_falhar(f"Erro de configuração do motor: {exc}")
            return
        except OSError as exc:
            self._ao_falhar(f"Falha de leitura/gravação: {exc}")
            return
        except Exception as exc:  # Fronteira da GUI: nenhum erro escapa vivo.
            self._ao_falhar(f"Erro inesperado ({type(exc).__name__}): {exc}")
            return

        if erros:
            self._ao_falhar("\n".join(erros))
            return
        self._ao_concluir(texto, caminhos)

    def _processar(self) -> tuple[str, list[Path], list[str]]:
        """
        Baixa as mídias, transcreve cada uma e lê os .md gerados.

        Returns:
            tuple[str, list[Path], list[str]]: Tripla (texto concatenado das
                transcrições, caminhos dos .md, mensagens de erro por mídia —
                vazia quando todas são processadas ou puladas por já existirem).
        """
        mensagem_download = "Baixando mídia..."
        self._ao_progresso(mensagem_download)
        self._informar_avanco(0.0, mensagem_download)

        # O formato escolhido na GUI decide a função de download e o formato
        # final do arquivo (o áudio/vídeo baixado é o que será transcrito).
        if self._formato.tipo == TIPO_AUDIO:
            midias = baixar_midia_apenas_audio(
                self._url,
                PASTA_DOWNLOADS,
                formato_audio=self._formato.extensao,
                ao_progresso=self._ao_baixar,
            )
        else:
            midias = baixar_midia(
                self._url,
                PASTA_DOWNLOADS,
                formato_video=self._formato.extensao,
                ao_progresso=self._ao_baixar,
            )
        mensagem_baixado = f"{len(midias)} mídia(s) baixada(s) em '{PASTA_DOWNLOADS}'."
        self._ao_progresso(mensagem_baixado)
        self._informar_avanco(FIM_DOWNLOAD, mensagem_baixado)

        # A detecção consulta o driver da GPU e o CTranslate2, e o carregamento
        # do modelo move GBs de pesos: tudo fora do fio da interface.
        self._ao_progresso("Detectando hardware e carregando o motor de transcrição...")
        self._informar_avanco(FIM_DOWNLOAD, "Carregando o motor de transcrição...")
        ambiente = detectar_ambiente()
        motor = criar_motor(OpcoesMotor(idioma=self._idioma), ambiente)
        self._informar_avanco(FIM_MOTOR, "Transcrevendo...")

        opcoes = OpcoesSaida(destino=PASTA_TRANSCRICOES)
        reservados: set[Path] = set()
        textos: list[str] = []
        caminhos: list[Path] = []
        erros: list[str] = []
        total = len(midias)
        faixa_por_midia = (FIM_TRANSCRICAO - FIM_MOTOR) / max(total, 1)
        try:
            for indice, midia in enumerate(midias, start=1):
                mensagem = f"Transcrevendo ({indice}/{total}): {midia.name}"
                self._ao_progresso(mensagem)
                inicio_faixa = FIM_MOTOR + (indice - 1) * faixa_por_midia
                self._informar_avanco(inicio_faixa, mensagem)

                def progresso_da_midia(
                    fracao: float,
                    _mensagem: str = mensagem,
                    _inicio: float = inicio_faixa,
                    _faixa: float = faixa_por_midia,
                ) -> None:
                    """Mapeia a fração da mídia para a faixa da transcrição."""
                    self._informar_avanco(_inicio + fracao * _faixa, _mensagem)

                relatorio = processar_arquivo(
                    midia,
                    motor,
                    opcoes,
                    caminhos_reservados=reservados,
                    ao_progresso=progresso_da_midia,
                )
                if relatorio.status == "erro" or relatorio.caminho_md is None:
                    erros.append(
                        f"{midia.name}: {relatorio.erro or 'nenhuma saída gerada'}"
                    )
                    continue
                caminhos.append(relatorio.caminho_md)
                textos.append(relatorio.caminho_md.read_text(encoding="utf-8"))
        finally:
            motor.fechar()

        self._informar_avanco(1.0, "Concluído.")
        return "\n\n---\n\n".join(textos), caminhos, erros

    def _ao_baixar(self, fracao: float) -> None:
        """
        Converte a fração baixada pelo yt-dlp para a faixa do download.

        Args:
            fracao (float): Fração do arquivo corrente já baixada (0 a 1).
        """
        if fracao - self._ultima_fracao_download < 0.01 and fracao < 1.0:
            return  # Variação imperceptível: não vale atualizar a tela.
        self._ultima_fracao_download = fracao
        self._informar_avanco(
            FIM_DOWNLOAD * min(max(fracao, 0.0), 1.0), "Baixando mídia..."
        )

    def _informar_avanco(self, fracao: float, mensagem: str) -> None:
        """
        Reporta a fração concluída à interface (quando há callback).

        Args:
            fracao (float): Fração concluída (0 a 1; recortada ao intervalo).
            mensagem (str): Etapa corrente (ex.: "Transcrevendo (1/1): a.mp3").
        """
        if self._ao_avanco is not None:
            self._ao_avanco(min(max(fracao, 0.0), 1.0), mensagem)
