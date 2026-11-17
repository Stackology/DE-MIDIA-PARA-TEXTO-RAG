"""
Testes dos parâmetros finos de hardware (media_para_texto.configuracao).

Módulo puro (sem widgets): os casos cobrem os catálogos de opções, a
conversão para as opções do backend (OpcoesMotor) e a equivalência com as
flags da linha de comando.
"""

import unittest

from media_para_texto.configuracao import (
    CONFIGURACAO_PADRAO,
    OPCION_DISPOSITIVO_PADRAO,
    OPCION_MODELO_PADRAO,
    OPCION_MOTOR_PADRAO,
    OPCION_PRECISAO_PADRAO,
    OPCIONES_DISPOSITIVO,
    OPCIONES_MODELO,
    OPCIONES_MOTOR,
    OPCIONES_PRECISAO,
    ConfiguracaoAvancada,
    configuracao_de_rotulos,
    dispositivo_por_rotulo,
    modelo_por_rotulo,
    motor_por_rotulo,
    precisao_por_rotulo,
)
from media_para_texto.hardware import AmbienteHardware


class TestCatalogos(unittest.TestCase):
    """Verifica os catálogos de opções do painel avançado."""

    def test_opcoes_padrao_sao_automáticas(self):
        self.assertEqual(OPCION_MOTOR_PADRAO.codigo, "auto")
        self.assertEqual(OPCION_DISPOSITIVO_PADRAO.codigo, "auto")
        self.assertIsNone(OPCION_PRECISAO_PADRAO.codigo)
        self.assertIsNone(OPCION_MODELO_PADRAO.codigo)

    def test_dispositivos_aceitam_os_valores_da_cli(self):
        codigos = [opcao.codigo for opcao in OPCIONES_DISPOSITIVO]
        self.assertEqual(codigos, ["auto", "cuda", "cpu"])

    def test_motores_aceitam_os_valores_da_cli(self):
        codigos = [opcao.codigo for opcao in OPCIONES_MOTOR]
        self.assertEqual(codigos, ["auto", "faster-whisper", "whisper.cpp"])

    def test_precisoes_aceitam_os_valores_da_cli(self):
        codigos = [opcao.codigo for opcao in OPCIONES_PRECISAO if opcao.codigo]
        self.assertEqual(
            codigos, ["float16", "int8_float16", "int8", "float32"]
        )

    def test_modelos_tem_os_tamanhos_usuais(self):
        codigos = [opcao.codigo for opcao in OPCIONES_MODELO if opcao.codigo]
        self.assertEqual(
            codigos, ["tiny", "base", "small", "medium", "large-v3"]
        )

    def test_resolvedores_por_rotulo(self):
        self.assertEqual(dispositivo_por_rotulo("GPU (CUDA)").codigo, "cuda")
        self.assertEqual(motor_por_rotulo("whisper.cpp").codigo, "whisper.cpp")
        self.assertEqual(precisao_por_rotulo("int8_float16").codigo, "int8_float16")
        self.assertEqual(modelo_por_rotulo("medium").codigo, "medium")

    def test_resolvedores_rejeitam_rotulo_desconhecido(self):
        with self.assertRaises(ValueError):
            dispositivo_por_rotulo("GPU Quântica")
        with self.assertRaises(ValueError):
            motor_por_rotulo("deepseek")
        with self.assertRaises(ValueError):
            precisao_por_rotulo("int4")
        with self.assertRaises(ValueError):
            modelo_por_rotulo("gigante")


