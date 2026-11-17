"""
Testes da camada de chamadas de sistema (media_para_texto.core).

Os casos usam o próprio interpretador Python como processo externo, o que os
mantém herméticos (sem depender de FFmpeg/yt-dlp instalados) e permite validar
UTF-8, streaming de stdout/stderr, timeout, ambiente e códigos de saída.
"""

from __future__ import annotations

import inspect
import sys
import tempfile
import unittest
from pathlib import Path

from media_para_texto.core import (
    TIMEOUT_PADRAO_SEGUNDOS,
    ErroComando,
    ErroComandoFalhou,
    ErroComandoInvalido,
    ErroExecutavelNaoEncontrado,
    ErroTempoEsgotado,
    ResultadoComando,
    executar_comando,
    executar_comando_async,
)
from media_para_texto.core.executaveis import executar_ytdlp


class TestTimeoutPadrao(unittest.TestCase):
    """Garante que nenhum processo externo fique sem prazo por omissão."""

    def test_constante_vale_cinco_minutos(self):
        self.assertEqual(TIMEOUT_PADRAO_SEGUNDOS, 300.0)

    def test_assinaturas_usam_o_timeout_padrao(self):
        for funcao in (executar_comando, executar_comando_async):
            with self.subTest(funcao=funcao.__name__):
                padrao = inspect.signature(funcao).parameters["timeout"].default
                self.assertEqual(padrao, TIMEOUT_PADRAO_SEGUNDOS)


