"""
Fixtures compartilhadas da suíte de testes.

Gera mídias reais (WAV e MP4) via filtros lavfi do próprio FFmpeg e PDFs de
teste via PyMuPDF, mantendo os testes herméticos: nenhum binário externo é
necessário no repositório. Importado pelos testes dos domínios que precisam
de mídia de verdade.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

FFMPEG_DISPONIVEL = shutil.which("ffmpeg") is not None

#: Leitor de PDF disponível no ambiente (PyMuPDF ou pdfplumber).
PDF_DISPONIVEL = (
    importlib.util.find_spec("pymupdf") is not None
    or importlib.util.find_spec("fitz") is not None
    or importlib.util.find_spec("pdfplumber") is not None
)


def gerar_wav_teste(caminho: Path, duracao_segundos: float = 1.0) -> None:
    """
    Gera um WAV mono 16 kHz com tom senoidal para os testes.

    Args:
        caminho (Path): Caminho do WAV a criar.
        duracao_segundos (float): Duração do tom. Padrão 1.0.
    """
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"sine=frequency=440:duration={duracao_segundos}",
            "-ar", "16000",
            "-ac", "1",
            "-c:a", "pcm_s16le",
            str(caminho),
        ],
        check=True,
    )


def gerar_video_teste(caminho: Path, duracao_segundos: float = 3.0) -> None:
    """
    Gera um MP4 de teste (imagem azul + tom senoidal) com faixa de áudio.

    Args:
        caminho (Path): Caminho do vídeo a criar (extensão .mp4).
        duracao_segundos (float): Duração em segundos. Padrão 3.
    """
    subprocess.run(
        [
            "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"color=c=blue:s=320x240:d={duracao_segundos}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duracao_segundos}",
            "-shortest",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-c:a", "aac",
            str(caminho),
        ],
        check=True,
    )


def gerar_pdf_teste(
    caminho: Path,
    paginas: int = 2,
    texto: str = "Conteudo de teste do PDF.",
) -> None:
    """
    Gera um PDF de teste com camada de texto (requer PyMuPDF instalado).

    Args:
        caminho (Path): Caminho do PDF a criar (extensão .pdf).
        paginas (int): Quantidade de páginas. Padrão 2.
        texto (str): Texto inserido em cada página. Padrão "Conteudo de
            teste do PDF.".
    """
    import pymupdf

    documento = pymupdf.open()
    for numero in range(1, paginas + 1):
        pagina = documento.new_page()
        pagina.insert_text((72, 100), f"Pagina {numero}: {texto}", fontsize=14)
    documento.save(str(caminho))
    documento.close()


def gerar_pdf_sem_texto(caminho: Path) -> None:
    """
    Gera um PDF de teste sem camada de texto (simula um documento escaneado).

    Args:
        caminho (Path): Caminho do PDF a criar (extensão .pdf).
    """
    import pymupdf

    documento = pymupdf.open()
    pagina = documento.new_page()
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 200, 200))
    pixmap.set_rect(pixmap.irect, (230, 230, 255))
    pagina.insert_image(pymupdf.Rect(50, 50, 300, 300), pixmap=pixmap)
    documento.save(str(caminho))
    documento.close()


def gerar_pdf_protegido(caminho: Path, senha: str = "segredo") -> None:
    """
    Gera um PDF de teste protegido por senha (requer PyMuPDF instalado).

    Args:
        caminho (Path): Caminho do PDF a criar (extensão .pdf).
        senha (str): Senha do usuário do PDF. Padrão "segredo".
    """
    import pymupdf

    documento = pymupdf.open()
    pagina = documento.new_page()
    pagina.insert_text((72, 100), "Conteudo protegido.", fontsize=14)
    documento.save(
        str(caminho),
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="dono",
        user_pw=senha,
    )
    documento.close()
