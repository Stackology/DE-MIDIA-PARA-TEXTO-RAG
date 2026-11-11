"""
Testes do módulo media_para_texto.download (yt-dlp).

Os casos rodam sem rede: validam o tratamento de erros, a montagem das
opções, a consulta de versão e a extração dos caminhos baixados a partir
da estrutura de resposta do yt-dlp.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

from media_para_texto.download import (
    VARIAVEL_COOKIES,
    ErroDownload,
    _criar_hook_progresso,
    _montar_opcoes,
    _montar_opcoes_apenas_audio,
    baixar_midia,
    baixar_midia_apenas_audio,
    extrair_caminhos_baixados,
    versao_ytdlp,
)


class TestMontarOpcoes(unittest.TestCase):
    """Verifica a montagem das opções do yt-dlp (sem rede)."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        # Garante ambiente limpo entre testes.
        self._cookies_original = os.environ.pop(VARIAVEL_COOKIES, None)

    def tearDown(self):
        self._pasta.cleanup()
        if self._cookies_original is not None:
            os.environ[VARIAVEL_COOKIES] = self._cookies_original

    def test_opcoes_padrao(self):
        opcoes = _montar_opcoes(self.raiz)
        self.assertIn(str(self.raiz), opcoes["outtmpl"])
        self.assertEqual(opcoes["format"], "bv*+ba/b")
        self.assertEqual(opcoes["merge_output_format"], "mp4")
        self.assertNotIn("cookiefile", opcoes)

    def test_formato_de_video_configuravel(self):
        opcoes = _montar_opcoes(self.raiz, "mkv")
        self.assertEqual(opcoes["merge_output_format"], "mkv")
        self.assertEqual(opcoes["format"], "bv*+ba/b")

    def test_formato_de_video_invalido_gera_erro_claro(self):
        with self.assertRaises(ErroDownload) as contexto:
            _montar_opcoes(self.raiz, "avi")
        self.assertIn("não suportado", str(contexto.exception))

    def test_cookies_configurados_sao_incluidos(self):
        arquivo = self.raiz / "cookies.txt"
        arquivo.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
        os.environ[VARIAVEL_COOKIES] = str(arquivo)
        opcoes = _montar_opcoes(self.raiz)
        self.assertEqual(opcoes["cookiefile"], str(arquivo))

    def test_cookies_inexistentes_geram_erro_claro(self):
        os.environ[VARIAVEL_COOKIES] = str(self.raiz / "nao_existe.txt")
        with self.assertRaises(ErroDownload) as contexto:
            _montar_opcoes(self.raiz)
        self.assertIn(VARIAVEL_COOKIES, str(contexto.exception))


class TestVersaoYtdlp(unittest.TestCase):
    """Verifica a consulta de versão — único contato com a biblioteca fora do download."""

    def test_ausente_retorna_none(self):
        # Simula a biblioteca não instalada: entrada None em sys.modules faz
        # 'import yt_dlp' levantar ImportError de forma determinística.
        original = sys.modules.get("yt_dlp")
        sys.modules["yt_dlp"] = None
        try:
            self.assertIsNone(versao_ytdlp())
        finally:
            if original is not None:
                sys.modules["yt_dlp"] = original
            else:
                sys.modules.pop("yt_dlp", None)

    def test_instalada_retorna_a_versao_da_biblioteca(self):
        try:
            import yt_dlp
        except ImportError:
            self.skipTest("yt-dlp não instalado no ambiente")
        self.assertEqual(versao_ytdlp(), str(yt_dlp.version.__version__))


