"""
Testes da auditoria de memória (core.memoria).

Verificam o decorador, o bloco de contexto, a geração do relatório (terminal
e JSON) e a integração da flag ``--auditar-memoria`` na CLI. Nenhuma
dependência externa: apenas ``tracemalloc`` e a biblioteca padrão.
"""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from media_para_texto.core import memoria as core_memoria
from media_para_texto.core.memoria import (
    AlocacaoMemoria,
    MedicaoMemoria,
    RelatorioMemoria,
    auditoria_ativa,
    auditoria_memoria,
    deve_auditar_memoria,
    formatar_bytes,
    medir_memoria,
    medidor_memoria,
    memoria_rss,
)


class TestFormatacao(unittest.TestCase):
    """Verifica a formatação de tamanhos em bytes."""

    def test_unidades(self):
        self.assertEqual(formatar_bytes(512), "512 B")
        self.assertEqual(formatar_bytes(2048), "2.0 kB")
        self.assertEqual(formatar_bytes(5 * 1024 * 1024), "5.0 MB")

    def test_valor_negativo(self):
        self.assertTrue(formatar_bytes(-2048).startswith("-"))

    def test_desconhecido(self):
        self.assertEqual(formatar_bytes(None), "? B")


class TestMedidorMemoria(unittest.TestCase):
    """Verifica o bloco de contexto de medição."""

    def test_mede_o_delta_de_uma_alocacao(self):
        with medidor_memoria("bloco") as medicao:
            dados = [bytearray(1024) for _ in range(2048)]
            del dados

        self.assertGreater(medicao.delta, 0)
        self.assertGreater(medicao.pico, 0)
        self.assertGreaterEqual(medicao.duracao, 0.0)

    def test_memoria_liberada_nao_fica_retida(self):
        import gc

        with medidor_memoria("bloco") as medicao:
            dados = [bytearray(1024 * 1024) for _ in range(20)]  # 20 MB
            del dados
            gc.collect()

        # Os 20 MB foram liberados: a retenção final fica muito abaixo disso.
        self.assertLess(medicao.delta, 5 * 1024 * 1024)

    def test_lista_as_maiores_alocacoes(self):
        with medidor_memoria("bloco") as medicao:
            mantida = ["x" * 128 for _ in range(2000)]
            del mantida

        self.assertTrue(medicao.alocacoes)
        self.assertIsInstance(medicao.alocacoes[0], AlocacaoMemoria)
        self.assertIn(":", medicao.alocacoes[0].origem)


class TestDecorador(unittest.TestCase):
    """Verifica o decorador @medir_memoria."""

    def test_fora_da_auditoria_a_funcao_e_chamada_sem_medicao(self):
        chamadas: list[int] = []

        @medir_memoria
        def alvo(valor: int) -> int:
            chamadas.append(valor)
            return valor * 2

        self.assertEqual(alvo(21), 42)
        self.assertEqual(chamadas, [21])
        self.assertFalse(auditoria_ativa())

    def test_rotulo_customizado(self):
        @medir_memoria(rotulo="meu-rotulo")
        def alvo() -> None:
            return None

        with auditoria_memoria(rotulo="teste", arquivo_saida=None, imprimir=False):
            alvo()
            self.assertTrue(auditoria_ativa())

    def test_mede_dentro_da_auditoria(self):
        @medir_memoria
        def alvo() -> int:
            dados = [bytearray(512) for _ in range(1024)]
            del dados
            return 1

        with auditoria_memoria(rotulo="teste", imprimir=False, salvar=False) as auditoria:
            alvo()

        relatorio = auditoria.relatorio
        self.assertIsNotNone(relatorio)
        self.assertTrue(relatorio.medicoes)
        self.assertIn("alvo", relatorio.medicoes[0].rotulo)
        self.assertGreater(relatorio.medicoes[0].delta, 0)


