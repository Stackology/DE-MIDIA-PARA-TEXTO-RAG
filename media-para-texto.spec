# -*- mode: python ; coding: utf-8 -*-
"""
Especificação PyInstaller do Media para Texto (Release Linux 1.0.0).

Objetivo: gerar um binário autônomo (CLI + GUIs) sem arrastar testes, caches ou
bibliotecas opcionais de GPU. O padrão é ``onedir`` (inicialização rápida e
menor pico de RAM); defina ``MEDIA_PARA_TEXTO_ONEFILE=1`` para gerar um único
arquivo. O script ``scripts/build_linux.sh`` controla essa variável e monta o
AppDir/AppImage.

Decisões de empacotamento:
    - ``nvidia-*`` NÃO é incluído: as libs CUDA via pip passam de 2 GB e o
      CTranslate2 funciona em CPU sem elas. Em GPU, use o CUDA Toolkit do
      sistema ou o ``FLET_VIEW_PATH``/ambiente com as libs instaladas.
    - ``flet_web``/``flet.auth``/``flet.testing`` ficam de fora: a interface
      Flet usa o cliente desktop, não o servidor web (reduz ~85 MB).
    - Recursos de layout do PyMuPDF (modelos ONNX) e headers de desenvolvimento
      são removidos: o programa só extrai texto de PDFs.
    - ``tests/`` nunca entra: o Analysis parte de ``main.py`` e o filtro final
      descarta qualquer data de teste que escape dos hooks.
"""

import importlib.util
import os
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_submodules,
    copy_metadata,
)

# Raiz do repositório (SPECPATH é definido pelo PyInstaller).
RAIZ = Path(SPECPATH).resolve()
# onefile opcional: o script de build define esta variável.
UM_ARQUIVO = os.environ.get("MEDIA_PARA_TEXTO_ONEFILE", "0").lower() in {
    "1",
    "true",
    "yes",
}

datas = []
binaries = []
hiddenimports = []

# ---------------------------------------------------------------------------
# Módulos do projeto: inclui a GUI customtkinter, a GUI Flet e os motores, que
# são importados tardiamente (dentro de funções) e podem escapar à análise.
# ---------------------------------------------------------------------------
hiddenimports += collect_submodules("media_para_texto")

# ---------------------------------------------------------------------------
# Recursos da aplicação (ícone usado pela GUI e pelo AppImage).
# ---------------------------------------------------------------------------
if (RAIZ / "assets").is_dir():
    datas.append((str(RAIZ / "assets"), "assets"))

# ---------------------------------------------------------------------------
# Dependências com carregamento dinâmico/hooks. Só entram as que existem neste
# interpretador: pdfplumber/pdfminer são opcionais e, se ausentes, o
# PyInstaller não deve falhar com "Hidden import not found".
# ---------------------------------------------------------------------------
DEPENDENCIAS_DINAMICAS = [
    "customtkinter",
    "fitz",
    "pymupdf",
    "pdfplumber",
    "pdfminer",
    "pdfminer.high_level",
    "pdfminer.layout",
    "pdfminer.pdfinterp",
    "pdfminer.pdfpage",
    "faster_whisper",
    "ctranslate2",
    "tokenizers",
    "huggingface_hub",
    "onnxruntime",
    "yt_dlp",
    # Flet desktop: a API pública é lazy; sem estes módulos o --gui2 falha.
    "flet",
    "flet.app",
    "flet_desktop",
    "flet_desktop.version",
    "flet_platform_assets",
]


def _modulo_disponivel(nome):
    """Indica se ``nome`` pode ser importado, sem propagar erro de pai ausente."""
    try:
        return importlib.util.find_spec(nome) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


hiddenimports += [nome for nome in DEPENDENCIAS_DINAMICAS if _modulo_disponivel(nome)]

# Controles Flet são resolvidos por nome em flet.__getattr__ (PEP 562).
for pacote in (
    "flet.controls",
    "flet.components",
    "flet.messaging",
    "flet.canvas",
    "flet.pubsub",
    "flet.utils",
    "faster_whisper",
):
    hiddenimports += collect_submodules(pacote)

# yt-dlp carrega cada extrator sob demanda (importlib); sem todos eles o
# download por URL funciona apenas em uma fração dos sites.
hiddenimports += collect_submodules("yt_dlp.extractor")

# Dados que não são detectados automaticamente.
for pacote in ("faster_whisper", "customtkinter", "flet", "flet_platform_assets"):
    try:
        datas += collect_data_files(pacote)
    except Exception:
        pass

# Metadados (versões consultadas por bibliotecas em tempo de execução).
for pacote in (
    "media-para-texto",
    "customtkinter",
    "faster-whisper",
    "ctranslate2",
    "flet",
    "flet-desktop",
    "numpy",
    "pymupdf",
    "yt-dlp",
    "huggingface-hub",
    "onnxruntime",
    "tokenizers",
):
    try:
        datas += copy_metadata(pacote)
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Exclusões: testes, ferramentas de build e dependências opcionais pesadas.
# ---------------------------------------------------------------------------
excludes = [
    "tests",
    "test",
    "pytest",
    "_pytest",
    "unittest",
    "pip",
    "setuptools",
    "wheel",
    "pkg_resources",
    "IPython",
    "jupyter",
    "matplotlib",
    "scipy",
    "pandas",
    "torch",
    "tensorflow",
    "jax",
    "nvidia",
    "triton",
    "pymupdf4llm",
    "pymupdf.layout",
    "flet_web",
    "flet.auth",
    "flet.fastapi",
    "flet.testing",
    "flet.cli",
    "yt_dlp_ejs",
]

# ---------------------------------------------------------------------------
# Análise.
# ---------------------------------------------------------------------------
a = Analysis(
    [str(RAIZ / "main.py")],
    pathex=[str(RAIZ)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)

# Hooks do PyMuPDF 2.x coletam a árvore inteira (modelos de layout, headers e
# bibliotecas de desenvolvimento). O produto só lê texto; removemos o excesso.
_PREFIXOS_DESCARTADOS = (
    "pymupdf/layout/resources/",
    "pymupdf/mupdf-devel/",
    "pymupdf4llm/",
    "flet_web/",
    "tests/",
    "test/",
)


def _manter_data(entrada):
    destino = entrada[0].replace("\\", "/")
    return not destino.startswith(_PREFIXOS_DESCARTADOS)


a.datas = [entrada for entrada in a.datas if _manter_data(entrada)]

pyz = PYZ(a.pure)

if UM_ARQUIVO:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="media-para-texto",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=True,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="media-para-texto",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=True,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="media-para-texto",
    )
