# Registro de alterações (Changelog)

Formato inspirado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/);
versionamento [SemVer](https://semver.org/). A versão corrente vive em
`media_para_texto/versao.py` (fonte única, exibida por `--versao`).

## [2.0.0] — 2026-11-10

### Adicionado

- **Downloader integrado**: `--url` baixa mídias (YouTube, Instagram etc.)
  via yt-dlp para `./temp_downloads` e as processa em seguida; suporte a
  playlists, cookies via variável `YTDLP_COOKIES` e diagnóstico do yt-dlp
  em `--diagnostico`.
- **Legendagem**: `--legendar` gera o `.srt` e queima a legenda no vídeo via
  FFmpeg/libass, produzindo `<nome>_legendado.mp4`.
- `--pasta-saida` (com atalhos `-o`/`--saida`) para destinar .md/.srt/vídeo
  legendado a uma pasta própria.

### Alterado

- Reorganização em módulos por domínio: pacotes `cli/`, `extracao/`, `saida/`,
  `transcricao/` (com fábrica isolada em `fabrica.py`) e `utils/`; versão
  centralizada em `versao.py`.
- Módulo de download encapsulado: `baixar_midia(url, destino)` recebe apenas
  a URL e o diretório, devolvendo os caminhos ao orquestrador — único ponto
  do programa que conhece o yt-dlp.

## [1.0.0]

### Adicionado

- Pipeline local e determinístico: FFmpeg extrai o áudio (WAV mono 16 kHz),
  motores STT plugáveis transcrevem (faster-whisper com GPU NVIDIA/CUDA ou
  CPU; whisper.cpp como alternativa) e a saída sai em Markdown (.md) com
  marcações de tempo `[MM:SS]` e blocos agrupados para RAG.
- Detecção automática de hardware (GPU/CUDA via CTranslate2 + nvidia-smi),
  seleção automática de modelo e precisão, retomada de lotes (pula .md
  existente), processamento recursivo de pastas e `converter.sh`.
