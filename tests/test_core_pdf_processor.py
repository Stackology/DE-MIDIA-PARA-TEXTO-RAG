"""
Testes do processamento de PDFs (core.pdf_processor).

Os casos de renderização e validação não dependem de biblioteca externa; os
casos que leem PDFs de verdade são pulados quando nenhum leitor (PyMuPDF ou
pdfplumber) está instalado no ambiente.
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.core import pdf_processor
from media_para_texto.core.pdf_processor import (
    FORMATO_MD,
    FORMATO_TXT,
    STATUS_OK,
    STATUS_PULADO,
    STATUS_SEM_TEXTO,
    ErroProcessamentoPdf,
    ExtracaoPdf,
    PaginaPdf,
    extrair_paginas,
    motor_pdf_disponivel,
    processar_pdf,
    texto_para_markdown,
    texto_para_txt,
)
from tests.suporte import (
    PDF_DISPONIVEL,
    gerar_pdf_protegido,
    gerar_pdf_sem_texto,
    gerar_pdf_teste,
)


def _extracao_de_exemplo() -> ExtracaoPdf:
    """
    Cria uma extração fictícia (duas páginas) para os testes de renderização.

    Returns:
        ExtracaoPdf: Extração com texto conhecido.
    """
    return ExtracaoPdf(
        caminho=Path("documento.pdf"),
        paginas=(
            PaginaPdf(numero=1, texto="Primeira página do documento."),
            PaginaPdf(numero=2, texto="Segunda página do documento."),
        ),
        motor="pymupdf",
    )


class TestRenderizacao(unittest.TestCase):
    """Verifica a geração do texto puro e do Markdown estruturado."""

    def test_texto_puro_marca_cada_pagina(self):
        conteudo = texto_para_txt(_extracao_de_exemplo())
        self.assertIn("[Página 1]", conteudo)
        self.assertIn("[Página 2]", conteudo)
        self.assertIn("Primeira página do documento.", conteudo)
        self.assertTrue(conteudo.endswith("\n"))

    def test_markdown_tem_front_matter_e_secao_por_pagina(self):
        conteudo = texto_para_markdown(_extracao_de_exemplo())
        self.assertTrue(conteudo.startswith("---\n"))
        self.assertIn('origem: "documento.pdf"', conteudo)
        self.assertIn("paginas: 2", conteudo)
        self.assertIn("# documento.pdf", conteudo)
        self.assertIn("## Página 1", conteudo)
        self.assertIn("## Página 2", conteudo)

    def test_markdown_avisa_pagina_sem_texto(self):
        extracao = ExtracaoPdf(
            caminho=Path("vazio.pdf"),
            paginas=(PaginaPdf(numero=1, texto=""),),
            motor="pymupdf",
        )
        conteudo = texto_para_markdown(extracao)
        self.assertIn("_(Sem texto extraível nesta página.)_", conteudo)


class TestExtracao(unittest.TestCase):
    """Verifica a extração de texto e os erros de leitura."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)

    def test_arquivo_inexistente_e_erro(self):
        with self.assertRaises(ErroProcessamentoPdf) as contexto:
            extrair_paginas(self.raiz / "ausente.pdf")
        self.assertIn("não encontrado", str(contexto.exception))

    def test_extensao_invalida_e_erro(self):
        arquivo = self.raiz / "documento.txt"
        arquivo.write_text("nao sou pdf", encoding="utf-8")
        with self.assertRaises(ErroProcessamentoPdf) as contexto:
            extrair_paginas(arquivo)
        self.assertIn("Extensão inválida", str(contexto.exception))

    def test_sem_leitor_instalado_a_mensagem_explica_a_instalacao(self):
        arquivo = self.raiz / "documento.pdf"
        arquivo.write_bytes(b"%PDF-1.7")
        with mock.patch.object(
            pdf_processor, "motor_pdf_disponivel", return_value=None
        ):
            with self.assertRaises(ErroProcessamentoPdf) as contexto:
                extrair_paginas(arquivo)
        self.assertIn("pip install pymupdf", str(contexto.exception))

    def test_normalizacao_remove_linhas_em_branco_repetidas(self):
        texto = pdf_processor._normalizar("a  \r\n\r\n\r\n\r\nb   \n\n")
        self.assertEqual(texto, "a\n\nb")

    def test_motor_disponivel_ou_none(self):
        motor = motor_pdf_disponivel()
        self.assertIn(motor, (None, "pymupdf", "pdfplumber"))