class TestExecucaoSincrona(unittest.TestCase):
    """Verifica o contrato de executar_comando (processo Python de teste)."""

    def test_captura_stdout_e_stderr_em_utf8(self):
        codigo = (
            "import sys;"
            "print('saída com acentuação: áéíóú ç');"
            "print('erro com acentuação: ãõ', file=sys.stderr)"
        )
        resultado = executar_comando([sys.executable, "-c", codigo])

        self.assertIsInstance(resultado, ResultadoComando)
        self.assertEqual(resultado.returncode, 0)
        self.assertTrue(resultado.sucesso)
        self.assertIn("áéíóú ç", resultado.stdout)
        self.assertIn("ãõ", resultado.stderr)
        self.assertEqual(resultado.comando[0], sys.executable)

    def test_callbacks_recebem_linhas_em_tempo_real(self):
        codigo = "print('primeira'); print('segunda')"
        linhas: list[str] = []
        resultado = executar_comando(
            [sys.executable, "-c", codigo],
            ao_stdout=linhas.append,
        )
        self.assertEqual(linhas, ["primeira", "segunda"])
        self.assertIn("primeira", resultado.stdout)

    def test_callback_de_stderr_separado(self):
        codigo = "import sys; print('fluxo de erro', file=sys.stderr)"
        erros: list[str] = []
        resultado = executar_comando(
            [sys.executable, "-c", codigo],
            ao_stderr=erros.append,
        )
        self.assertEqual(erros, ["fluxo de erro"])
        self.assertEqual(resultado.stdout, "")

    def test_mesclar_saida_encaminha_stderr_para_stdout(self):
        codigo = "import sys; print('tudo junto', file=sys.stderr)"
        linhas: list[str] = []
        resultado = executar_comando(
            [sys.executable, "-c", codigo],
            mesclar_saida=True,
            ao_stdout=linhas.append,
        )
        self.assertEqual(linhas, ["tudo junto"])
        self.assertIn("tudo junto", resultado.stdout)
        self.assertEqual(resultado.stderr, "")

    def test_codigo_de_saida_nao_zero_levanta_excecao(self):
        codigo = "import sys; print('falhou de propósito', file=sys.stderr); sys.exit(7)"
        with self.assertRaises(ErroComandoFalhou) as contexto:
            executar_comando([sys.executable, "-c", codigo], descricao="Teste")

        erro = contexto.exception
        self.assertEqual(erro.returncode, 7)
        self.assertEqual(erro.descricao, "Teste")
        self.assertIn("falhou de propósito", erro.stderr)
        self.assertIn("Teste", str(erro))
        self.assertIn("7", str(erro))

    def test_verificar_false_devolve_resultado_com_falha(self):
        codigo = "import sys; sys.exit(3)"
        resultado = executar_comando(
            [sys.executable, "-c", codigo], verificar=False
        )
        self.assertEqual(resultado.returncode, 3)
        self.assertFalse(resultado.sucesso)

    def test_executavel_ausente_gera_erro_claro(self):
        with self.assertRaises(ErroExecutavelNaoEncontrado) as contexto:
            executar_comando(["executavel-que-nao-existe-core"])
        self.assertIn("executavel-que-nao-existe-core", str(contexto.exception))
        self.assertIn("PATH", str(contexto.exception))

    def test_timeout_encerra_processo(self):
        codigo = "import time; time.sleep(10)"
        with self.assertRaises(ErroTempoEsgotado) as contexto:
            executar_comando(
                [sys.executable, "-c", codigo],
                timeout=0.2,
                descricao="Processo lento",
            )
        self.assertIn("Processo lento", str(contexto.exception))
        self.assertIn("0.2", str(contexto.exception))

    def test_cwd_e_path_como_argumento(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            pasta = Path(pasta_str)
            codigo = "from pathlib import Path; print(Path.cwd())"
            resultado = executar_comando(
                [Path(sys.executable), "-c", codigo],
                cwd=pasta,
            )
        self.assertEqual(Path(resultado.stdout.strip()), pasta.resolve())

    def test_ambiente_extra_e_repassado(self):
        codigo = "import os; print(os.environ['VARIAVEL_CORE'])"
        resultado = executar_comando(
            [sys.executable, "-c", codigo],
            ambiente={"VARIAVEL_CORE": "valor de teste"},
        )
        self.assertEqual(resultado.stdout.strip(), "valor de teste")

    def test_comando_vazio_ou_string_solta_e_rejeitado(self):
        with self.assertRaises(ErroComandoInvalido):
            executar_comando([])
        with self.assertRaises(ErroComandoInvalido):
            executar_comando("python -c print(1)")  # type: ignore[arg-type]
        with self.assertRaises(ErroComandoInvalido):
            executar_comando([sys.executable, ""])

    def test_timeout_invalido_e_rejeitado(self):
        with self.assertRaises(ErroComandoInvalido):
            executar_comando([sys.executable, "-c", "pass"], timeout=0)

    def test_excecao_em_callback_nao_trava_o_processo(self):
        codigo = "print('linha 1'); print('linha 2')"

        def callback(_: str) -> None:
            raise ValueError("falha proposital no callback")

        with self.assertRaises(ErroComando):
            executar_comando([sys.executable, "-c", codigo], ao_stdout=callback)


class TestExecucaoAssincrona(unittest.IsolatedAsyncioTestCase):
    """Verifica a versão asyncio, com o mesmo contrato da versão síncrona."""

    async def test_captura_utf8_e_callbacks(self):
        codigo = (
            "import sys;"
            "print('assíncrono ç');"
            "print('erro assíncrono ã', file=sys.stderr)"
        )
        linhas: list[str] = []
        erros: list[str] = []
        resultado = await executar_comando_async(
            [sys.executable, "-c", codigo],
            ao_stdout=linhas.append,
            ao_stderr=erros.append,
        )
        self.assertEqual(resultado.returncode, 0)
        self.assertIn("assíncrono ç", resultado.stdout)
        self.assertIn("erro assíncrono ã", resultado.stderr)
        self.assertEqual(linhas, ["assíncrono ç"])
        self.assertEqual(erros, ["erro assíncrono ã"])

    async def test_falha_levanta_excecao(self):
        codigo = "import sys; print('erro async', file=sys.stderr); sys.exit(4)"
        with self.assertRaises(ErroComandoFalhou) as contexto:
            await executar_comando_async([sys.executable, "-c", codigo])
        self.assertEqual(contexto.exception.returncode, 4)
        self.assertIn("erro async", contexto.exception.stderr)

    async def test_timeout_assincrono(self):
        codigo = "import time; time.sleep(10)"
        with self.assertRaises(ErroTempoEsgotado):
            await executar_comando_async(
                [sys.executable, "-c", codigo], timeout=0.2
            )

    async def test_mesclar_saida(self):
        codigo = "import sys; print('stderr vira stdout', file=sys.stderr)"
        resultado = await executar_comando_async(
            [sys.executable, "-c", codigo], mesclar_saida=True
        )
        self.assertIn("stderr vira stdout", resultado.stdout)
        self.assertEqual(resultado.stderr, "")

    async def test_executavel_ausente(self):
        with self.assertRaises(ErroExecutavelNaoEncontrado):
            await executar_comando_async(["executavel-que-nao-existe-async"])


class TestWrapperYtdlp(unittest.TestCase):
    """Verifica que o wrapper do yt-dlp usa a mesma camada de execução."""

    def test_versao_quando_disponivel(self):
        try:
            resultado = executar_ytdlp(["--version"], timeout=30)
        except ErroExecutavelNaoEncontrado:
            self.skipTest("yt-dlp não instalado no ambiente")
        self.assertEqual(resultado.returncode, 0)
        self.assertTrue(resultado.stdout.strip())


if __name__ == "__main__":
    unittest.main()
