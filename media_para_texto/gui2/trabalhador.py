"""
Execução do pipeline em segundo plano para a interface gráfica em Flet.

Ponte entre a camada de visualização e o backend: conhece apenas as funções
públicas já existentes (baixar_midia, criar_motor, processar_arquivo...) e
as chama a partir de um fio próprio, para que a janela nunca congele durante
download, transcrição e tradução. Nenhum widget vive aqui — o progresso é
reportado por callbacks injetados, que a janela converte em atualizações de
tela (e que os testes inspecionam diretamente, sem interface alguma).

Fluxo em duas passagens (a tradução é opcional):
    1. transcrição original com detecção automática de idioma -> .md em
       'transcricoes' (caixa "Transcrição Original");
    2. quando há idioma de destino, uma segunda passagem do Whisper gera o
       texto no idioma escolhido -> .md em 'traducoes' (caixa "Tradução
       Direta"). O destino "en" usa a tarefa nativa de tradução do Whisper;
       os demais usam a transcrição forçada no idioma de destino.

As escolhas de hardware do painel avançado (motor, dispositivo, precisão de
cálculo, modelo e núcleos da CPU) chegam aqui como ConfiguracaoAvancada e são
traduzidas em OpcoesMotor — os mesmos parâmetros aceitos pela CLI.
"""

from __future__ import annotations

import argparse
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from media_para_texto.cli.coleta import PASTA_DOWNLOADS, normalizar_idioma
from media_para_texto.configuracao import ConfiguracaoAvancada
from media_para_texto.download import (
    ErroDownload,
    baixar_midia,
    baixar_midia_apenas_audio,
)
from media_para_texto.extracao import ErroConversaoGif, converter_para_gif
from media_para_texto.gui2.formatos import TIPO_AUDIO, TIPO_GIF, FormatoMidia
from media_para_texto.hardware import detectar_ambiente
from media_para_texto.pipeline import OpcoesSaida, processar_arquivo
from media_para_texto.transcricao import ErroMotor, criar_motor

# Pasta padrão de saída da GUI (mesma convenção do fluxo entrada/transcricoes
# do converter.sh); downloads seguem para a pasta da CLI (temp_downloads).
PASTA_TRANSCRICOES = Path("transcricoes")
# Segunda saída da GUI: os .md/.srt com o texto no idioma de destino.
PASTA_TRADUCOES = Path("traducoes")
# Saída do modo GIF: os .gif convertidos a partir do vídeo baixado.
PASTA_MIDIAS = Path("midias")

# Faixas da barra de progresso (fração de 0 a 1 por etapa do pipeline):
# download até 35%, carga do motor até 40%, transcrição/tradução até 95% e o
# restante para leitura/gravação dos .md.
FIM_DOWNLOAD = 0.35
FIM_MOTOR = 0.40
FIM_TRANSCRICAO = 0.95
#: Fim da passagem original quando há tradução (metade da faixa de transcrição).
FIM_ORIGINAL_COM_TRADUCAO = (FIM_MOTOR + FIM_TRANSCRICAO) / 2
#: Fim da conversão no modo GIF (o restante fica para a mensagem final).
FIM_CONVERSAO_GIF = 0.98


