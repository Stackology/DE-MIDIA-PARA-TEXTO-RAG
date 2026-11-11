"""
Nomes de idiomas em português para códigos ISO 639-1.

Tabela de dados usada pelos cabeçalhos dos Markdowns gerados e pelos
relatórios da CLI. Códigos desconhecidos são exibidos em maiúsculas.
"""

from __future__ import annotations

# Mapeamento de códigos de idioma (padrão Whisper, ISO 639-1 aproximado)
# para nomes em português. Usado no cabeçalho do Markdown gerado.
NOMES_IDIOMAS: dict[str, str] = {
    "af": "Africâner",
    "am": "Amárico",
    "ar": "Árabe",
    "as": "Assamês",
    "az": "Azerbaijano",
    "ba": "Bashkir",
    "be": "Bielorrusso",
    "bg": "Búlgaro",
    "bn": "Bengalês",
    "bo": "Tibetano",
    "br": "Bretão",
    "bs": "Bósnio",
    "ca": "Catalão",
    "cs": "Tcheco",
    "cy": "Galês",
    "da": "Dinamarquês",
    "de": "Alemão",
    "el": "Grego",
    "en": "Inglês",
    "es": "Espanhol",
    "et": "Estoniano",
    "eu": "Basco",
    "fa": "Persa",
    "fi": "Finlandês",
    "fo": "Faroês",
    "fr": "Francês",
    "gl": "Galego",
    "gu": "Guzerate",
    "ha": "Hauçá",
    "haw": "Havaiano",
    "he": "Hebraico",
    "hi": "Hindi",
    "hr": "Croata",
    "ht": "Haitiano",
    "hu": "Húngaro",
    "hy": "Armênio",
    "id": "Indonésio",
    "is": "Islandês",
    "it": "Italiano",
    "ja": "Japonês",
    "jw": "Javanês",
    "ka": "Georgiano",
    "kk": "Cazaque",
    "km": "Khmer",
    "kn": "Canará",
    "ko": "Coreano",
    "la": "Latim",
    "lb": "Luxemburguês",
    "ln": "Lingala",
    "lo": "Laosiano",
    "lt": "Lituano",
    "lv": "Letão",
    "mg": "Malgaxe",
    "mi": "Maori",
    "mk": "Macedônio",
    "ml": "Malaiala",
    "mn": "Mongol",
    "mr": "Marata",
    "ms": "Malaio",
    "mt": "Maltês",
    "my": "Birmanês",
    "ne": "Nepalês",
    "nl": "Holandês",
    "nn": "Norueguês (Nynorsk)",
    "no": "Norueguês (Bokmål)",
    "oc": "Occitano",
    "pa": "Punjabi",
    "pl": "Polonês",
    "ps": "Pashto",
    "pt": "Português",
    "ro": "Romeno",
    "ru": "Russo",
    "sa": "Sânscrito",
    "sd": "Sindi",
    "si": "Cingalês",
    "sk": "Eslovaco",
    "sl": "Esloveno",
    "sn": "Xona",
    "so": "Somali",
    "sq": "Albanês",
    "sr": "Sérvio",
    "su": "Sundanês",
    "sv": "Sueco",
    "sw": "Suaíli",
    "ta": "Tâmil",
    "te": "Télugo",
    "tg": "Tadjique",
    "th": "Tailandês",
    "tk": "Turcomeno",
    "tl": "Tagalo",
    "tr": "Turco",
    "tt": "Tártaro",
    "uk": "Ucraniano",
    "ur": "Urdu",
    "uz": "Uzbeque",
    "vi": "Vietnamita",
    "yi": "Iídiche",
    "yo": "Iorubá",
    "yue": "Cantonês",
    "zh": "Chinês",
}


def nome_idioma(codigo: str | None) -> str:
    """
    Converte um código de idioma (ex.: "pt", "en") em nome legível em português.

    Args:
        codigo (str | None): Código ISO do idioma detectado, ou None se desconhecido.

    Returns:
        str: Nome do idioma (ex.: "Português") ou "Desconhecido" quando não houver código.
    """
    if not codigo:
        return "Desconhecido"
    return NOMES_IDIOMAS.get(codigo.strip().lower(), codigo.strip().upper())
