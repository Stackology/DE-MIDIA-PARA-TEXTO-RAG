"""
Opções do seletor de idioma/direção de tradução da interface gráfica.

As duas primeiras opções são os pares bidirecionais português <-> inglês
(idioma de origem da transcrição e destino desejado da tradução); em seguida
vem a detecção automática e as demais línguas suportadas pelo motor Whisper.
O módulo é puro (sem widgets): a janela exibe os rótulos e o trabalhador
consome apenas o código ISO forçado no motor.
"""

from __future__ import annotations

from dataclasses import dataclass

# Texto do painel de tradução quando nenhuma direção foi escolhida.
TEXTO_TRADUCAO_RESERVADA = (
    "[Aguardando execução...]\n"
    "A tradução direta aparecerá aqui.\n\n"
    "(Selecione uma direção — ex.: Português → Inglês — para indicar o destino "
    "desejado. A tradução automática ainda não faz parte do pipeline local.)"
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


def texto_painel_traducao(opcao: OpcaoIdioma) -> str:
    """
    Monta o texto do painel "Tradução Direta" para a opção selecionada.

    Args:
        opcao (OpcaoIdioma): Opção corrente do seletor de idioma.

    Returns:
        str: Texto inicial do painel — mostra a direção escolhida e o aviso de
            que a tradução automática ainda não integra o pipeline local.
    """
    if opcao.direcao is None:
        return TEXTO_TRADUCAO_RESERVADA
    return (
        f"[Aguardando execução...]\n"
        f"Direção selecionada: {opcao.rotulo}\n\n"
        "(A tradução automática ainda não faz parte do pipeline local — este "
        "painel está reservado para a futura integração.)"
    )