class TestBaixarMidia(unittest.TestCase):
    """Verifica o tratamento de erros do download."""

    def setUp(self):
        # Cookies acidentalmente configurados não devem vazar para os testes.
        self._cookies_original = os.environ.pop(VARIAVEL_COOKIES, None)

    def tearDown(self):
        if self._cookies_original is not None:
            os.environ[VARIAVEL_COOKIES] = self._cookies_original

    def test_yt_dlp_ausente_gera_erro_claro(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            original = sys.modules.get("yt_dlp")
            sys.modules["yt_dlp"] = None
            try:
                with self.assertRaises(ErroDownload) as contexto:
                    baixar_midia("https://exemplo.com/video", Path(pasta_str))
            finally:
                if original is not None:
                    sys.modules["yt_dlp"] = original
                else:
                    sys.modules.pop("yt_dlp", None)
        self.assertIn("pip install yt-dlp", str(contexto.exception))

    def test_url_vazia(self):
        # URL vazia deve falhar no yt-dlp e ser envolvida em ErroDownload.
        with tempfile.TemporaryDirectory() as pasta_str:
            with self.assertRaises(ErroDownload):
                baixar_midia("", Path(pasta_str))

    def test_destino_inacessivel_gera_erro_claro(self):
        # Um caminho que existe como ARQUIVO não pode virar pasta de download.
        with tempfile.TemporaryDirectory() as pasta_str:
            arquivo = Path(pasta_str) / "sou_um_arquivo"
            arquivo.write_text("x", encoding="utf-8")
            with self.assertRaises(ErroDownload) as contexto:
                baixar_midia("https://exemplo.com/video", arquivo)
        self.assertIn("inacessível", str(contexto.exception))


class TestMontarOpcoesApenasAudio(unittest.TestCase):
    """Verifica as opções do modo apenas áudio (MP3)."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self._cookies_original = os.environ.pop(VARIAVEL_COOKIES, None)

    def tearDown(self):
        self._pasta.cleanup()
        if self._cookies_original is not None:
            os.environ[VARIAVEL_COOKIES] = self._cookies_original

    def test_melhor_audio_e_conversao_para_mp3(self):
        opcoes = _montar_opcoes_apenas_audio(self.raiz)
        self.assertEqual(opcoes["format"], "ba/b")
        self.assertNotIn("merge_output_format", opcoes)  # Sem vídeo: nada a unificar.
        self.assertEqual(opcoes["postprocessors"][0]["preferredcodec"], "mp3")
        self.assertEqual(opcoes["postprocessors"][0]["preferredquality"], "192")

    def test_formato_wav_sem_taxa_de_bits(self):
        opcoes = _montar_opcoes_apenas_audio(self.raiz, "wav")
        postprocessador = opcoes["postprocessors"][0]
        self.assertEqual(postprocessador["preferredcodec"], "wav")
        # WAV é sem perda: taxa de bits fixa não se aplica.
        self.assertNotIn("preferredquality", postprocessador)

    def test_formato_flac_sem_taxa_de_bits(self):
        opcoes = _montar_opcoes_apenas_audio(self.raiz, "flac")
        self.assertEqual(opcoes["postprocessors"][0]["preferredcodec"], "flac")
        self.assertNotIn("preferredquality", opcoes["postprocessors"][0])

    def test_formato_de_audio_invalido_gera_erro_claro(self):
        with self.assertRaises(ErroDownload) as contexto:
            _montar_opcoes_apenas_audio(self.raiz, "aiff")
        self.assertIn("não suportado", str(contexto.exception))

    def test_compartilha_nome_e_cookies_com_o_modo_video(self):
        arquivo = self.raiz / "cookies.txt"
        arquivo.write_text("# Netscape HTTP Cookie File\n", encoding="utf-8")
        os.environ[VARIAVEL_COOKIES] = str(arquivo)
        opcoes = _montar_opcoes_apenas_audio(self.raiz)
        self.assertEqual(opcoes["cookiefile"], str(arquivo))
        self.assertIn(str(self.raiz), opcoes["outtmpl"])


class TestBaixarMidiaApenasAudio(unittest.TestCase):
    """Verifica o tratamento de erros do modo apenas áudio (paridade com baixar_midia)."""

    def setUp(self):
        self._cookies_original = os.environ.pop(VARIAVEL_COOKIES, None)

    def tearDown(self):
        if self._cookies_original is not None:
            os.environ[VARIAVEL_COOKIES] = self._cookies_original

    def test_yt_dlp_ausente_gera_erro_claro(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            original = sys.modules.get("yt_dlp")
            sys.modules["yt_dlp"] = None
            try:
                with self.assertRaises(ErroDownload) as contexto:
                    baixar_midia_apenas_audio(
                        "https://exemplo.com/video", Path(pasta_str)
                    )
            finally:
                if original is not None:
                    sys.modules["yt_dlp"] = original
                else:
                    sys.modules.pop("yt_dlp", None)
        self.assertIn("pip install yt-dlp", str(contexto.exception))

    def test_destino_inacessivel_gera_erro_claro(self):
        with tempfile.TemporaryDirectory() as pasta_str:
            arquivo = Path(pasta_str) / "sou_um_arquivo"
            arquivo.write_text("x", encoding="utf-8")
            with self.assertRaises(ErroDownload) as contexto:
                baixar_midia_apenas_audio("https://exemplo.com/video", arquivo)
        self.assertIn("inacessível", str(contexto.exception))


class TestExtrairCaminhos(unittest.TestCase):
    """Verifica a leitura dos caminhos na resposta do yt-dlp."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.raiz = Path(self._pasta.name)
        self.video = self.raiz / "meu video.mp4"
        self.video.write_bytes(b"conteudo ficticio")

    def tearDown(self):
        self._pasta.cleanup()

    def test_midia_unica(self):
        informacao = {"filepath": str(self.video)}
        self.assertEqual(extrair_caminhos_baixados(informacao, self.raiz), [self.video])

    def test_midia_unica_formato_atual_do_yt_dlp(self):
        # Versões recentes registram o caminho final em requested_downloads
        # (já com o merge de vídeo+áudio aplicado).
        informacao = {
            "requested_downloads": [
                {
                    "filepath": str(self.video),
                    "filename": "temporario.f395.mp4",  # Pré-merge: deve ser ignorado.
                }
            ]
        }
        self.assertEqual(extrair_caminhos_baixados(informacao, self.raiz), [self.video])

    def test_playlist_multiplos_arquivos(self):
        segundo = self.raiz / "segundo.mp4"
        segundo.write_bytes(b"x")
        informacao = {
            "entries": [
                {"filepath": str(self.video)},
                {"_filename": str(segundo)},
                None,  # Entrada falha deve ser ignorada sem quebrar o lote.
                {"title": "sem arquivo"},
            ]
        }
        caminhos = extrair_caminhos_baixados(informacao, self.raiz)
        self.assertEqual(caminhos, [self.video, segundo])

    def test_duplicatas_sao_desconsideradas(self):
        # O mesmo arquivo declarado em estruturas diferentes entra uma única vez.
        informacao = {
            "requested_downloads": [{"filepath": str(self.video)}],
            "filepath": str(self.video),
        }
        self.assertEqual(extrair_caminhos_baixados(informacao, self.raiz), [self.video])

    def test_caminho_relativo_resolvido_pela_pasta(self):
        informacao = {"filepath": self.video.name}
        self.assertEqual(extrair_caminhos_baixados(informacao, self.raiz), [self.video])

    def test_nenhum_arquivo_baixado(self):
        with self.assertRaises(ErroDownload):
            extrair_caminhos_baixados({"entries": [{}]}, self.raiz)


class TestHookDeProgresso(unittest.TestCase):
    """Verifica o hook de progresso repassado ao yt-dlp (sem rede)."""

    def test_repassa_fracao_baixada(self):
        fracoes: list[float] = []
        hook = _criar_hook_progresso(fracoes.append)
        hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100})
        self.assertEqual(fracoes, [0.5])

    def test_usa_total_estimado_quando_nao_ha_total(self):
        fracoes: list[float] = []
        hook = _criar_hook_progresso(fracoes.append)
        hook(
            {
                "status": "downloading",
                "downloaded_bytes": 25,
                "total_bytes_estimate": 100,
            }
        )
        self.assertEqual(fracoes, [0.25])

    def test_ignora_status_final(self):
        fracoes: list[float] = []
        hook = _criar_hook_progresso(fracoes.append)
        hook({"status": "finished", "downloaded_bytes": 100, "total_bytes": 100})
        self.assertEqual(fracoes, [])

    def test_sem_total_nao_reporta(self):
        fracoes: list[float] = []
        hook = _criar_hook_progresso(fracoes.append)
        hook({"status": "downloading", "downloaded_bytes": 10})
        self.assertEqual(fracoes, [])

    def test_fracao_limitada_a_um(self):
        fracoes: list[float] = []
        hook = _criar_hook_progresso(fracoes.append)
        hook({"status": "downloading", "downloaded_bytes": 150, "total_bytes": 100})
        self.assertEqual(fracoes, [1.0])


if __name__ == "__main__":
    unittest.main()