class TestAuditoriaMemoria(unittest.TestCase):
    """Verifica a auditoria completa e o relatório gerado."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)
        self.arquivo = self.raiz / "memoria.json"

    def test_relatorio_tem_medicoes_e_e_salvo(self):
        with auditoria_memoria(
            rotulo="teste", arquivo_saida=self.arquivo, imprimir=False
        ) as auditoria:
            with medidor_memoria("etapa"):
                dados = [bytearray(256) for _ in range(512)]
                del dados

        relatorio = auditoria.relatorio
        self.assertIsNotNone(relatorio)
        self.assertEqual(relatorio.rotulo, "teste")
        self.assertEqual(len(relatorio.medicoes), 1)
        self.assertTrue(self.arquivo.exists())

        dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        self.assertEqual(dados["rotulo"], "teste")
        self.assertEqual(len(dados["medicoes"]), 1)
        self.assertIn("delta", dados["medicoes"][0])

    def test_impressao_estruturada_no_terminal(self):
        fluxo = io.StringIO()
        with auditoria_memoria(
            rotulo="teste", arquivo_saida=None, imprimir=False, salvar=False
        ) as auditoria:
            with medidor_memoria("etapa-de-teste"):
                pass

        core_memoria.imprimir_relatorio(auditoria.relatorio, saida=fluxo)
        texto = fluxo.getvalue()
        self.assertIn("AUDITORIA DE MEMÓRIA", texto)
        self.assertIn("etapa-de-teste", texto)
        self.assertIn("RESUMO", texto)

    def test_sem_salvar_nao_cria_arquivo(self):
        destino = self.raiz / "nao-deve-existir.json"
        with auditoria_memoria(
            rotulo="teste", arquivo_saida=destino, imprimir=False, salvar=False
        ):
            pass
        self.assertFalse(destino.exists())

    def test_auditoria_encerra_o_rastreio(self):
        with auditoria_memoria(
            rotulo="teste", arquivo_saida=None, imprimir=False, salvar=False
        ):
            self.assertTrue(auditoria_ativa())
        self.assertFalse(auditoria_ativa())


class TestMedicaoDeProcesso(unittest.TestCase):
    """Verifica as leituras de RSS do processo."""

    def test_rss_devolve_valor_ou_none(self):
        valor = memoria_rss()
        self.assertTrue(valor is None or valor > 0)


class TestDeteccaoDaFlag(unittest.TestCase):
    """Verifica a detecção da flag --auditar-memoria."""

    def test_flag_presente_e_detectada(self):
        self.assertTrue(deve_auditar_memoria(["--arquivo", "x.mp4", "--auditar-memoria"]))

    def test_flag_ausente(self):
        self.assertFalse(deve_auditar_memoria(["--arquivo", "x.mp4"]))


class TestResolverScriptPython(unittest.TestCase):
    """Verifica o reconhecimento do script Python no wrapper de auditoria."""

    def test_script_python_direto(self):
        self.assertEqual(
            core_memoria._resolver_script_python(["main.py", "--pdf", "a.pdf"]),
            ["main.py", "--pdf", "a.pdf"],
        )

    def test_interpretador_python(self):
        self.assertEqual(
            core_memoria._resolver_script_python(
                ["python", "main.py", "--pdf", "a.pdf"]
            ),
            ["main.py", "--pdf", "a.pdf"],
        )

    def test_comando_externo(self):
        self.assertIsNone(core_memoria._resolver_script_python(["ffmpeg", "-i", "a"]))

    def test_comando_vazio(self):
        self.assertIsNone(core_memoria._resolver_script_python([]))


class TestRelatorioSerializavel(unittest.TestCase):
    """Verifica a conversão do relatório para dicionário/JSON."""

    def test_para_dicionario_tem_campos_esperados(self):
        relatorio = RelatorioMemoria(
            rotulo="teste",
            inicio="2026-01-01T00:00:00",
            duracao=1.5,
            rss_inicial=100,
            rss_final=200,
            pico_rss=300,
            memoria_inicial=10,
            memoria_final=20,
            medicoes=[
                MedicaoMemoria(
                    rotulo="etapa",
                    delta=5,
                    pico=50,
                    memoria_inicial=10,
                    alocacoes=(AlocacaoMemoria("a.py", 1, 2, 3),),
                )
            ],
        )
        dados = relatorio.para_dicionario()
        self.assertEqual(dados["rotulo"], "teste")
        self.assertEqual(dados["retencao"], 10)
        self.assertEqual(dados["medicoes"][0]["alocacoes"][0]["origem"], "a.py:1")
        json.dumps(dados)  # precisa ser serializável


class TestIntegracaoCli(unittest.TestCase):
    """Verifica a flag --auditar-memoria no main() da CLI."""

    def setUp(self):
        from media_para_texto.cli import principal

        self.principal = principal
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.raiz = Path(self._pasta.name)
        self.arquivo = self.raiz / "memoria.json"

    def test_cli_audita_e_grava_o_relatorio(self):
        from media_para_texto.cli.principal import main

        with mock.patch.object(
            core_memoria, "ARQUIVO_RELATORIO_PADRAO", str(self.arquivo)
        ), mock.patch.object(
            self.principal, "coletar_midias", return_value=([], False)
        ), mock.patch.object(
            self.principal, "detectar_ambiente", return_value=mock.MagicMock()
        ), mock.patch.object(
            self.principal, "criar_motor"
        ):
            with mock.patch("sys.stdout", new=io.StringIO()):
                codigo = main(["--arquivo", "inexistente.mp4", "--auditar-memoria"])

        self.assertIn(codigo, (0, 1))
        self.assertTrue(self.arquivo.exists())
        dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
        self.assertEqual(dados["rotulo"], "cli")


if __name__ == "__main__":
    unittest.main()
