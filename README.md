# Conversor de Mídia para Texto & Downloader (RAG)

Programa **local e determinístico** que converte mídias em texto para uso em
RAG. Aceita **arquivos locais** (vídeo ou áudio — mp4, mkv, mov, mp3, wav,
flac, entre outros) ou **URLs da internet** (YouTube, Instagram e centenas de
sites via yt-dlp). O áudio é extraído com FFmpeg, a fala é transcrita com
modelos de IA locais e o resultado são arquivos **Markdown (.md)** com marcas
de tempo `[MM:SS]` e **legendas (.srt)** — com a opção de **queimar a legenda
no vídeo** (`--legendar`), gerando um MP4 legendado pronto para compartilhar,
ou de **converter o vídeo em GIF animado** (`--gif`).

- 100% local: nenhuma API em nuvem, nenhum processamento externo, privacidade total.
- **Interface gráfica** (`python main.py`, sem argumentos): janela moderna com download + transcrição em segundo plano, sem travar a tela.
- Downloader integrado: `--url` baixa a mídia (yt-dlp) e processa em seguida.
- Adapta-se ao hardware: GPU NVIDIA (CUDA) quando disponível, CPU otimizada quando não.
- Idioma padrão `pt` (Português), forçável ou automático (`--idioma auto`).
- Saída determinística: mesma entrada + mesmo modelo = mesmo resultado.

---

## Requisitos