@dataclass(frozen=True)
class ResultadoExecucao:
    """
    Resultado de uma execução da GUI: original, tradução e caminhos gravados.

    Atributos:
        texto_original (str): Conteúdo dos .md de transcrição (concatenados).
        texto_traducao (str | None): Conteúdo dos .md de tradução (concatenados);
            None quando nenhuma tradução foi gerada.
        caminhos_originais (list[Path]): .md de transcrição gravados.
        caminhos_traducao (list[Path]): .md de tradução gravados.
        aviso_traducao (str | None): Explicação quando a tradução não pôde ser
            gerada (ex.: motor indisponível), exibida no painel direito.
        caminhos_midias (list[Path]): .gif gerados no modo "GIF Animado".
    """

    texto_original: str
    texto_traducao: str | None
    caminhos_originais: list[Path] = field(default_factory=list)
    caminhos_traducao: list[Path] = field(default_factory=list)
    aviso_traducao: str | None = None
    caminhos_midias: list[Path] = field(default_factory=list)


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
    Executa download + transcrição + tradução em um fio separado.

    Orquestração equivalente à da CLI (detectar ambiente -> criar motor ->
    processar cada mídia -> fechar motor), porém dirigida por callbacks:
    ao_progresso recebe mensagens de andamento, ao_avanco a fração concluída
    (0 a 1) com a etapa corrente, ao_concluir o ResultadoExecucao (original,
    tradução e caminhos) e ao_falhar a mensagem de erro. Os callbacks são
    chamados a partir do fio de trabalho — a janela é responsável por
    marshalar as atualizações de volta ao fio da interface.
    """

    def __init__(
        self,
        url: str,
        idioma: str | None,
        formato: FormatoMidia,
        ao_progresso: Callable[[str], None],
        ao_concluir: Callable[[ResultadoExecucao], None],
        ao_falhar: Callable[[str], None],
        ao_avanco: Callable[[float, str], None] | None = None,
        idioma_traducao: str | None = None,
        configuracao: ConfiguracaoAvancada | None = None,
    ) -> None:
        """
        Configura a execução (o trabalho só começa em iniciar()/executar()).

        Args:
            url (str): Link da mídia a baixar.
            idioma (str | None): Idioma forçado na transcrição original; None
                (padrão da GUI) detecta automaticamente por mídia.
            formato (FormatoMidia): Opção do seletor de tipo de mídia.
            ao_progresso (Callable[[str], None]): Mensagens de andamento.
            ao_concluir (Callable[[ResultadoExecucao], None]): Conclusão.
            ao_falhar (Callable[[str], None]): Falha fatal.
            ao_avanco (Callable[[float, str], None] | None): Fração + etapa.
            idioma_traducao (str | None): Destino da tradução; None desliga a
                segunda passagem e deixa o painel direito reservado.
            configuracao (ConfiguracaoAvancada | None): Escolhas de motor,
                dispositivo, precisão, modelo e núcleos da CPU (painel
                avançado). None usa a configuração padrão (tudo automático).
        """
        self._url = url
        self._idioma = idioma
        self._formato = formato
        self._ao_progresso = ao_progresso
        self._ao_concluir = ao_concluir
        self._ao_falhar = ao_falhar
        self._ao_avanco = ao_avanco
        self._idioma_traducao = idioma_traducao
        self._configuracao = configuracao or ConfiguracaoAvancada()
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
        Executa o fluxo completo (baixar -> transcrever -> traduzir -> notificar).

        Bloqueante por natureza (download e transcrição levam minutos): a
        janela o invoca via iniciar(), fora do fio da interface. Erros são
        sempre convertidos em ao_falhar — a GUI não pode travar com o botão
        desabilitado por uma exceção não tratada no fio de trabalho.
        """
        try:
            resultado, erros = self._processar()
        except ErroDownload as exc:
            self._ao_falhar(f"Falha no download: {exc}")
            return
        except ErroMotor as exc:
            self._ao_falhar(f"Erro de configuração do motor: {exc}")
            return
        except ErroConversaoGif as exc:
            self._ao_falhar(f"Falha na conversão para GIF: {exc}")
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
        self._ao_concluir(resultado)

    def _processar(self) -> tuple[ResultadoExecucao, list[str]]:
        """
        Baixa as mídias, transcreve o original e (quando pedido) traduz.

        Returns:
            tuple[ResultadoExecucao, list[str]]: Resultado (textos e caminhos)
                e mensagens de erro por mídia — vazia quando todas são
                processadas.
        """
        # O modo GIF é uma conversão de mídia: baixa o vídeo e gera o .gif,
        # sem passar pelo motor de transcrição (um GIF não tem áudio).
        if self._formato.tipo == TIPO_GIF:
            return self._processar_gif()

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

        # A faixa de transcrição é dividida entre as duas passagens quando há
        # tradução; sem tradução, a passagem original ocupa a faixa inteira.
        fim_original = (
            FIM_TRANSCRICAO
            if self._idioma_traducao is None
            else FIM_ORIGINAL_COM_TRADUCAO
        )

        # A detecção consulta o driver da GPU e o CTranslate2, e o carregamento
        # do modelo move GBs de pesos: tudo fora do fio da interface.
        self._ao_progresso("Detectando hardware e carregando o motor de transcrição...")
        self._informar_avanco(FIM_DOWNLOAD, "Carregando o motor de transcrição...")
        ambiente = detectar_ambiente()
        motor = criar_motor(
            self._configuracao.para_opcoes_motor(self._idioma), ambiente
        )
        self._informar_avanco(FIM_MOTOR, "Transcrevendo...")

        # A GUI sempre reprocessa o que o usuário mandar: um .md antigo não
        # pode mascarar uma nova seleção de idioma/formato.
        opcoes = OpcoesSaida(destino=PASTA_TRANSCRICOES, sobrescrever=True)
        reservados: set[Path] = set()
        textos: list[str] = []
        caminhos: list[Path] = []
        idiomas: dict[Path, str | None] = {}
        erros: list[str] = []
        total = len(midias)
        faixa_por_midia = (fim_original - FIM_MOTOR) / max(total, 1)
        try:
            for indice, midia in enumerate(midias, start=1):
                mensagem = f"Transcrevendo original ({indice}/{total}): {midia.name}"
                self._ao_progresso(mensagem)
                inicio_faixa = FIM_MOTOR + (indice - 1) * faixa_por_midia
                self._informar_avanco(inicio_faixa, mensagem)

                relatorio = processar_arquivo(
                    midia,
                    motor,
                    opcoes,
                    caminhos_reservados=reservados,
                    ao_progresso=self._mapear_progresso(
                        inicio_faixa, faixa_por_midia, mensagem
                    ),
                )
                idiomas[midia] = relatorio.idioma
                if relatorio.status == "erro" or relatorio.caminho_md is None:
                    erros.append(
                        f"{midia.name}: {relatorio.erro or 'nenhuma saída gerada'}"
                    )
                    continue
                caminhos.append(relatorio.caminho_md)
                textos.append(relatorio.caminho_md.read_text(encoding="utf-8"))
        finally:
            motor.fechar()

        # Sem original válido não há o que exibir: a falha já encerra a execução
        # em executar(), então a segunda passagem seria trabalho perdido.
        if erros:
            texto_traducao: str | None = None
            caminhos_traducao: list[Path] = []
            aviso_traducao: str | None = None
        else:
            texto_traducao, caminhos_traducao, aviso_traducao = self._traduzir(
                midias, idiomas
            )

        self._informar_avanco(1.0, "Concluído.")
        return (
            ResultadoExecucao(
                texto_original="\n\n---\n\n".join(textos),
                texto_traducao=texto_traducao,
                caminhos_originais=caminhos,
                caminhos_traducao=caminhos_traducao,
                aviso_traducao=aviso_traducao,
            ),
            erros,
        )

    def _processar_gif(self) -> tuple[ResultadoExecucao, list[str]]:
        """
        Baixa o vídeo e converte cada mídia em GIF animado otimizado.

        O download reutiliza a mesma função da transcrição (baixar_midia) e
        mantém o vídeo original em 'temp_downloads'; os .gif são gravados em
        'midias'. A conversão roda no fio de trabalho, nunca na interface.

        Returns:
            tuple[ResultadoExecucao, list[str]]: Resultado com os caminhos dos
                GIFs e mensagens de erro por mídia (vazia em caso de sucesso).
        """
        mensagem = "Baixando vídeo para conversão em GIF..."
        self._ao_progresso(mensagem)
        self._informar_avanco(0.0, mensagem)
        midias = baixar_midia(
            self._url,
            PASTA_DOWNLOADS,
            formato_video="mp4",
            ao_progresso=self._ao_baixar,
        )
        mensagem = f"{len(midias)} vídeo(s) baixado(s); convertendo para GIF..."
        self._ao_progresso(mensagem)
        self._informar_avanco(FIM_DOWNLOAD, mensagem)

        try:
            PASTA_MIDIAS.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ErroConversaoGif(
                f"Pasta de saída inacessível: '{PASTA_MIDIAS}' ({exc})"
            ) from exc

        caminhos: list[Path] = []
        erros: list[str] = []
        total = len(midias)
        faixa = (FIM_CONVERSAO_GIF - FIM_DOWNLOAD) / max(total, 1)
        for indice, midia in enumerate(midias, start=1):
            mensagem = f"Convertendo para GIF ({indice}/{total}): {midia.name}"
            self._ao_progresso(mensagem)
            inicio = FIM_DOWNLOAD + (indice - 1) * faixa
            self._informar_avanco(inicio, mensagem)
            destino = PASTA_MIDIAS / f"{midia.stem}.gif"
            try:
                converter_para_gif(midia, destino)
            except ErroConversaoGif as exc:
                erros.append(f"{midia.name}: {exc}")
                continue
            caminhos.append(destino)
        self._informar_avanco(1.0, "Concluído.")

        if erros:
            return (
                ResultadoExecucao(
                    texto_original="",
                    texto_traducao=None,
                    caminhos_midias=caminhos,
                ),
                erros,
            )

        relatorio = (
            f"GIF(s) gerado(s) em '{PASTA_MIDIAS}':\n"
            + "\n".join(f"- {caminho.name}" for caminho in caminhos)
        )
        return (
            ResultadoExecucao(
                texto_original=relatorio,
                texto_traducao=None,
                caminhos_midias=caminhos,
            ),
            [],
        )

    def _traduzir(
        self,
        midias: list[Path],
        idiomas: dict[Path, str | None],
    ) -> tuple[str | None, list[Path], str | None]:
        """
        Segunda passagem: gera o texto no idioma de destino selecionado.

        A tradução só é gerada para mídias cujo idioma detectado difere do
        destino. O destino "en" usa a tarefa nativa de tradução do Whisper
        (saída em inglês); os demais usam a transcrição forçada no idioma de
        destino — o mesmo mecanismo local já disponível no motor.

        Args:
            midias (list[Path]): Mídias baixadas (na ordem do lote).
            idiomas (dict[Path, str | None]): Idioma detectado por mídia.

        Returns:
            tuple[str | None, list[Path], str | None]: Texto traduzido
                concatenado (None quando não houve tradução), caminhos dos .md
                de tradução e um aviso explicativo (None em caso de sucesso).
        """
        if self._idioma_traducao is None:
            return None, [], None

        pendentes = [
            midia
            for midia in midias
            if idiomas.get(midia) != self._idioma_traducao
        ]
        if not pendentes:
            return (
                None,
                [],
                "O idioma detectado já é o destino selecionado; "
                "nenhuma tradução foi necessária.",
            )

        alvo = self._idioma_traducao
        self._ao_progresso(f"Carregando o motor de tradução ({alvo})...")
        self._informar_avanco(
            FIM_ORIGINAL_COM_TRADUCAO, "Carregando o motor de tradução..."
        )
        try:
            motor = criar_motor(
                self._configuracao.para_opcoes_motor(
                    alvo,
                    tarefa="traduzir" if alvo == "en" else "transcrever",
                ),
                detectar_ambiente(),
            )
        except ErroMotor as exc:
            return None, [], f"Tradução indisponível: {exc}"

        # A tradução é derivada do mesmo download; o .md/.srt vai para a
        # pasta própria, sem tocar na transcrição original.
        opcoes = OpcoesSaida(destino=PASTA_TRADUCOES, sobrescrever=True)
        reservados: set[Path] = set()
        textos: list[str] = []
        caminhos: list[Path] = []
        erros: list[str] = []
        total = len(pendentes)
        faixa = (FIM_TRANSCRICAO - FIM_ORIGINAL_COM_TRADUCAO) / max(total, 1)
        try:
            for indice, midia in enumerate(pendentes, start=1):
                mensagem = f"Traduzindo ({indice}/{total}): {midia.name}"
                self._ao_progresso(mensagem)
                inicio = FIM_ORIGINAL_COM_TRADUCAO + (indice - 1) * faixa
                self._informar_avanco(inicio, mensagem)
                relatorio = processar_arquivo(
                    midia,
                    motor,
                    opcoes,
                    caminhos_reservados=reservados,
                    ao_progresso=self._mapear_progresso(inicio, faixa, mensagem),
                )
                if relatorio.status == "erro" or relatorio.caminho_md is None:
                    erros.append(
                        f"tradução de {midia.name}: "
                        f"{relatorio.erro or 'nenhuma saída gerada'}"
                    )
                    continue
                caminhos.append(relatorio.caminho_md)
                textos.append(
                    self._rotular_traducao(
                        relatorio.caminho_md.read_text(encoding="utf-8")
                    )
                )
        finally:
            motor.fechar()

        aviso = "\n".join(erros) if erros else None
        return ("\n\n---\n\n".join(textos) if textos else None), caminhos, aviso

    @staticmethod
    def _rotular_traducao(texto: str) -> str:
        """
        Troca o título do .md de transcrição pelo de tradução (só na GUI).

        O backend grava sempre "Transcrição"; no painel direito o mesmo
        documento é apresentado como tradução para não confundir o usuário.

        Args:
            texto (str): Conteúdo do .md gerado na segunda passagem.

        Returns:
            str: Conteúdo com os títulos trocados.
        """
        return texto.replace("# Transcrição —", "# Tradução —", 1).replace(
            "## Transcrição", "## Tradução", 1
        )

    def _mapear_progresso(
        self, inicio: float, faixa: float, mensagem: str
    ) -> Callable[[float], None]:
        """
        Cria o callback que projeta a fração de uma mídia na faixa da etapa.

        Args:
            inicio (float): Fração inicial da faixa (0 a 1).
            faixa (float): Tamanho da faixa (0 a 1).
            mensagem (str): Etapa exibida enquanto a mídia é processada.

        Returns:
            Callable[[float], None]: Callback aceito por processar_arquivo.
        """

        def progresso(fracao: float) -> None:
            self._informar_avanco(inicio + fracao * faixa, mensagem)

        return progresso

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
