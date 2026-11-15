"""
Testes do modo --pdf da CLI (media_para_texto.cli.pdf e orquestração).

O backend é dublado: validam-se a coleta dos PDFs, o roteamento do main(),
as mensagens de terminal e os códigos de saída (0 sucesso, 1 erro, 2 uso
inválido) sem exigir leitor de PDF no ambiente.
"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.cli import pdf as cli_pdf
from media_para_texto.cli import principal
from media_para_texto.cli.pdf import (
    RelatorioPdf,
    coletar_pdfs,
    processar_pdf_em_lote,
)
from media_para_texto.core.pdf_processor import (
    STATUS_ERRO,
    STATUS_OK,
    STATUS_PULADO,
    STATUS_SEM_TEXTO,
    ErroProcessamentoPdf,
    ResultadoPdf,
)


class TestColetarPdfs(unittest.TestCase):
    """Verifica a resolução dos PDFs de entrada (arquivo ou pasta)."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)

    def test_arquivo_unico(self):
        pdf = self.raiz / "a.pdf"
        pdf.write_bytes(b"%PDF-1.7")
        self.assertEqual(coletar_pdfs(pdf), [pdf])

    def test_pasta_ordena_alfabeticamente(self):
        for nome in ("b.pdf", "a.pdf", "c.pdf"):
            (self.raiz / nome).write_bytes(b"%PDF-1.7")
        (self.raiz / "nota.txt").write_text("ignorar", encoding="utf-8")

        encontrados = coletar_pdfs(self.raiz)
        self.assertEqual([item.name for item in encontrados], ["a.pdf", "b.pdf", "c.pdf"])

    def test_recursivo_varre_subpastas(self):
        sub = self.raiz / "sub"
        sub.mkdir()
        (self.raiz / "a.pdf").write_bytes(b"%PDF-1.7")
        (sub / "b.pdf").write_bytes(b"%PDF-1.7")

        self.assertEqual(len(coletar_pdfs(self.raiz)), 1)
        self.assertEqual(len(coletar_pdfs(self.raiz, recursivo=True)), 2)

    def test_caminho_inexistente_falha(self):
        with self.assertRaises(ErroProcessamentoPdf) as contexto:
            coletar_pdfs(self.raiz / "ausente")
        self.assertIn("não encontrado", str(contexto.exception))