| Item | Obrigatório? | Observação |
|---|---|---|
| Python 3.10+ | Sim | Testado em Python 3.14 (Compatível com 3.15+) |
| FFmpeg + ffprobe | Sim | `sudo apt install ffmpeg` (Linux) |
| Biblioteca Tk do sistema | Só p/ GUI atual | Manjaro/Arch: `sudo pacman -S tk` · Debian/Ubuntu: `sudo apt install python3-tk` |
| customtkinter | Só p/ GUI atual | `pip install customtkinter` (já incluso no requirements.txt) |
| flet | Só p/ GUI em migração | `pip install flet` (já incluso no requirements.txt) |
| faster-whisper | Sim (motor primário) | `pip install faster-whisper` |
| yt-dlp | Sim (download por URL) | `pip install yt-dlp` |
| pymupdf (ou pdfplumber) | Sim p/ modo `--pdf` | `pip install pymupdf` (já incluso no requirements.txt) |
| nvidia-cublas-cu12 | Só p/ GPU* | Ver seção [GPU NVIDIA](#gpu-nvidia-cuda) |
| whisper.cpp | Opcional (motor alternativo) | Binário compilado + modelo GGML |
| PyInstaller | Só p/ build | `pip install pyinstaller` — gera o binário e o AppDir |
| appimagetool | Só p/ AppImage | Opcional; sem ele o script deixa o `AppDir/` pronto |

\* Apenas em máquinas com GPU NVIDIA cujo sistema não tenha o CUDA Toolkit 12 instalado. Os pacotes `nvidia-*` instalados via pip fornecem as bibliotecas necessárias de forma portátil.

> Sem a Tk instalada, `python main.py` (sem argumentos) avisa com a instrução
> de instalação exata e encerra — a CLI continua 100% funcional.

## Instalação

```bash
# 1. Crie um ambiente virtual e ative-o
python3 -m venv .venv
source .venv/bin/activate

# 2. Instale as dependências (FFmpeg deve estar no sistema)
pip install -r requirements.txt

# 3. (Opcional, máquinas com GPU NVIDIA) suporte a CUDA sem toolkit:
pip install -r requirements-gpu.txt
```

> **Modelos e privacidade:** nada é baixado implicitamente. Se o modelo de
> transcrição ainda não estiver no cache local, a execução falha com instruções;
> autorize o download com `--baixar-modelo` (CLI) ou com a caixa **Permitir
> download de modelos** no painel avançado (GUI). Depois do primeiro download,
> a execução é totalmente offline.

## Build e empacotamento (Release 1.0.0)

O binário Linux é gerado com **PyInstaller** a partir da spec versionada
`media-para-texto.spec`. O script `scripts/build_linux.sh` limpa builds
anteriores, executa o PyInstaller, monta o `AppDir/` (com `.desktop`, ícone e
`AppRun`) e, quando o `appimagetool` está disponível, gera o `.AppImage`.

```bash
# 1. Dependências de build (uma vez)
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install pyinstaller

# 2. Build padrão (onedir — inicialização mais rápida e menor pico de RAM)
./scripts/build_linux.sh

# 3. Executável único (onefile), se preferir distribuir um só arquivo
./scripts/build_linux.sh --onefile

# 4. Apenas PyInstaller + AppDir (sem tentar gerar AppImage)
./scripts/build_linux.sh --no-appimage
```

Saídas em `dist/`:

| Artefato | Caminho |
|---|---|
| Binário standalone | `dist/media-para-texto/media-para-texto` (onedir) ou `dist/media-para-texto` (onefile) |
| Estrutura AppImage | `dist/AppDir/` (execute com `dist/AppDir/AppRun`) |
| AppImage | `dist/MediaParaTexto-1.0.0-<arch>.AppImage` (se `appimagetool` existir) |
| Pacote portátil | `dist/MediaParaTexto-1.0.0-linux-<arch>.tar.gz` (somente onedir) |

Verificação rápida do binário e do AppDir:

```bash
dist/media-para-texto/media-para-texto --versao   # 1.0.0
dist/media-para-texto/media-para-texto --help
dist/AppDir/AppRun --diagnostico
```

Observações de empacotamento:

- O **FFmpeg/ffprobe** não é embutido: precisa estar instalado no sistema de
  destino (`sudo apt install ffmpeg`).
- Os **modelos do Whisper** continuam no cache do usuário (Hugging Face); o
  binário não infla com pesos e pode rodar 100% offline depois do primeiro
  download autorizado.
- As bibliotecas CUDA instaladas via pip (`nvidia-*`) ficam **fora** do pacote
  (economia de mais de 2 GB). Em GPU, use o CUDA Toolkit do sistema; sem ele, o
  CTranslate2 executa em CPU.
- A GUI `--gui2` (Flet) usa o cliente desktop do Flet. O hook do PyInstaller
  embute automaticamente o cliente presente em `~/.flet/client`; use
  `FLET_VIEW_PATH` (diretório com o executável `flet`) para forçar um cliente
  específico. Sem cliente no build, o Flet usa o cache do usuário e pode baixar
  na primeira execução.
- Recursos de aplicação são localizados por `media_para_texto/core/recursos.py`,
  que respeita `sys._MEIPASS` no modo empacotado e a raiz do repositório em
  desenvolvimento.
- `tests/`, caches (`__pycache__`, `.pytest_cache`) e artefatos de build ficam
  de fora do Analysis/spec e são ignorados pelo `.gitignore`.

### appimagetool

O script usa `appimagetool` do `PATH` (ou a variável `APPIMAGETOOL`). Se ele
não estiver instalado, o `AppDir/` é deixado pronto para empacotamento manual:

```bash
ARCH=x86_64 appimagetool dist/AppDir dist/MediaParaTexto-1.0.0-x86_64.AppImage
```

## Uso

### Interface gráfica (GUI)

```bash
python -m media_para_texto       # sem argumentos: abre a janela gráfica atual (Recomendado)
python -m media_para_texto --gui     # flag explícita para a mesma janela
python -m media_para_texto.gui2    # abre a nova interface em Flet (independente)
```

> **Nova interface em Flet (migração):** o pacote `media_para_texto.gui2`
> reimplementa a mesma janela com Flet 1.x, preservando o pipeline e os
> comandos de terminal existentes. As duas interfaces podem ser usadas em
> paralelo durante a comparação de estabilidade:
>
> ```bash
> python main.py --gui2
> python -m media_para_texto.gui2
> ```
>
> Também é possível abrir a `gui2` programaticamente:
>
> ```python
> from media_para_texto.cli import iniciar_interface_grafica_2
>
> iniciar_interface_grafica_2()  # bloqueante, como a janela antiga
> ```
>
> A `gui2` reutiliza o mesmo contrato de callbacks do trabalhador: download,
> transcrição original, tradução direta opcional, modo GIF e painel avançado
> com as abas Ambiente/Motor/Pastas. As preferências continuam sendo as mesmas
> (`--preferencias` na CLI). A interface customtkinter permanece como
> referência até a migração ser concluída.

- **Barra superior**: menu sanduíche (☰) com o ambiente detectado (motor,
  GPU/CPU, modelo, versões), atalhos de acesso rápido às pastas de saída
  (**Transcrições** e **Mídias**), indicador da configuração de hardware em
  uso e seletor do tipo de mídia — **Vídeo Completo** (MP4/MKV/WEBM/MOV),
  **GIF Animado (WhatsApp)** ou **Apenas Áudio** (MP3/WAV/M4A/OPUS/FLAC). Os
  seletores usam uma lista suspensa moderna e rolável (`gui/dropdown.py`), sem
  os menus nativos do Tk que invertiam o cursor no Linux.
- **Barra de entradas**: URL da mídia, seletor de **idioma de destino da
  tradução** (menu fechado contendo idiomas puros; o idioma original da mídia é
  detectado automaticamente pelo software) e o botão **Processar Mídia**.
- **Painel de configurações avançadas (☰ Menu)**: janela com abas —
  **Ambiente** (hardware detectado e botão "Atualizar detecção", com a varredura
  sempre em segundo plano), **Motor** (motor, dispositivo, precisão de
  cálculo, modelo, núcleos da CPU e a caixa **Permitir download de modelos
  ausentes do cache local**) e **Pastas** (atalhos de saída). As escolhas são
  aplicadas ao motor na próxima execução, salvas em disco e reaproveitadas pela
  CLI com `--preferencias`; o rodapé do painel mostra o comando de terminal
  equivalente.
- **Atalhos de pastas**: os botões da barra superior e do painel avançado
  compartilham o mesmo construtor e delegam a abertura ao utilitário
  multiplataforma `gui/pastas.py` (`os.startfile` / `open` / `xdg-open`), com
  criação automática da pasta e mensagem com o caminho absoluto quando o
  comando nativo falha.
- **Progresso**: durante a execução, o botão permanece visível (desabilitado) e
  uma **barra de progresso** dedicada aparece com percentual e a etapa corrente
  (baixando → carregando o motor → transcrevendo original → traduzindo →
  concluído); as entradas ficam bloqueadas até o término.
- **Corpo em duas colunas**: *Transcrição Original* (sempre no idioma
  detectado no áudio) e *Tradução Direta* (texto no idioma de destino
  escolhido).
- Downloads vão para `./temp_downloads`, transcrições para `./transcricoes`,
  traduções para `./traducoes` e GIFs para `./midias` (mesma convenção do
  `converter.sh`); um rodapé de status acompanha o andamento (baixando →
  transcrevendo → traduzindo → concluído).
- **GIF Animado (WhatsApp)**: baixa o vídeo em MP4 e converte cada mídia em
  `./midias/<titulo>.gif` com o FPS original, largura de 320 px (Lanczos) e
  paleta otimizada (`palettegen`/`paletteuse`). O modo GIF não transcreve nem
  traduz — o corpo exibe o relatório dos arquivos gerados.
- **Tradução local em duas passagens**: o Whisper transcreve o original com
  detecção automática e, em seguida, gera o texto no idioma de destino. Para
  **inglês** usa a tarefa nativa de tradução (`translate`); para os demais
  idiomas força a transcrição no destino. O custo é uma segunda passagem pelo
  áudio; a barra de progresso mostra as duas etapas.
- A GUI **sempre reprocessa** o que for enviado (sobrescreve `.md`/`.srt`
  existentes), para que a troca de idioma/formato tenha efeito imediato.
- O processamento pesado roda em um **fio separado**: a janela permanece
  responsiva durante download, transcrição e tradução (fechar a janela no meio
  pergunta antes de abortar).

### Linha de comando (CLI)

```bash
# Diagnóstico de hardware (detecta GPU/CUDA, mostra o motor e modelo escolhidos)
python main.py --diagnostico

# Baixar um vídeo do YouTube e transcrever (salva em ./temp_downloads)
python main.py --url 'https://youtu.be/xxxx' --pasta-saida ./transcricoes

# Baixar, transcrever E queimar a legenda no vídeo (gera xxxx_legendado.mp4)
python main.py --url 'https://youtu.be/xxxx' --legendar

# Converter um vídeo local em GIF animado (gera ./midias/aula.gif)
python main.py --arquivo aula.mp4 --gif

# Baixar um vídeo e convertê-lo em GIF com largura personalizada
python main.py --url 'https://youtu.be/xxxx' --gif --gif-largura 480

# Transcrever um arquivo local (gera aula.md e aula.srt ao lado do vídeo)
python main.py --arquivo aula.mp4

# Transcrever uma pasta inteira, gravando os resultados em outra pasta
python main.py --arquivo ./gravacoes --pasta-saida ./transcricoes

# Varrer subpastas também
python main.py --arquivo ./gravacoes --pasta-saida ./transcricoes --recursivo

# Legendar um vídeo local com idioma e modelo específicos
python main.py --arquivo reuniao.mkv --legendar --idioma pt --modelo medium

# Detecção automática de idioma (em vez do padrão 'pt')
python main.py --arquivo entrevista.mp3 --idioma auto

# Executar em CPU (mesmo havendo GPU), com modelo leve
python main.py --arquivo entrevista.mp3 --dispositivo cpu --modelo tiny

# Autorizar o download do modelo ausente do cache local (opt-in explícito)
python main.py --arquivo entrevista.mp3 --modelo medium --baixar-modelo

# Usar o motor whisper.cpp com um modelo GGML
python main.py --arquivo aula.wav --motor whisper.cpp --modelo ~/modelos/ggml-base.bin

# Traduzir a fala para inglês em vez de transcrever no idioma original
python main.py --arquivo reuniao.mp4 --tarefa traduzir

# Extrair o texto de um PDF para Markdown estruturado (Fluxo Paralelo)
python main.py --pdf documento.pdf --format md --output-dir ./notas

# Reaproveitar as escolhas de hardware salvas pela interface gráfica
# (as flags explícitas acima têm prioridade sobre as preferências)
python main.py --arquivo reuniao.mp4 --preferencias

# Ver todas as opções
python main.py --help
```

> Os comandos também aceitam a origem como argumento posicional (ex.:
> `python main.py aula.mp4`) — equivalente a `--arquivo aula.mp4`. Informe
> apenas **uma** entrada: `--url`, `--arquivo` ou o caminho posicional.

### Downloader (`--url`)

- Usa o **yt-dlp**: suporta YouTube, Instagram, TikTok, Twitter/X e centenas
  de outros sites.
- O vídeo é baixado em `./temp_downloads` (melhor vídeo+áudio, mesclado no
  formato escolhido: MP4, MKV, WEBM ou MOV) e processado em seguida; o arquivo
  baixado **permanece** na pasta.
- No modo **Apenas Áudio** (GUI), só a melhor faixa de áudio é baixada e
  convertida para MP3, WAV, M4A, OPUS ou FLAC — download muito mais leve,
  suficiente para transcrever (`baixar_midia_apenas_audio` na fachada do
  pacote).
- Playlists retornam vários arquivos, todos transcritos no mesmo lote.
- Somente os WAVs intermediários são apagados após o processamento.
- Se o site exigir login (ex.: vídeos privados/age-restricted), passe cookies
  do navegador exportando para um arquivo e definindo a variável de ambiente:
  `YTDLP_COOKIES=/caminho/cookies.txt python main.py --url ...` — ou copie os
  cookies com `yt-dlp --cookies-from-browser firefox --skip-download URL` uma
  vez para validar o acesso.

### Legendagem (`--legendar`)

- Gera o `.srt` (sempre) e renderiza a legenda **sobre a imagem** com o filtro
  `subtitles` do FFmpeg (libass), re-codificando em MP4 (H.264/AAC) compatível
  com qualquer tocador: `nome-do-video_legendado.mp4`.
- Mídias somente-áudio (mp3, wav...) não podem ser legendadas — nesse caso o
  programa emite um aviso e mantém apenas o `.srt`.
- A queima re-codifica o vídeo e pode demorar em arquivos longos.

### GIF animado (`--gif`)

- Converte o vídeo em `.gif` **sem transcrever**: mantém o **FPS original**,
  reduz a largura para **320 px** (ajustável com `--gif-largura`) com
  reamostragem Lanczos e aplica paleta otimizada em duas passagens
  (`palettegen`/`paletteuse`).
- Saída em `./midias` (ou na pasta indicada por `--pasta-saida`), com sufixos
  determinísticos em caso de nomes repetidos (`aula.gif`, `aula_2.gif`).
- `--sobrescrever` reconverte GIFs existentes; `--recursivo` vale para pastas.
- Flags de transcrição (`--idioma`, `--motor`, `--legendar`, etc.) não são
  usadas nesse modo; `--legendar` é rejeitado para evitar ambiguidade.
- Aceita `--url`: o vídeo é baixado em `./temp_downloads` (MP4) e convertido
  em seguida.

### Comportamento em lotes

- A transcrição de pastas é feita em ordem alfabética determinística.
- Mídias cujo `.md` de saída já existe são **puladas** (permite retomar lotes
  longos sem retrabalho). Use `--sobrescrever` para reprocessar tudo.
- Arquivos com o mesmo nome base (ex.: `aula.mp4` e `aula.mkv`) recebem sufixos
  automáticos (`aula.md`, `aula_2.md`).

### PDFs (`--pdf`)

Extrai o **texto** de documentos PDF — 100% local, sem nuvem e sem APIs.

```bash
# Markdown estruturado (front matter + uma seção por página) ao lado do PDF
python main.py --pdf documento.pdf --format md

# Texto puro em uma pasta de destino
python main.py --pdf documento.pdf --format txt --output-dir ./notas

# Lote: todos os PDFs de uma pasta (use --recursivo para as subpastas)
python main.py --pdf ./documentos --format md --output-dir ./notas
```

- **Leitor**: PyMuPDF (`pymupdf`) quando instalado, senão `pdfplumber` — o
  programa usa o que estiver disponível (`pip install pymupdf` ou
  `pip install pdfplumber`).
- **Formatos**: `--format md` (padrão) gera Markdown com front matter
  (`origem`, `paginas`, `motor`) e uma seção `## Página N` por página —
  pronto para ingestão em bases de conhecimento (ex.: Obsidian); `--format txt`
  gera texto puro com o marcador `[Página N]`.
- **Destino**: por padrão, a saída fica ao lado do PDF (`documento.pdf` →
  `documento.md`); `--output-dir` (alias de `--pasta-saida`) define a pasta.
- **Lotes**: PDFs já processados são **pulados** (use `--sobrescrever` para
  regravá-los); `--recursivo` varre as subpastas.
- **Erros tratados**: PDF **corrompido** ou com formato inválido, PDF
  **protegido por senha** (desproteja o arquivo antes) e PDF **escaneado** (sem
  camada de texto — o programa avisa que seria necessário OCR, mas ainda gera
  o arquivo de saída).
- **Códigos de saída**: `0` sucesso, `1` erro no processamento, `2` uso
  inválido (`--pdf` com `--gif` ou `--legendar` é rejeitado).
- Flags de transcrição (`--idioma`, `--motor`, ...) não são usadas nesse modo:
  o PDF não passa pelo Whisper e nenhum motor é criado.

## Estratégia de adaptação de hardware

A escolha é automática (visível no início de cada execução e em `--diagnostico`):

| Hardware detectado | Dispositivo | Modelo padrão | Precisão |
|---|---|---|---|
| GPU NVIDIA com CUDA utilizável e ≥ 8 GB de VRAM (ex.: RTX 3060) | cuda | `medium` | float16 |
| GPU NVIDIA com CUDA utilizável e < 8 GB de VRAM | cuda | `small` | float16 |
| Sem GPU (CPU com ≥ 4 núcleos) | cpu | `base` | int8 (quantizado) |
| Sem GPU (CPU modesta, < 4 núcleos) | cpu | `tiny` | int8 (quantizado) |

O motor padrão é o **faster-whisper** (CUDA ou CPU). Se ele não estiver instalado
e o binário do **whisper.cpp** estiver disponível no PATH, o whisper.cpp é usado
automaticamente — motor C/C++ leve, otimizado para instruções de CPU como AVX2.

A tabela acima é o padrão, mas cada decisão pode ser **ajustada**:
- na interface gráfica, na aba **Motor** do painel de configurações avançadas
  (☰ Menu) — motor, dispositivo, precisão de cálculo, modelo, núcleos da CPU e
  autorização de download de modelos;
- no terminal, com `--motor`, `--dispositivo`, `--tipo-computacao`, `--modelo`,
  `--threads` e `--baixar-modelo` (as mesmas opções do painel);
- com `--preferencias`, que reaproveita na linha de comando as escolhas salvas
  pela interface (as flags explícitas têm prioridade).

## Formato dos arquivos gerados

**Markdown** (`nome-da-midia.md`) — blocos de ~30 s / 500 caracteres (ajustáveis
com `--segundos-bloco` e `--caracteres-bloco`), sempre fechados em fronteiras de
frase para preservar coerência semântica na recuperação por RAG:

```markdown
# Transcrição — aula.mp4

- **Arquivo original:** `aula.mp4`
- **Idioma detectado:** Português (pt) — confiança 98%
- **Duração da mídia:** 12:34
- **Motor de transcrição:** faster-whisper (dispositivo: cuda) — modelo `medium`

## Transcrição

[00:00] Bom dia a todos, hoje vamos falar sobre arquitetura de software...
[00:32] O primeiro tópico é a separação de responsabilidades entre módulos...
[01:03] ...
```

> O formato `[MM:SS]` segue a especificação do projeto: em mídias com mais de
> 1 hora os minutos continuam crescendo (ex.: `[75:30]`), mantendo o padrão fixo
> e pesquisável.

**Legendas** (`nome-da-midia.srt`) — uma entrada por segmento detectado:

```srt
1
00:00:00,000 --> 00:00:12,400
Bom dia a todos, hoje vamos falar sobre arquitetura de software...
```

**Tradução** (`traducoes/nome-da-midia.md` e `.srt`) — gerada pela GUI quando
há um idioma de destino no seletor; mesmo formato do Markdown acima, com o
título `# Tradução — ...`. A transcrição original permanece intacta em
`transcricoes/`.

## Arquitetura

Módulos independentes (acoplamento fraco, coesão alta), reutilizáveis por CLI,
GUI ou automações. Cada domínio é um pacote; cada responsabilidade, um arquivo.
Os `__init__.py` são fachadas: importe sempre do domínio
(ex.: `from media_para_texto.saida import gerar_srt`).

```
media_para_texto/
├── __init__.py      # Fachada pública: API estável do pacote inteiro
├── __main__.py      # Ponto de entrada 'python -m media_para_texto'
├── versao.py        # Versão do software (fonte única da verdade)
├── core/            # Chamadas de sistema seguras (subprocess) + PDFs + memória
│   ├── processos.py     # executar_comando: UTF-8, streaming, timeout, returncode
│   ├── executaveis.py   # Atalhos para FFmpeg, ffprobe e yt-dlp
│   ├── caminhos.py      # Normalização multiplataforma com pathlib
│   ├── pdf_processor.py # Leitura de PDFs e exportação .txt/.md (--pdf)
│   ├── memoria.py       # Auditoria de RAM por função/módulo (tracemalloc)
│   ├── recursos.py      # Recursos/assets em dev e no PyInstaller (_MEIPASS)
│   └── excecoes.py      # Erros personalizados de execução
├── cli/             # Interface de linha de comando (apresentação)
│   ├── argumentos.py    # Definição das flags (argparse) — onde novas opções nascem
│   ├── coleta.py        # Resolução das origens: --url / --arquivo / posicional
│   ├── diagnostico.py   # Relatório de hardware e ferramentas (--diagnostico)
│   ├── gif.py           # Conversão em lote para GIF animado (--gif)
│   ├── pdf.py           # Extração de texto de PDFs em lote (--pdf)
│   ├── interface.py     # Chamada explícita da GUI em Flet (--gui2)
│   ├── relatorios.py    # Mensagens do terminal (status por arquivo, resumo do lote)
│   ├── codigos_saida.py # Códigos de saída (0/1/2/130 — contrato p/ scripts)
│   └── principal.py     # Orquestração da CLI e ponto de entrada main()
├── gui/             # Interface gráfica (customtkinter) — camada de visualização
│   ├── despacho.py      # Regra de entrada: --gui/sem argumentos abre a GUI
│   ├── botoes.py        # Botões reutilizáveis (atalhos de pasta)
│   ├── dropdown.py      # Seletor suspenso moderno (sem menus nativos do Tk)
│   ├── painel.py        # Painel de configurações avançadas (abas)
│   ├── trabalhador.py   # Ponte com o backend: pipeline em fio separado (callbacks)
│   ├── formatos.py      # Catálogo do seletor de tipo de mídia
│   ├── idiomas.py       # Catálogo do seletor de idioma/destino
│   ├── pastas.py        # Abertura segura das pastas de saída no sistema
│   └── janela.py        # Widgets e layout (rascunho do projeto)
├── gui2/            # Nova interface gráfica em Flet (migração)
│   ├── despacho.py      # Mesma regra de entrada, sem alterar a CLI
│   ├── botoes.py        # Atalhos de pasta no estilo Flet
│   ├── dropdown.py      # Fábrica dos seletores (Dropdown Material)
│   ├── painel.py        # Painel avançado em diálogo (abas Ambiente/Motor/Pastas)
│   ├── trabalhador.py   # Mesma ponte de pipeline em fio separado
│   ├── formatos.py      # Catálogo do seletor de tipo de mídia
│   ├── idiomas.py       # Catálogo do seletor de idioma/destino
│   ├── pastas.py        # Abertura segura das pastas de saída no sistema
│   ├── janela.py        # Layout Flet e fila thread-safe de atualizações
│   └── __main__.py      # 'python -m media_para_texto.gui2'
├── configuracao.py  # Parâmetros finos de motor/dispositivo/precisão (GUI + CLI)
├── preferencias.py  # Persistência das escolhas do painel (JSON do usuário)
├── download.py      # yt-dlp: único ponto de integração (URL + destino → caminhos)
├── extracao/        # Mídias no disco + FFmpeg/ffprobe
│   ├── descoberta.py    # Varredura de pastas e validação de extensões
│   ├── audio.py         # FFmpeg: WAV mono 16 kHz pcm_s16le
│   ├── gif.py           # FFmpeg: vídeo -> GIF 320 px com palettegen/paletteuse
│   └── inspecao.py      # ffprobe: duração e detecção de fluxo de vídeo
├── transcricao/     # Motores STT plugáveis
│   ├── base.py          # Contratos: Segmento, ResultadoTranscricao, MotorTranscricao
│   ├── fabrica.py       # criar_motor(): motor/dispositivo/modelo/precisão
│   ├── motor_faster_whisper.py  # Motor primário (CUDA float16 / CPU int8)
│   └── motor_whisper_cpp.py     # Motor alternativo via subprocess (SRT)
├── saida/           # Arquivos gerados a partir da transcrição
│   ├── timestamps.py    # [MM:SS], durações legíveis e timestamps SRT
│   ├── blocos.py        # Agrupamento de segmentos em blocos (RAG)
│   ├── markdown.py      # Documento .md: cabeçalho + blocos [MM:SS]
│   ├── srt.py           # Legendas .srt
│   └── arquivos.py      # Gravação em disco (UTF-8, LF — determinística)
├── legenda.py       # Queima de legendas no vídeo (filtro subtitles/libass)
├── hardware.py      # Detecção de GPU/CUDA (CTranslate2 + nvidia-smi) e CPU
└── utils/           # Apoio genérico puro
    ├── idiomas.py       # Códigos ISO -> nomes em português
    └── texto.py         # Truncamento de mensagens de erro
```

Onde estender (receita para futuras adições):

- **Nova flag da CLI**: adicione em `cli/argumentos.py` (grupo temático) e
  consuma em `cli/principal.py`;
- **Novo controle na GUI atual**: crie o widget em `gui/janela.py` e repasse-o
  por parâmetro ao `gui/trabalhador.py` (que consome o backend — a GUI nunca
  reimplementa pipeline);
- **Novo controle na GUI em Flet**: replique a mudança em `gui2/janela.py` e
  mantenha o mesmo contrato de `gui2/trabalhador.py`; os catálogos puros
  (`formatos.py`/`idiomas.py`) devem continuar idênticos aos da `gui/`;
- **Novo formato de download** (formato/cookies/auth): `download.py`;
- **Nova conversão de mídia** (GIF, recorte, compressão): `extracao/gif.py`
  (mesmo padrão de subprocess do FFmpeg) e um novo tipo em `gui/formatos.py`;
- **Nova sonda de mídia** (resolução, codecs): `extracao/inspecao.py`;
- **Novo motor STT**: implemente os contratos de `transcricao/base.py` e
  registre em `transcricao/fabrica.py`;
- **Novo formato de saída** (json/txt/...): novo módulo em `saida/` +
  reexportação na fachada do domínio;
- **Nova etapa do pipeline** (diarização, resumo...): `pipeline.py`.


Decisões técnicas relevantes:

- **Subprocess centralizado em `core/`**: toda chamada a FFmpeg, ffprobe,
  yt-dlp e whisper.cpp passa por `executar_comando` (ou pelos atalhos de
  `core/executaveis.py`). A função nunca usa shell, fecha o stdin, lê
  stdout/stderr linha a linha em fios separados (sem travar por buffer cheio),
  decodifica em UTF-8 tolerante a bytes inválidos e converte código de saída
  diferente de zero em `ErroComandoFalhou`. Há versão síncrona e assíncrona
  (`executar_comando_async`) para integração com asyncio/GUI.
- **Caminhos multiplataforma**: argumentos aceitam `str` ou `Path`/`PathLike`
  e são convertidos com `os.fspath`; `core/caminhos.py` resolve caminhos
  relativos com `pathlib` e cria diretórios sem concatenar separadores à mão
  (Linux e Windows).
- **FFmpeg via subprocess com argumentos fixos** (`-map 0:a:0 -ar 16000 -ac 1 -c:a pcm_s16le`):
  abordagem universal de demuxing, sem leitores por extensão, determinística em
  arquivos com múltiplas trilhas de áudio.
- **Áudio temporário**: o WAV intermediário vive em diretório temporário e é
  removido ao final; nada de resíduos ao lado dos arquivos do usuário.
- **Decodificação WAV com a biblioteca padrão** (`wave` + numpy): evita a
  dependência do PyAV no caminho crítico (quebras de compatibilidade entre
  versões já quebraram o faster-whisper) e mantém o fluxo 100% determinístico.
- **Motor carregado uma vez por lote**: o modelo permanece em memória entre
  arquivos (evita recarregar pesos a cada transcrição).
- **Download via Python API do yt-dlp** (sem shell): caminhos finais extraídos
  de `requested_downloads`, com resolução de playlists e múltiplos arquivos.
  Toda a integração com o yt-dlp vive isolada em `download.py` (inclusive a
  versão reportada pelo `--diagnostico`): `baixar_midia()` recebe apenas a URL
  e a pasta de destino, e devolve os caminhos ao orquestrador. O modo apenas
  áudio (`baixar_midia_apenas_audio`) segue o mesmo contrato.
- **GUI estritamente camada de visualização**: `gui/trabalhador.py` apenas
  importa e consome as funções públicas do backend (nenhuma lógica duplicada,
  nenhum módulo alterado); o pipeline roda em um **fio separado** e as
  atualizações de tela voltam ao fio da interface via `after()` — o tkinter
  não admite acesso concorrente aos widgets.
- **Escapamento seguro no filtro `subtitles`**: o SRT é copiado para diretório
  temporário com nome fixo e o FFmpeg roda com esse diretório como cwd —
  caminhos com acentos, espaços ou `:` nunca quebram o comando.
- **Determinismo da saída**: UTF-8, quebras LF, sem data de geração por padrão
  (`--incluir-data` adiciona, se desejado).

## GPU NVIDIA (CUDA)

O suporte a GPU é verificado em duas etapas: o **driver** (via `nvidia-smi`) e a
**disponibilidade real** pelo CTranslate2 — que pode não ter suporte compilado
ou não encontrar `libcublas.so.12`. Nesse último caso:

```bash
# Solução portátil (não toca no sistema): instala as libs CUDA dentro do venv
pip install -r requirements-gpu.txt
```

O software localiza essas bibliotecas automaticamente (pacotes pip `nvidia-*`,
`LD_LIBRARY_PATH` ou diretórios padrão do CUDA) e as pré-carrega no processo.
Máquinas com CUDA Toolkit instalado no sistema não precisam de nada disto.

Para fixar qual GPU usar em máquinas com mais de uma: `CUDA_VISIBLE_DEVICES=0 python main.py ...`.

## whisper.cpp (motor alternativo)

Para máquinas sem Python com CTranslate2 utilizável, ou por preferência:

```bash
# 1. Compile o whisper.cpp (github.com/ggerganov/whisper.cpp) e deixe o binário
#    'whisper-cli' no PATH (ou informe com --caminho-whispercpp)
# 2. Baixe um modelo GGML:
wget https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin -P ~/modelos
# 3. Execute:
python main.py aula.mp4 --motor whisper.cpp --modelo ~/modelos/ggml-base.bin
```

## Auditoria de memória (RAM)

Ferramenta de diagnóstico para o empacotamento com PyInstaller: mede o consumo
de memória por função/módulo, aponta picos e retenção. Usa apenas a biblioteca
padrão (`tracemalloc` + RSS do processo) — sem frameworks de APM e sem rede.

```bash
# 1. Auditoria sob demanda, direto pela CLI
python main.py --auditar-memoria --arquivo aula.mp4

# 2. Auditoria de qualquer comando (o script roda no próprio processo)
python -m media_para_texto.core.auditoria -- python main.py --arquivo aula.mp4
```

O relatório sai no terminal (delta, pico, duração e as maiores alocações de
cada etapa) e é gravado em `memoria-relatorio.json`, na pasta de execução:

```
=== AUDITORIA DE MEMÓRIA (tracemalloc) ===
execução: cli | início: 2026-11-16T18:53:21 | duração: 22.31 s
python: 3.14.7 | pid: 80018 | RSS: 25.4 MB -> 263.6 MB (pico do processo: 398.3 MB)
memória rastreada: 340 B -> 23.5 MB (retenção: 23.5 MB)

[1] processar_arquivo  delta: +911834 B (890.5 kB)  pico: 3.6 MB  duração: 0.73 s
      <frozen importlib._bootstrap>:491  +659115 B (643.7 kB, +7628 objetos)
      ...
```

### Como aplicar em qualquer função

```python
from media_para_texto.core.memoria import medidor_memoria, medir_memoria

# 1. Decorador (instrumenta a função) — fora da auditoria o custo é nulo
@medir_memoria
def processar_arquivo(origem, motor, opcoes):
    ...

@medir_memoria(rotulo="etapa de download")   # rótulo próprio
def baixar_midia(url, destino):
    ...

# 2. Bloco de contexto (mede um trecho) — pode ser usado isolado
with medidor_memoria("extração de áudio") as medicao:
    extrair_audio(origem, destino)
print(medicao.delta, medicao.pico, medicao.alocacoes)
```

O decorador só mede quando existe uma auditoria em andamento (`--auditar-memoria`
ou `auditoria_memoria(...)`); fora dela, a chamada passa direto, sem custo.

## Testes

```bash
python -m unittest discover -s tests -v
```

436 testes organizados espelhando os módulos (um arquivo
`test_<dominio>_<responsabilidade>.py` por módulo, com fixtures compartilhadas
em `tests/suporte.py`) cobrem formatação de timestamps, agrupamento em blocos,
geração de Markdown/SRT, gravação determinística, extração FFmpeg (com áudio
real gerado nos próprios testes), conversão real de vídeo em GIF (320 px,
paleta e FPS preservado), abertura de pastas por plataforma, sonda de fluxo de
vídeo, queima real de legendas (vídeo de teste gerado nos testes), opções e
erros do downloader yt-dlp (inclusive o modo apenas áudio), parser SRT do
whisper.cpp, regras da fábrica de motores, validações da CLI (flags, origens e
mensagens de terminal) e o pipeline completo com motor simulado — que também
valida o contrato de plugabilidade de novos motores. A camada `core/` tem
testes próprios de UTF-8, streaming de stdout/stderr, timeout, ambiente,
códigos de saída, execução assíncrona e normalização de caminhos com espaços
e acentos. O modo `--pdf` tem testes de renderização (`.txt`/`.md`), de
coleta/lote e de roteamento na CLI, além da leitura de PDFs reais (texto,
escaneado, protegido por senha e corrompido) — pulados quando nenhum leitor
está instalado. A auditoria de memória tem testes próprios (decorador, bloco
de contexto, relatório em terminal e JSON, flag da CLI).

A GUI tem suíte própria (`tests/test_gui_*.py`): o despacho GUI/CLI e a
orquestração do trabalhador rodam em qualquer ambiente (com o backend
dublado, sem janela e sem rede); os testes de janela e do seletor suspenso
moderno exigem Tk + display e são **pulados automaticamente** quando
indisponíveis (CI sem X11, Tk não instalado) — sem quebrar a suíte. A nova
interface em Flet tem testes específicos (`tests/test_gui2_*.py`) que também
rodam sem display: os controles são montados e a página é dublada.