class TestConfiguracaoAvancada(unittest.TestCase):
    """Verifica a configuração e suas conversões."""

    def test_padrao_e_totalmente_automatico(self):
        self.assertEqual(CONFIGURACAO_PADRAO.motor, "auto")
        self.assertEqual(CONFIGURACAO_PADRAO.dispositivo, "auto")
        self.assertIsNone(CONFIGURACAO_PADRAO.tipo_computacao)
        self.assertIsNone(CONFIGURACAO_PADRAO.modelo)
        self.assertIsNone(CONFIGURACAO_PADRAO.threads)
        self.assertFalse(CONFIGURACAO_PADRAO.permitir_download_modelo)

    def test_para_opcoes_motor_repassa_os_parametros(self):
        configuracao = ConfiguracaoAvancada(
            motor="faster-whisper",
            dispositivo="cuda",
            tipo_computacao="int8_float16",
            modelo="medium",
            threads=8,
            permitir_download_modelo=True,
        )
        opcoes = configuracao.para_opcoes_motor(idioma="pt", tarefa="traduzir")
        self.assertEqual(opcoes.motor, "faster-whisper")
        self.assertEqual(opcoes.dispositivo, "cuda")
        self.assertEqual(opcoes.tipo_computacao, "int8_float16")
        self.assertEqual(opcoes.modelo, "medium")
        self.assertEqual(opcoes.threads, 8)
        self.assertEqual(opcoes.idioma, "pt")
        self.assertEqual(opcoes.tarefa, "traduzir")
        self.assertTrue(opcoes.permitir_download_modelo)

    def test_padrao_gera_opcoes_equivalentes_a_cli(self):
        opcoes = CONFIGURACAO_PADRAO.para_opcoes_motor()
        self.assertEqual(opcoes.motor, "auto")
        self.assertEqual(opcoes.dispositivo, "auto")
        self.assertIsNone(opcoes.tipo_computacao)
        self.assertIsNone(opcoes.modelo)
        self.assertIsNone(opcoes.threads)
        self.assertIsNone(opcoes.idioma)

    def test_argumentos_cli_somente_com_valores_diferentes_do_padrao(self):
        self.assertEqual(CONFIGURACAO_PADRAO.para_argumentos_cli(), {})
        configuracao = ConfiguracaoAvancada(
            motor="faster-whisper",
            dispositivo="cpu",
            tipo_computacao="int8",
            modelo="small",
            threads=4,
            permitir_download_modelo=True,
        )
        self.assertEqual(
            configuracao.para_argumentos_cli(),
            {
                "--motor": "faster-whisper",
                "--dispositivo": "cpu",
                "--tipo-computacao": "int8",
                "--modelo": "small",
                "--threads": "4",
                "--baixar-modelo": "",
            },
        )

    def test_comando_cli_monta_uma_linha_equivalente(self):
        configuracao = ConfiguracaoAvancada(dispositivo="cuda")
        comando = configuracao.comando_cli("https://youtu.be/x")
        self.assertIn("--url", comando)
        self.assertIn("https://youtu.be/x", comando)
        self.assertIn("--dispositivo cuda", comando)
        self.assertNotIn("--motor", comando)

    def test_comando_cli_flag_booleana_sem_valor_sobrando(self):
        configuracao = ConfiguracaoAvancada(permitir_download_modelo=True)
        comando = configuracao.comando_cli()
        self.assertIn("--baixar-modelo", comando.split())
        self.assertNotIn("--baixar-modelo  ", comando)
        self.assertFalse(comando.endswith(" "))

    def test_resumo_resolve_o_automatico_com_o_ambiente(self):
        ambiente = AmbienteHardware(
            dispositivo="cuda",
            motor="faster-whisper",
            modelo_recomendado="medium",
            tipo_computacao="float16",
            nucleos_cpu=16,
            gpus=(("NVIDIA GeForce RTX 3060", 12288),),
            nome_gpu="NVIDIA GeForce RTX 3060",
            vram_total_mb=12288,
            cuda_utilizavel=True,
            gpu_fisica_detectada=True,
        )
        resumo = CONFIGURACAO_PADRAO.resumo(ambiente)
        self.assertIn("faster-whisper", resumo)
        self.assertIn("cuda", resumo)
        self.assertIn("float16", resumo)
        self.assertIn("medium", resumo)

    def test_resumo_respeita_as_choices_do_usuario(self):
        configuracao = ConfiguracaoAvancada(
            dispositivo="cpu", tipo_computacao="int8", modelo="tiny"
        )
        resumo = configuracao.resumo()
        self.assertIn("cpu", resumo)
        self.assertIn("int8", resumo)
        self.assertIn("tiny", resumo)

    def test_validar_rejeita_valores_fora_do_dominio(self):
        with self.assertRaises(ValueError):
            ConfiguracaoAvancada(motor="deepseek").validar()
        with self.assertRaises(ValueError):
            ConfiguracaoAvancada(dispositivo="tpu").validar()
        with self.assertRaises(ValueError):
            ConfiguracaoAvancada(tipo_computacao="int4").validar()
        with self.assertRaises(ValueError):
            ConfiguracaoAvancada(threads=0).validar()

    def test_dicionario_espelha_os_campos(self):
        configuracao = ConfiguracaoAvancada(
            motor="whisper.cpp",
            dispositivo="cpu",
            threads=2,
            permitir_download_modelo=True,
        )
        self.assertEqual(
            configuracao.para_dicionario(),
            {
                "motor": "whisper.cpp",
                "dispositivo": "cpu",
                "tipo_computacao": None,
                "modelo": None,
                "threads": 2,
                "permitir_download_modelo": True,
            },
        )


class TestConfiguracaoDeRotulos(unittest.TestCase):
    """Verifica a montagem da configuração a partir dos rótulos da tela."""

    def test_monta_a_configuracao_escolhida(self):
        configuracao = configuracao_de_rotulos(
            motor="faster-whisper",
            dispositivo="GPU (CUDA)",
            precisao="int8_float16",
            modelo="medium",
            threads="8",
            permitir_download_modelo=True,
        )
        self.assertEqual(configuracao.motor, "faster-whisper")
        self.assertEqual(configuracao.dispositivo, "cuda")
        self.assertEqual(configuracao.tipo_computacao, "int8_float16")
        self.assertEqual(configuracao.modelo, "medium")
        self.assertEqual(configuracao.threads, 8)
        self.assertTrue(configuracao.permitir_download_modelo)

    def test_threads_vazio_deixa_o_automatico(self):
        configuracao = configuracao_de_rotulos(
            motor="Automático (melhor instalado)",
            dispositivo="Automático (GPU quando disponível)",
            precisao="Automático (float16 na GPU, int8 na CPU)",
            modelo="Automático (conforme o hardware)",
            threads="",
        )
        self.assertIsNone(configuracao.threads)
        self.assertEqual(configuracao, CONFIGURACAO_PADRAO)

    def test_threads_invalido_rejeitado(self):
        with self.assertRaises(ValueError):
            configuracao_de_rotulos(
                motor="Automático (melhor instalado)",
                dispositivo="CPU",
                precisao="int8",
                modelo="tiny",
                threads="muitos",
            )

    def test_rotulo_desconhecido_rejeitado(self):
        with self.assertRaises(ValueError):
            configuracao_de_rotulos(
                motor="deepseek",
                dispositivo="CPU",
                precisao="int8",
                modelo="tiny",
            )


if __name__ == "__main__":
    unittest.main()