@unittest.skipUnless(PDF_DISPONIVEL, "nenhum leitor de PDF instalado")
class TestProcessamentoReal(unittest.TestCase):
    """Verifica o processamento de PDFs reais (gerados nos próprios testes)."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)

    def test_extrai_texto_de_pdf_com_camada_de_texto(self):
        pdf = self.raiz / "documento.pdf"
        gerar_pdf_teste(pdf, paginas=2)
        extracao = extrair_paginas(pdf)
        self.assertEqual(extracao.total_paginas, 2)
        self.assertIn("Pagina 1:", extracao.paginas[0].texto)
        self.assertGreater(extracao.total_caracteres, 0)
        self.assertFalse(extracao.parece_escaneado)

    def test_gera_markdown_em_utf8(self):
        pdf = self.raiz / "documento.pdf"
        gerar_pdf_teste(pdf, paginas=2, texto="Acentuação: ção, ã, é.")
        resultado = processar_pdf(pdf, formato=FORMATO_MD, pasta_saida=self.raiz)
        self.assertEqual(resultado.status, STATUS_OK)
        self.assertIsNotNone(resultado.destino)
        conteudo = resultado.destino.read_text(encoding="utf-8")
        self.assertIn("## Página 1", conteudo)
        self.assertIn("Acentuação", conteudo)

    def test_gera_texto_puro_em_utf8(self):
        pdf = self.raiz / "documento.pdf"
        gerar_pdf_teste(pdf, paginas=1)
        resultado = processar_pdf(pdf, formato=FORMATO_TXT, pasta_saida=self.raiz)
        self.assertEqual(resultado.status, STATUS_OK)
        conteudo = resultado.destino.read_text(encoding="utf-8")
        self.assertIn("[Página 1]", conteudo)

    def test_destino_existente_e_pulado_sem_sobrescrever(self):
        pdf = self.raiz / "documento.pdf"
        gerar_pdf_teste(pdf, paginas=1)
        destino = self.raiz / "documento.md"
        destino.write_text("conteudo antigo", encoding="utf-8")

        resultado = processar_pdf(pdf, formato=FORMATO_MD, pasta_saida=self.raiz)
        self.assertEqual(resultado.status, STATUS_PULADO)
        self.assertEqual(destino.read_text(encoding="utf-8"), "conteudo antigo")

    def test_sobrescrever_regrava_o_arquivo(self):
        pdf = self.raiz / "documento.pdf"
        gerar_pdf_teste(pdf, paginas=1)
        destino = self.raiz / "documento.md"
        destino.write_text("conteudo antigo", encoding="utf-8")

        resultado = processar_pdf(
            pdf, formato=FORMATO_MD, pasta_saida=self.raiz, sobrescrever=True
        )
        self.assertEqual(resultado.status, STATUS_OK)
        self.assertIn("## Página 1", destino.read_text(encoding="utf-8"))

    def test_pdf_sem_texto_avisa_que_precisa_de_ocr(self):
        pdf = self.raiz / "escaneado.pdf"
        gerar_pdf_sem_texto(pdf)
        resultado = processar_pdf(pdf, formato=FORMATO_MD, pasta_saida=self.raiz)
        self.assertEqual(resultado.status, STATUS_SEM_TEXTO)
        self.assertIn("OCR", resultado.mensagem)

    def test_pdf_protegido_por_senha_falha_com_mensagem_clara(self):
        pdf = self.raiz / "protegido.pdf"
        gerar_pdf_protegido(pdf)
        with self.assertRaises(ErroProcessamentoPdf) as contexto:
            processar_pdf(pdf, formato=FORMATO_MD, pasta_saida=self.raiz)
        self.assertIn("senha", str(contexto.exception).lower())

    def test_pdf_corrompido_falha_com_mensagem_clara(self):
        pdf = self.raiz / "corrompido.pdf"
        pdf.write_bytes(b"%PDF-1.7\n" + b"lixo" * 100)
        with self.assertRaises(ErroProcessamentoPdf) as contexto:
            processar_pdf(pdf, formato=FORMATO_MD, pasta_saida=self.raiz)
        self.assertIn("corrompido", str(contexto.exception).lower())

    def test_formato_desconhecido_falha(self):
        pdf = self.raiz / "documento.pdf"
        gerar_pdf_teste(pdf, paginas=1)
        with self.assertRaises(ErroProcessamentoPdf) as contexto:
            processar_pdf(pdf, formato="html", pasta_saida=self.raiz)
        self.assertIn("Formato desconhecido", str(contexto.exception))


if __name__ == "__main__":
    unittest.main()