class TestProcessarPdfEmLote(unittest.TestCase):
    """Verifica o processamento do lote e o isolamento das falhas."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)
        self.pdf = self.raiz / "a.pdf"
        self.pdf.write_bytes(b"%PDF-1.7")

    def test_sucesso_devolve_o_relatorio(self):
        resultado = ResultadoPdf(
            origem=self.pdf,
            destino=self.raiz / "a.md",
            formato="md",
            status=STATUS_OK,
            paginas=3,
            caracteres=120,
        )
        with mock.patch.object(cli_pdf, "processar_pdf", return_value=resultado):
            relatorios = processar_pdf_em_lote([self.pdf], formato="md")

        self.assertEqual(len(relatorios), 1)
        self.assertEqual(relatorios[0].status, STATUS_OK)
        self.assertEqual(relatorios[0].paginas, 3)

    def test_erro_do_backend_vira_relatorio_com_erro(self):
        with mock.patch.object(
            cli_pdf,
            "processar_pdf",
            side_effect=ErroProcessamentoPdf("PDF protegido por senha"),
        ):
            relatorios = processar_pdf_em_lote([self.pdf], formato="md")

        self.assertEqual(relatorios[0].status, STATUS_ERRO)
        self.assertIn("senha", relatorios[0].erro)

    def test_pdf_sem_texto_carrega_o_aviso(self):
        resultado = ResultadoPdf(
            origem=self.pdf,
            destino=self.raiz / "a.md",
            formato="md",
            status=STATUS_SEM_TEXTO,
            paginas=1,
            caracteres=0,
            mensagem="seria necessário OCR",
        )
        with mock.patch.object(cli_pdf, "processar_pdf", return_value=resultado):
            relatorios = processar_pdf_em_lote([self.pdf], formato="md")

        self.assertEqual(relatorios[0].status, STATUS_SEM_TEXTO)
        self.assertIn("OCR", relatorios[0].aviso)

    def test_resumo_status_conta_cada_situacao(self):
        relatorios = [
            RelatorioPdf(Path("a.pdf"), Path("a.md"), STATUS_OK),
            RelatorioPdf(Path("b.pdf"), Path("b.md"), STATUS_PULADO),
            RelatorioPdf(Path("c.pdf"), None, STATUS_ERRO, erro="boom"),
            RelatorioPdf(Path("d.pdf"), Path("d.md"), STATUS_SEM_TEXTO),
        ]
        contagem = cli_pdf.resumo_status(relatorios)
        self.assertEqual(contagem["ok"], 1)
        self.assertEqual(contagem["pulado"], 1)
        self.assertEqual(contagem["erro"], 1)
        self.assertEqual(contagem["sem_texto"], 1)


class TestPrincipalModoPdf(unittest.TestCase):
    """Verifica o roteamento do main() quando --pdf está presente."""

    def setUp(self):
        self._ambiente = mock.patch.object(
            principal, "detectar_ambiente", return_value=mock.MagicMock()
        )
        self.ambiente = self._ambiente.start()
        self.addCleanup(self._ambiente.stop)

    def _executar(self, argumentos, relatorios):
        saida = io.StringIO()
        with mock.patch.object(
            principal, "coletar_pdfs", return_value=[Path("a.pdf")]
        ), mock.patch.object(
            principal, "processar_pdf_em_lote", return_value=relatorios
        ) as processar, mock.patch.object(principal, "criar_motor") as motor:
            with contextlib.redirect_stdout(saida):
                codigo = principal.main(argumentos)
        return codigo, processar, motor, saida.getvalue()

    def test_pdf_retorna_ok_e_nao_cria_motor(self):
        relatorios = [
            RelatorioPdf(
                Path("a.pdf"),
                Path("saida/a.md"),
                STATUS_OK,
                paginas=2,
                caracteres=80,
            )
        ]
        codigo, processar, motor, saida = self._executar(
            ["--pdf", "a.pdf", "--format", "md"], relatorios
        )

        self.assertEqual(codigo, 0)
        processar.assert_called_once()
        motor.assert_not_called()
        self.ambiente.assert_not_called()
        self.assertIn("ok ->", saida)
        self.assertIn("Concluído", saida)

    def test_pdf_com_erro_retorna_falha(self):
        relatorios = [
            RelatorioPdf(Path("a.pdf"), None, STATUS_ERRO, erro="PDF corrompido")
        ]
        codigo, _processar, _motor, saida = self._executar(
            ["--pdf", "a.pdf"], relatorios
        )

        self.assertEqual(codigo, 1)
        self.assertIn("ERRO", saida)

    def test_pdf_repassa_formato_e_pasta_de_saida(self):
        relatorios = [RelatorioPdf(Path("a.pdf"), Path("notas/a.md"), STATUS_OK)]
        _codigo, processar, _motor, _saida = self._executar(
            ["--pdf", "a.pdf", "--format", "txt", "--output-dir", "notas"],
            relatorios,
        )

        nomeados = processar.call_args.kwargs
        self.assertEqual(nomeados["formato"], "txt")
        self.assertEqual(nomeados["pasta_saida"], Path("notas"))

    def test_sem_pdfs_no_caminho_retorna_falha(self):
        with mock.patch.object(principal, "coletar_pdfs", return_value=[]):
            with contextlib.redirect_stdout(io.StringIO()):
                with contextlib.redirect_stderr(io.StringIO()):
                    codigo = principal.main(["--pdf", "vazio"])
        self.assertEqual(codigo, 1)

    def test_caminho_inexistente_retorna_falha(self):
        with contextlib.redirect_stdout(io.StringIO()):
            with contextlib.redirect_stderr(io.StringIO()):
                codigo = principal.main(["--pdf", "ausente.pdf"])
        self.assertEqual(codigo, 1)

    def test_pdf_com_gif_e_erro_de_uso(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as contexto:
                principal.main(["--pdf", "a.pdf", "--gif"])
        self.assertEqual(contexto.exception.code, 2)

    def test_pdf_com_legendar_e_erro_de_uso(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as contexto:
                principal.main(["--pdf", "a.pdf", "--legendar"])
        self.assertEqual(contexto.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
