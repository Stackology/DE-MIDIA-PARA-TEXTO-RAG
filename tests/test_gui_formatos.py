"""
Testes do catálogo de formatos de mídia da GUI (gui.formatos).

Módulo puro (sem widgets): valida a ordem das opções, o padrão e a resolução
do rótulo exibido no seletor para tipo/extensão consumidos pelo trabalhador.
"""

import unittest

from media_para_texto.gui.formatos import (
    FORMATO_PADRAO,
    FORMATOS,
    TIPO_AUDIO,
    TIPO_GIF,
    TIPO_VIDEO,
    FormatoMidia,
    formato_por_rotulo,
)


class TestCatalogoDeFormatos(unittest.TestCase):
    """Verifica o catálogo de formatos oferecido pelo seletor."""

    def test_padrao_e_video_mp4(self):
        self.assertEqual(FORMATO_PADRAO.rotulo, "Vídeo Completo (MP4)")
        self.assertEqual(FORMATO_PADRAO.tipo, TIPO_VIDEO)
        self.assertEqual(FORMATO_PADRAO.extensao, "mp4")

    def test_wav_entre_as_opcoes_de_audio(self):
        rotulos = [formato.rotulo for formato in FORMATOS]
        self.assertIn("Apenas Áudio (WAV)", rotulos)
        self.assertIn("Apenas Áudio (MP3)", rotulos)
        self.assertIn("Apenas Áudio (FLAC)", rotulos)
        self.assertIn("Vídeo Completo (MKV)", rotulos)

    def test_catalogo_cobre_video_audio_e_gif(self):
        tipos = {formato.tipo for formato in FORMATOS}
        self.assertEqual(tipos, {TIPO_VIDEO, TIPO_AUDIO, TIPO_GIF})

    def test_gif_animado_para_whatsapp(self):
        formato = formato_por_rotulo("GIF Animado (WhatsApp)")
        self.assertEqual(formato.tipo, TIPO_GIF)
        self.assertEqual(formato.extensao, "gif")

    def test_rotulos_sao_unicos(self):
        rotulos = [formato.rotulo for formato in FORMATOS]
        self.assertEqual(len(rotulos), len(set(rotulos)))

    def test_extensoes_sao_unicas_por_tipo(self):
        combinacoes = {(formato.tipo, formato.extensao) for formato in FORMATOS}
        self.assertEqual(len(combinacoes), len(FORMATOS))

    def test_resolve_rotulo_para_formato(self):
        formato = formato_por_rotulo("Apenas Áudio (WAV)")
        self.assertIsInstance(formato, FormatoMidia)
        self.assertEqual(formato.tipo, TIPO_AUDIO)
        self.assertEqual(formato.extensao, "wav")

    def test_rotulo_desconhecido_levanta_erro(self):
        with self.assertRaises(ValueError) as contexto:
            formato_por_rotulo("Vídeo Completo (AVI)")
        self.assertIn("desconhecido", str(contexto.exception))


if __name__ == "__main__":
    unittest.main()
