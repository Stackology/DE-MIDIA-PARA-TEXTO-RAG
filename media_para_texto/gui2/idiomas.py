"""
Opções do seletor de idioma de destino da tradução na interface gráfica.

O seletor lista apenas línguas puras: a origem não é escolhida porque o
idioma da mídia é detectado automaticamente na primeira passagem do pipeline.
Cada opção representa, portanto, somente o **destino** da tradução — o módulo
é puro (sem widgets): a janela exibe os rótulos e o trabalhador consome apenas
o código ISO do destino.
"""

from __future__ import annotations

from dataclasses import dataclass

from media_para_texto.utils import nome_idioma


@dataclass(frozen=True)
class OpcaoIdioma:
    """
    Opção do seletor de idioma de destino.

    Atributos:
        rotulo (str): Texto exibido no seletor (ex.: "Português").
        codigo (str): Código ISO do idioma de destino da tradução.
    """

    rotulo: str
    codigo: str

    @property
    def destino(self) -> str:
        """
        Código ISO do idioma de destino da tradução.

        Returns:
            str: Código ISO do destino (ex.: "pt").
        """
        return self.codigo


#: Línguas suportadas pelo Whisper (código ISO -> nome em português). A ordem
#: é a de exibição no seletor; as duas primeiras são as mais usadas no fluxo
#: do projeto (português e inglês).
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

#: Opções na ordem exibida: apenas línguas puras, sem pares nem detecção.
OPCOES_IDIOMA: tuple[OpcaoIdioma, ...] = tuple(
    OpcaoIdioma(nome, codigo) for codigo, nome in _LINGUAS
)

#: Opção inicial: português (destino mais comum do fluxo do projeto).
OPCAO_IDIOMA_PADRAO = OPCOES_IDIOMA[0]


def opcao_por_rotulo(rotulo: str) -> OpcaoIdioma:
    """
    Resolve a opção do seletor a partir do rótulo exibido.

    Args:
        rotulo (str): Texto da opção (ex.: "Português").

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
    nome = nome_idioma(opcao.destino)
    texto = (
        f"Idioma de destino: {nome} ({opcao.destino})\n\n"
        f"(A tradução para {nome} aparecerá aqui após o processamento.)"
    )
    if aguardando:
        texto = f"[Aguardando execução...]\n{texto}"
    if nota:
        texto = f"{texto}\n\n{nota}"
    return texto
