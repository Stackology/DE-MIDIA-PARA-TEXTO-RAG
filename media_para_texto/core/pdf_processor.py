"""
Processamento local de PDFs: extração de texto e exportação para .txt/.md.

Módulo de backend puro (sem widgets, sem interface gráfica): recebe caminhos
e devolve resultados. A leitura usa o motor disponível no ambiente — PyMuPDF
(`pymupdf`/`fitz`) quando instalado, senão `pdfplumber` — e ambos são
opcionais; sem nenhum deles, o erro explica como instalar.

Tratamento de erros robusto:
    - PDF corrompido ou inválido -> erro com o motivo do leitor;
    - PDF protegido por senha -> erro explicando que o arquivo precisa ser
      desprotegido antes;
    - PDF escaneado (sem camada de texto) -> aviso claro de que seria
      necessário OCR (o arquivo ainda é gerado, sem texto extraível).

Saídas configuráveis por parâmetro:
    - `.txt`: texto puro, com o marcador de cada página;
    - `.md`: Markdown estruturado (front matter + uma seção por página),
      pronto para ingestão em bases de conhecimento (ex.: Obsidian).
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from pathlib import Path

from media_para_texto.core.caminhos import (
    ErroCaminho,
    nome_seguro,
    preparar_diretorio,
)
from media_para_texto.core.ingestao import (
    ErroIngestao,
    limite_pdf_bytes,
    validar_arquivo,
)
from media_para_texto.versao import __versao__

#: Formato de saída em texto puro.
FORMATO_TXT = "txt"
#: Formato de saída em Markdown estruturado.
FORMATO_MD = "md"
#: Formatos aceitos na exportação.
FORMATOS_PDF = (FORMATO_TXT, FORMATO_MD)

#: Processamento concluído com texto extraído.
STATUS_OK = "ok"
#: Processamento concluído, mas o PDF parece escaneado (sem camada de texto).
STATUS_SEM_TEXTO = "sem_texto"
#: Saída já existente e não sobrescrita.
STATUS_PULADO = "pulado"
#: Falha na leitura do PDF (corrompido, protegido, motor ausente).
STATUS_ERRO = "erro"

#: Média mínima de caracteres por página para considerar que o PDF tem texto.
LIMIAR_CARACTERES_POR_PAGINA = 30


class ErroProcessamentoPdf(RuntimeError):
    """Erro ao ler ou converter um PDF (corrompido, protegido, motor ausente)."""


@dataclass(frozen=True)
class PaginaPdf:
    """
    Página de um PDF com o texto extraído.

    Atributos:
        numero (int): Número da página (começa em 1).
        texto (str): Texto extraído, normalizado (sem linhas em branco extras).
    """

    numero: int
    texto: str


@dataclass(frozen=True)
class ExtracaoPdf:
    """
    Texto extraído de um PDF, página a página.

    Atributos:
        caminho (Path): Arquivo de origem.
        paginas (tuple[PaginaPdf, ...]): Páginas na ordem do documento.
        motor (str): Leitor usado ("pymupdf" ou "pdfplumber").
    """

    caminho: Path
    paginas: tuple[PaginaPdf, ...]
    motor: str

    @property
    def total_paginas(self) -> int:
        """int: Quantidade de páginas do documento."""
        return len(self.paginas)

    @property
    def total_caracteres(self) -> int:
        """int: Quantidade de caracteres extraídos (sem espaços nas bordas)."""
        return sum(len(pagina.texto) for pagina in self.paginas)

    @property
    def parece_escaneado(self) -> bool:
        """
        bool: True quando o PDF não tem camada de texto (imagem escaneada).

        Um PDF escaneado tipicamente não pode ser processado por OCR; o
        chamador usa este sinal para avisar o usuário com clareza.
        """
        if self.total_paginas == 0:
            return False
        media = self.total_caracteres / self.total_paginas
        return media < LIMIAR_CARACTERES_POR_PAGINA


@dataclass(frozen=True)
class ResultadoPdf:
    """
    Resultado do processamento de um PDF.

    Atributos:
        origem (Path): PDF de entrada.
        destino (Path | None): Arquivo gerado (None quando nada foi escrito).
        formato (str): Formato de saída ("txt" ou "md").
        status (str): STATUS_OK, STATUS_SEM_TEXTO ou STATUS_PULADO.
        paginas (int): Páginas lidas.
        caracteres (int): Caracteres extraídos.
        mensagem (str | None): Aviso (ex.: necessidade de OCR).
    """

    origem: Path
    destino: Path | None
    formato: str
    status: str
    paginas: int = 0
    caracteres: int = 0
    mensagem: str | None = None


def motor_pdf_disponivel() -> str | None:
    """
    Informa qual leitor de PDF está instalado no ambiente.

    Returns:
        str | None: "pymupdf", "pdfplumber" ou None quando nenhum está
            disponível (o modo --pdf exige um dos dois).
    """
    if importlib.util.find_spec("pymupdf") is not None:
        return "pymupdf"
    if importlib.util.find_spec("fitz") is not None:
        return "pymupdf"
    if importlib.util.find_spec("pdfplumber") is not None:
        return "pdfplumber"
    return None


def _validar_entrada(caminho: Path) -> Path:
    """
    Aplica a barreira Zero Trust a um PDF de entrada.

    A extensão é conferida antes da barreira genérica para preservar a
    mensagem específica do modo --pdf ("Extensão inválida"). Em seguida,
    valida-se existência, tipo, tamanho (teto de PDF) e magic bytes ``%PDF-``.

    Args:
        caminho (Path): PDF informado pelo usuário.

    Returns:
        Path: Caminho absoluto, resolvido e validado.

    Raises:
        ErroProcessamentoPdf: Se a extensão não for .pdf ou a barreira de
            ingestão rejeitar o arquivo.
    """
    original = Path(caminho).expanduser()
    if original.suffix.lower() != ".pdf":
        raise ErroProcessamentoPdf(
            f"Extensão inválida: '{original.name}' (esperado um arquivo .pdf)."
        )
    try:
        return validar_arquivo(
            original,
            extensoes={".pdf"},
            limite_bytes=limite_pdf_bytes(),
        )
    except ErroIngestao as exc:
        raise ErroProcessamentoPdf(str(exc)) from exc


def extrair_paginas(caminho: Path) -> ExtracaoPdf:
    """
    Extrai o texto de cada página de um PDF.

    Args:
        caminho (Path): Caminho do PDF (relativo ou absoluto).

    Returns:
        ExtracaoPdf: Páginas extraídas e o motor utilizado.

    Raises:
        ErroProcessamentoPdf: Se o arquivo não existir, não for um PDF,
            estiver vazio, exceder o teto de tamanho, não tiver a assinatura
            ``%PDF-``, estiver corrompido, estiver protegido por senha ou se
            nenhum leitor de PDF estiver instalado.
    """
    origem = _validar_entrada(caminho)
    motor = motor_pdf_disponivel()
    if motor is None:
        raise ErroProcessamentoPdf(
            "Nenhum leitor de PDF instalado no ambiente. Instale um deles: "
            "pip install pymupdf  (ou: pip install pdfplumber)."
        )

    if motor == "pymupdf":
        paginas = _extrair_com_pymupdf(origem)
    else:
        paginas = _extrair_com_pdfplumber(origem)

    return ExtracaoPdf(caminho=origem, paginas=tuple(paginas), motor=motor)


def texto_para_txt(extracao: ExtracaoPdf) -> str:
    """
    Renderiza a extração como texto puro (UTF-8).

    Args:
        extracao (ExtracaoPdf): Texto extraído.

    Returns:
        str: Conteúdo em texto puro, com o marcador de cada página.
    """
    partes: list[str] = []
    for pagina in extracao.paginas:
        partes.append(f"[Página {pagina.numero}]")
        partes.append(pagina.texto)
        partes.append("")
    conteudo = "\n".join(partes).strip()
    return f"{conteudo}\n" if conteudo else ""


def texto_para_markdown(extracao: ExtracaoPdf) -> str:
    """
    Renderiza a extração como Markdown estruturado (UTF-8).

    Estrutura: front matter (origem, páginas e motor), título com o nome do
    arquivo e uma seção "## Página N" por página — formato pronto para
    ingestão em bases de conhecimento (ex.: Obsidian).

    Args:
        extracao (ExtracaoPdf): Texto extraído.

    Returns:
        str: Conteúdo Markdown completo.
    """
    nome = extracao.caminho.name
    linhas: list[str] = [
        "---",
        f'origem: "{nome}"',
        f"paginas: {extracao.total_paginas}",
        f'motor: "{extracao.motor}"',
        "---",
        "",
        f"# {nome}",
        "",
    ]
    for pagina in extracao.paginas:
        linhas.append(f"## Página {pagina.numero}")
        linhas.append("")
        if pagina.texto:
            linhas.append(pagina.texto)
        else:
            linhas.append("_(Sem texto extraível nesta página.)_")
        linhas.append("")
    linhas.append(
        f"<!-- Gerado localmente por media-para-texto v{__versao__} "
        "(execução determinística, sem nuvem e sem APIs externas). -->"
    )
    linhas.append("")
    return "\n".join(linhas)


def processar_pdf(
    origem: Path,
    formato: str = FORMATO_MD,
    pasta_saida: Path | None = None,
    sobrescrever: bool = False,
) -> ResultadoPdf:
    """
    Processa um PDF e grava a saída no formato escolhido.

    A pasta de destino padrão é a própria pasta do PDF; o nome gerado é o
    nome base do arquivo com a extensão do formato ("aula.pdf" -> "aula.md").
    Quando o destino já existe e sobrescrever é False, nada é gravado e o
    status é STATUS_PULADO.

    Args:
        origem (Path): PDF de entrada.
        formato (str): "txt" ou "md" (padrão "md").
        pasta_saida (Path | None): Pasta de destino; None usa a pasta do PDF.
        sobrescrever (bool): Se True, regrava arquivos já existentes.

    Returns:
        ResultadoPdf: Status, destino e métricas do processamento.

    Raises:
        ErroProcessamentoPdf: Se o formato for desconhecido ou se o PDF não
            puder ser lido (corrompido, protegido por senha, motor ausente).
    """
    formato_normalizado = (formato or FORMATO_MD).strip().lower()
    if formato_normalizado not in FORMATOS_PDF:
        raise ErroProcessamentoPdf(
            f"Formato desconhecido: '{formato}'. Use {' ou '.join(FORMATOS_PDF)}."
        )

    arquivo = _validar_entrada(origem)
    try:
        destino_pasta = (
            preparar_diretorio(pasta_saida, descricao="saída")
            if pasta_saida is not None
            else preparar_diretorio(arquivo.parent, descricao="saída")
        )
    except ErroCaminho as exc:
        raise ErroProcessamentoPdf(str(exc)) from exc
    # O nome de saída deriva do nome do arquivo (fonte não confiável): passa
    # pela higienização para impedir traversal e caracteres inválidos.
    destino = destino_pasta / f"{nome_seguro(arquivo.stem)}.{formato_normalizado}"

    if destino.exists() and not sobrescrever:
        return ResultadoPdf(
            origem=arquivo,
            destino=destino,
            formato=formato_normalizado,
            status=STATUS_PULADO,
        )

    extracao = extrair_paginas(arquivo)
    conteudo = (
        texto_para_markdown(extracao)
        if formato_normalizado == FORMATO_MD
        else texto_para_txt(extracao)
    )

    try:
        destino.write_text(conteudo, encoding="utf-8")
    except OSError as exc:
        raise ErroProcessamentoPdf(
            f"Não foi possível gravar '{destino}': {exc}"
        ) from exc

    mensagem: str | None = None
    status = STATUS_OK
    if extracao.parece_escaneado:
        status = STATUS_SEM_TEXTO
        mensagem = (
            "O PDF não tem camada de texto (provavelmente é um documento "
            "escaneado): seria necessário OCR para extrair o conteúdo."
        )

    return ResultadoPdf(
        origem=arquivo,
        destino=destino,
        formato=formato_normalizado,
        status=status,
        paginas=extracao.total_paginas,
        caracteres=extracao.total_caracteres,
        mensagem=mensagem,
    )


def _extrair_com_pymupdf(caminho: Path) -> list[PaginaPdf]:
    """
    Extrai as páginas com PyMuPDF (pymupdf/fitz).

    Args:
        caminho (Path): PDF de entrada.

    Returns:
        list[PaginaPdf]: Páginas com o texto extraído.

    Raises:
        ErroProcessamentoPdf: Se o PDF estiver corrompido ou protegido.
    """
    modulo = _importar_pymupdf()
    try:
        with modulo.open(caminho) as documento:
            if documento.needs_pass:
                raise ErroProcessamentoPdf(
                    f"PDF protegido por senha: '{caminho.name}'. Desproteja o "
                    "arquivo antes de processá-lo."
                )
            paginas = [
                PaginaPdf(
                    numero=numero,
                    texto=_normalizar(pagina.get_text("text") or ""),
                )
                for numero, pagina in enumerate(documento, start=1)
            ]
    except ErroProcessamentoPdf:
        raise
    except Exception as exc:  # PyMuPDF: arquivo corrompido ou formato inválido.
        raise _erro_de_leitura(exc, caminho) from exc
    return paginas


def _extrair_com_pdfplumber(caminho: Path) -> list[PaginaPdf]:
    """
    Extrai as páginas com pdfplumber.

    Args:
        caminho (Path): PDF de entrada.

    Returns:
        list[PaginaPdf]: Páginas com o texto extraído.

    Raises:
        ErroProcessamentoPdf: Se o PDF estiver corrompido ou protegido.
    """
    try:
        import pdfplumber
    except ImportError as exc:  # pragma: no cover - motor verificação antes.
        raise ErroProcessamentoPdf(
            "pdfplumber não está instalado: pip install pdfplumber"
        ) from exc

    try:
        with pdfplumber.open(caminho) as documento:
            paginas = [
                PaginaPdf(
                    numero=numero,
                    texto=_normalizar(pagina.extract_text() or ""),
                )
                for numero, pagina in enumerate(documento.pages, start=1)
            ]
    except ErroProcessamentoPdf:
        raise
    except Exception as exc:  # pdfminer: arquivo corrompido ou protegido.
        raise _erro_de_leitura(exc, caminho) from exc
    return paginas


def _importar_pymupdf() -> object:
    """
    Importa o módulo do PyMuPDF (compatível com `pymupdf` e `fitz`).

    Returns:
        object: Módulo do PyMuPDF importado.

    Raises:
        ErroProcessamentoPdf: Se nenhum dos dois nomes estiver disponível.
    """
    try:
        import pymupdf

        return pymupdf
    except ImportError:
        pass
    try:
        import fitz

        return fitz
    except ImportError as exc:  # pragma: no cover - motor verificação antes.
        raise ErroProcessamentoPdf(
            "PyMuPDF não está disponível: pip install pymupdf"
        ) from exc


def _erro_de_leitura(exc: Exception, caminho: Path) -> ErroProcessamentoPdf:
    """
    Traduz a exceção do leitor em um erro claro para o usuário.

    Args:
        exc (Exception): Exceção original do leitor de PDF.
        caminho (Path): PDF que falhou.

    Returns:
        ErroProcessamentoPdf: Erro com mensagem adequada ao caso.
    """
    nome = type(exc).__name__.lower()
    if "password" in nome or "encrypt" in nome:
        return ErroProcessamentoPdf(
            f"PDF protegido por senha: '{caminho.name}'. Desproteja o arquivo "
            "antes de processá-lo."
        )
    return ErroProcessamentoPdf(
        f"Não foi possível ler '{caminho.name}' (PDF corrompido ou inválido): {exc}"
    )


def _normalizar(texto: str) -> str:
    """
    Normaliza o texto extraído (finais de linha, espaços e linhas em branco).

    Args:
        texto (str): Texto bruto do leitor.

    Returns:
        str: Texto normalizado, sem linhas em branco consecutivas.
    """
    linhas = [
        linha.rstrip()
        for linha in texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ]
    saida: list[str] = []
    vazias = 0
    for linha in linhas:
        if linha:
            vazias = 0
            saida.append(linha)
        else:
            vazias += 1
            if vazias == 1:
                saida.append("")
    return "\n".join(saida).strip()
