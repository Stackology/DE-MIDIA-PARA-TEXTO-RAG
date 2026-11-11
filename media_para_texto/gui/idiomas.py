"""
Opções do seletor de idioma/direção de tradução da interface gráfica.

As duas primeiras opções são os pares bidirecionais português <-> inglês
(origem e destino da tradução); em seguida vem a detecção automática e as
demais línguas suportadas pelo motor Whisper. Em todas as opções o que
importa para o pipeline é o **destino**: a transcrição original é sempre
detectada automaticamente e a tradução é gerada para esse idioma. O módulo é
puro (sem widgets): a janela exibe os rótulos e o trabalhador consome apenas
o código ISO do destino.
"""

from __future__ import annotations

from dataclasses import dataclass

from media_para_texto.utils import nome_idioma

# Texto do painel de tradução quando nenhum destino foi escolhido.
TEXTO_TRADUCAO_RESERVADA = (
    "Selecione um idioma de destino no seletor (ex.: Português → Inglês) "
    "para gerar a tradução direta."
)


@dataclass(frozen=True)
class OpcaoIdioma:
    """
    Opção do seletor de idioma/direção.

    Atributos:
        rotulo (str): Texto exibido no seletor (ex.: "Português → Inglês").
        codigo (str | None): Código ISO forçado no motor de transcrição; None
            deixa o Whisper detectar o idioma automaticamente.
        direcao (tuple[str, str] | None): Par (origem, destino) quando a opção
            expressa uma direção de tradução; None nas opções de idioma único.
    """

    rotulo: str
    codigo: str | None
    direcao: tuple[str, str] | None = None

    @property
    def destino(self) -> str | None:
        """
        Código ISO do idioma de destino da tradução.

        Nos pares é o segundo idioma (ex.: "en" em "Português → Inglês"); nas
        opções de idioma único é o próprio código. None em "Automático".

        Returns:
            str | None: Código ISO do destino, ou None quando não há destino.
        """
        if self.direcao is not None:
            return self.direcao[1]
        return self.codigo


#: Pares bidirecionais exibidos no topo (requisito do rascunho do projeto).
_PARES: tuple[OpcaoIdioma, ...] = (
    OpcaoIdioma("Português → Inglês", "pt", ("pt", "en")),
    OpcaoIdioma("Inglês → Português", "en", ("en", "pt")),
)

#: Demais línguas suportadas pelo Whisper (código ISO -> nome em português).
_LINGUAS: tuple[tuple[str, str], ...] = (
    ("pt", "Português"),
    ("en", "Inglês"),
    ("es", "Espanhol"),
    ("fr", "Francês"),
    ("de", "Alemão"),
    ("it", "Italiano"),
    ("ja", "Japonês"),
    ("zh", "Chinês"),
    ("ko", "Coreano"),
    ("ru", "Russo"),
    ("ar", "Árabe"),
    ("hi", "Hindi"),
    ("tr", "Turco"),
    ("nl", "Holandês"),
    ("pl", "Polonês"),
    ("uk", "Ucraniano"),
    ("el", "Grego"),
    ("he", "Hebraico"),
    ("th", "Tailandês"),
    ("vi", "Vietnamita"),
    ("id", "Indonésio"),
    ("sv", "Sueco"),
    ("da", "Dinamarquês"),
    ("no", "Norueguês"),
    ("fi", "Finlandês"),
    ("cs", "Tcheco"),
    ("ro", "Romeno"),
    ("hu", "Húngaro"),
    ("ca", "Catalão"),
    ("bg", "Búlgaro"),
    ("hr", "Croata"),
    ("sk", "Eslovaco"),
    ("sl", "Esloveno"),
    ("sr", "Sérvio"),
    ("lt", "Lituano"),
    ("lv", "Letônio"),
    ("et", "Estoniano"),
    ("fa", "Persa"),
    ("ms", "Malaio"),
    ("tl", "Filipino"),
    ("sw", "Suaíli"),
    ("af", "Africâner"),
    ("be", "Bielorrusso"),
    ("bn", "Bengali"),
    ("ta", "Tâmil"),
    ("te", "Télugo"),
    ("ur", "Urdu"),
    ("kk", "Cazaque"),
    ("az", "Azerbaijano"),
    ("hy", "Armênio"),
    ("ka", "Georgiano"),
)

#: Opções na ordem exibida: pares, detecção automática e demais línguas.
OPCOES_IDIOMA: tuple[OpcaoIdioma, ...] = (
    *_PARES,
    OpcaoIdioma("Automático (detectar idioma)", None),
    *(OpcaoIdioma(nome, codigo) for codigo, nome in _LINGUAS),
)

#: Opção inicial: primeiro par do requisito (português -> inglês).
OPCAO_IDIOMA_PADRAO = OPCOES_IDIOMA[0]


def opcao_por_rotulo(rotulo: str) -> OpcaoIdioma:
    """
    Resolve a opção do seletor a partir do rótulo exibido.

    Args:
        rotulo (str): Texto da opção (ex.: "Inglês → Português").

    Returns:
        OpcaoIdioma: Opção correspondente.

    Raises:
        ValueError: Se o rótulo não corresponder a nenhuma opção conhecida.
    """
    for opcao in OPCOES_IDIOMA:
        if opcao.rotulo == rotulo:
            return opcao
    raise ValueError(f"Idioma desconhecido: '{rotulo}'.")


def texto_painel_traducao(
    opcao: OpcaoIdioma, nota: str | None = None, aguardando: bool = True
) -> str:
    """
    Monta o texto do painel "Tradução Direta" para a opção selecionada.

    Args:
        opcao (OpcaoIdioma): Opção corrente do seletor de idioma.
        nota (str | None): Aviso adicional a exibir (ex.: falha na tradução).
        aguardando (bool): True prefixa o aviso de espera (antes de executar);
            False monta apenas o destino e a nota (após a execução).

    Returns:
        str: Texto do painel — destino escolhido e o que aparecerá após o
            processamento.
    """
    if opcao.destino is None:
        texto = TEXTO_TRADUCAO_RESERVADA
    else:
        nome = nome_idioma(opcao.destino)
        if opcao.direcao is not None:
            cabecalho = f"Direção selecionada: {opcao.rotulo}"
        else:
            cabecalho = f"Idioma de destino: {nome} ({opcao.destino})"
        texto = (
            f"{cabecalho}\n\n"
            f"(A tradução para {nome} aparecerá aqui após o processamento.)"
        )
    if aguardando:
        texto = f"[Aguardando execução...]\n{texto}"
    if nota:
        texto = f"{texto}\n\n{nota}"
    return texto
