# Registro de alterações (Changelog)

Formato inspirado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/);
versionamento [SemVer](https://semver.org/). A versão corrente vive em
`media_para_texto/versao.py` (fonte única, exibida por `--versao`).

## [1.0.0] - 2026-12-01

### Adicionado

- **Empacotamento Linux (Release 1.0.0)**: spec PyInstaller versionada
  (`media-para-texto.spec`) e script `scripts/build_linux.sh` para gerar
  binário standalone (onedir/onefile), `AppDir/` e `.AppImage` quando o
  `appimagetool` está disponível. O script limpa `build/`/`dist/`, monta o
  `.desktop`, o ícone e o `AppRun`, e opcionalmente embarca o cliente Flet.
- **Recursos portáveis** (`media_para_texto/core/recursos.py`): localização de
  assets via `pathlib` com suporte a `sys._MEIPASS` (PyInstaller) e à raiz do
  repositório em desenvolvimento. A GUI customtkinter usa o ícone empacotado.
- Ícone e arquivo `.desktop` em `assets/`, usados pela GUI e pelo AppImage.

### Alterado

- Versão do projeto atualizada para **1.0.0** (`--versao`, metadados e rodapé
  dos Markdowns).
- Empacotamento exclui `tests/`, caches, `nvidia-*` (GPU via toolkit do
  sistema), `flet_web` e recursos de layout do PyMuPDF para conter o tamanho.

## [Não lançado]

### Adicionado

- **Auditoria de memória RAM por função/módulo** (`core/memoria.py`): medição de
  consumo com `tracemalloc` (delta, pico, duração e maiores alocações por
  arquivo/linha) completada pela leitura do RSS do processo
  (`/proc/self/status` + `resource.getrusage`). Ferramenta de diagnóstico para o
  empacotamento com PyInstaller:
  - `@medir_memoria` (decorador) e `medidor_memoria(...)` (bloco de contexto) —
    fora de uma auditoria o custo é praticamente nulo;
  - `auditoria_memoria(...)` — auditoría completa: imprime o relatório
    estruturado no terminal e grava `memoria-relatorio.json` na pasta de
    execução;
  - flag `--auditar-memoria` na CLI e wrapper
    `python -m media_para_texto.core.auditoria -- <comando>` para auditar
    qualquer execução.
- **Processamento de PDFs (`--pdf`)**: novo modo da CLI que extrai o texto de
  documentos PDF — 100% local, sem nuvem e sem APIs. O backend puro vive em
  `core/pdf_processor.py` (extrai o texto, renderiza e grava) e a
  orquestração na CLI em `cli/pdf.py` (coleta, lote e relatórios):
  - `--pdf <caminho>`: arquivo ou pasta de PDFs (`--recursivo` varre as
    subpastas);
  - `--format txt|md`: texto puro (marcador `[Página N]`) ou Markdown
    estruturado (front matter `origem`/`paginas`/`motor` + uma seção
    `## Página N` por página), pronto para ingestão em bases de conhecimento
    (ex.: Obsidian);
  - `--output-dir <caminho>` (alias de `--pasta-saida`): pasta de destino
    (padrão: ao lado do próprio PDF).
  - Erros tratados com mensagem clara: PDF corrompido, PDF protegido por senha
    (informa que é preciso desprotegê-lo) e PDF escaneado (avisa que seria
    necessário OCR, mas ainda gera a saída). Códigos de saída: `0` sucesso,
    `1` erro no processamento, `2` uso inválido (`--pdf` com `--gif` ou
    `--legendar` é rejeitado).
  - Leitura com PyMuPDF (`pymupdf`) quando disponível, senão `pdfplumber` —
    dependência `pymupdf>=1.24` em `requirements.txt`/`pyproject.toml` e
    extra opcional `pdf` (pdfplumber).
- **Camada `core/` para chamadas de sistema**: `executar_comando` centraliza
  FFmpeg, ffprobe, yt-dlp e whisper.cpp com lista de argumentos (sem shell),
  stdin fechado, stdout/stderr em UTF-8 lidos em tempo real, timeout e
  exceções personalizadas (`ErroExecutavelNaoEncontrado`, `ErroComandoFalhou`,
  `ErroTempoEsgotado`). Inclui versão assíncrona (`executar_comando_async`),
  atalhos por ferramenta (`core/executaveis.py`) e normalização
  multiplataforma de caminhos com `pathlib` (`core/caminhos.py`).
- **Integração dos chamadores**: extração de áudio, GIF, queima de legendas,
  whisper.cpp, inspeção por ffprobe, diagnóstico e detecção de GPU passam pela
  camada `core/`, eliminando `subprocess` duplicado nos domínios.
- **Nova interface gráfica em Flet (`media_para_texto/gui2/`)**: migração da
  camada de visualização para Flet 1.x sem alterar o motor, o pipeline ou os
  comandos de terminal existentes. A nova árvore espelha a `gui/` (despacho,
  catálogos de formatos/idiomas, fábrica de botões e dropdowns, abertura de
  pastas, painel avançado e trabalhador) e pode ser aberta com
  `python -m media_para_texto.gui2`. O pipeline continua no mesmo fio de
  segundo plano; as atualizações de tela passam por uma fila thread-safe
  drenada pelo laço do Flet.
- **Atalho explícito para a GUI2 na CLI**: `python main.py --gui2`,
  `media-para-texto --gui2` (também listado nos exemplos de `--help`) e a
  função pública `media_para_texto.cli.iniciar_interface_grafica_2()` abrem a
  nova interface em Flet. Sem a flag, `python main.py` e `--gui` continuam
  abrindo a interface customtkinter, permitindo comparar as duas durante a
  migração.
- **Dependência `flet>=1.1.2`** em `requirements.txt` e `pyproject.toml` para a
  nova interface em migração.

### Segurança

- **Ingestão Zero Trust de mídias e PDFs** (`core/ingestao.py`): antes de
  qualquer FFmpeg ou leitor, o arquivo é resolvido com `Path.resolve()` e
  contido na raiz varrida (`is_relative_to`); symlinks que apontam para fora
  são bloqueados; nomes vindos de metadados são sanitizados
  (`core/caminhos.sanitizar_nome_arquivo`, sem caracteres de controle,
  separadores ou nomes reservados do Windows); a assinatura é conferida por
  magic bytes (`%PDF-`, `ftyp` em MP4/M4A, `ID3`/frame sync em MP3,
  `RIFF...WAVE`); arquivos vazios são rejeitados e há teto de tamanho (8 GiB
  para mídia e 512 MiB para PDF, ajustáveis por
  `MEDIA_PARA_TEXTO_LIMITE_MIDIA_MB`/`MEDIA_PARA_TEXTO_LIMITE_PDF_MB`;
  legendas até 64 MiB). URLs de download aceitam apenas `http`/`https`.
- **Timeouts rígidos em processos externos**: `executar_comando` passou a usar
  `TIMEOUT_PADRAO_SEGUNDOS = 300` por omissão; extração de áudio (2 h),
  conversão para GIF (1 h), queima de legendas e whisper.cpp (6 h) passam
  limites explícitos. Nenhuma ferramenta externa pode mais bloquear a CLI ou a
  GUI indefinidamente.
- **Download de modelos apenas com opt-in**: o faster-whisper consulta o cache
  local com `download_model(..., local_files_only=True)` e falha com instruções
  quando o modelo não está disponível. A flag `--baixar-modelo` (CLI) ou a
  caixa **Permitir download de modelos ausentes do cache local** no painel
  avançado (GUI) autoriza o download; a preferência é persistida junto com as
  demais escolhas.

### Alterado

- **Streaming e baixo consumo de memória**: PDFs são processados página a
  página e gravados incrementalmente em arquivo temporário; o WAV é convertido
  para `float32` em blocos pré-alocados (guarda de ~2 GiB / ~9,3 h a 16 kHz) e
  o SRT do whisper.cpp é lido linha a linha. As saídas de texto usam escrita
  atômica (`core/escrita.py`: temporário exclusivo + `fsync` + `os.replace`),
  preservando o arquivo anterior se a execução falhar no meio; `gc.collect()` é
  chamado entre PDFs no lote.

### Testes

- Novos testes da camada `core/` (UTF-8, streaming, timeout, ambiente, códigos
  de saída, execução assíncrona e caminhos com espaços/acentos).
- Novos testes da `gui2` (catálogos puros, despacho, contrato do trabalhador e
  montagem dos controles Flet com página dublada) e da fachada `--gui2` na CLI
  (flag, chamada programática e encaminhamento pelos dois pontos de entrada).
- Novos testes do modo `--pdf`: renderização em `.txt`/`.md`, coleta e lote na
  CLI, roteamento e códigos de saída, além da leitura de PDFs reais (com
  texto, escaneado, protegido por senha e corrompido) — pulados quando
  nenhum leitor de PDF está instalado.
- Novos testes da auditoria de memória (decorador, bloco de contexto, relatório
  no terminal e em JSON, integração da flag na CLI e reconhecimento do script
  Python no wrapper) e regressão do dropdown (um evento `<Configure>` da
  janela não fecha mais a lista — ela apenas se reposiciona).
- Novos testes de ingestão Zero Trust (assinaturas por magic bytes, tetos de
  tamanho, symlinks externos e sanitização de nomes), do streaming de PDF/WAV/
  SRT (com pico de memória medido por `tracemalloc`), da escrita atômica e do
  gate de download de modelos (cache local, opt-in, flag e caixa do painel).
  A suíte agora tem 496 testes.

## [2.6.0] — 2026-11-12

### Adicionado

- **Painel de configurações avançadas interativo (GUI)**: a janela "Configurações
  avançadas" (☰ Menu) virou um painel com abas (`CTkTabview`):
  - **Ambiente**: resumo do hardware detectado (GPU/CPU, VRAM, núcleos) e botão
    "Atualizar detecção" — a varredura continua rodando em um fio separado e a
    atualização volta ao fio da interface pelo `_agendar`;
  - **Motor**: seletores de motor (`auto`, `faster-whisper`, `whisper.cpp`),
    dispositivo (`auto`, `cuda`, `cpu`), precisão de cálculo (`default`,
    `float16`, `int8_float16`, `int8`, `float32`), modelo (`auto`, `tiny`,
    `base`, `small`, `medium`, `large-v3`) e núcleos da CPU;
  - **Pastas**: os atalhos de saída (Transcrições, Vídeos/Temporários e
    Traduções), agora criados pela mesma fábrica (`gui/botoes.py`) usada pela
    barra superior.
- **Parâmetros finos de hardware no pipeline**: as escolhas do painel viram
  `OpcoesMotor` (`media_para_texto/configuracao.py`) e chegam ao
  `criar_motor` nas duas passagens (original e tradução) — sem alterar a
  lógica do backend.
- **Persistência das escolhas**: as preferências são gravadas em JSON no
  diretório de configuração do usuário (XDG, `%APPDATA%` ou "Application
  Support") e recarregadas ao abrir a interface.
- **Integração com a CLI**: a nova flag `--preferencias` reaproveita as
  escolhas salvas pela interface (flags explícitas têm prioridade) e o rodapé
  do painel mostra o comando de terminal equivalente à configuração atual.
- **Indicador de configuração** na barra superior da interface: mostra, em
  resumo, o motor/dispositivo/precisão em uso.

### Corrigido

- **Cursor e menus suspensos na GUI**: os seletores de tipo de mídia, idioma e
  do painel avançado deixaram de usar `CTkComboBox`/`CTkOptionMenu`, cujo popup
  recorre ao `tkinter.Menu` nativo (`tk_popup`) e podia inverter ou prender o
  cursor no Linux. O novo `gui/dropdown.py` (`SeletorOpcoes`) usa apenas
  `CTkToplevel` + `CTkScrollableFrame` + `CTkButton`, com lista rolável,
  seleção atual destacada, fechamento por seleção, Escape ou clique fora e
  posicionamento dentro da área virtual da tela. A API pública (`get`, `set`,
  `configure`, `cget`) foi mantida, então o restante da janela não mudou.
- **Atalhos de pasta consolidados**: os botões da barra superior e do painel
  passam pelo mesmo construtor, que delega a abertura ao utilitário
  multiplataforma `gui/pastas.abrir_pasta` (`os.startfile` / `open` /
  `xdg-open`) e exibe o caminho absoluto quando o comando nativo falha.

### Testes

- Novos casos para o painel avançado, os catálogos de opções, a persistência
  das preferências, a integração com a CLI e o seletor suspenso moderno. A
  suíte agora tem 302 testes.

## [2.5.0] — 2026-11-12

### Adicionado

- **Conversão para GIF na CLI (`--gif`)**: expõe `converter_para_gif` no
  terminal. O modo usa o vídeo local ou baixa a URL em MP4 e gera `.gif` em
  `./midias` (ou `--pasta-saida`), com FPS original, largura de 320 px
  (ajustável com `--gif-largura`) e paleta otimizada. Aceita `--recursivo` e
  `--sobrescrever`, resolve colisões de nome com sufixos determinísticos e
  retorna código de falha quando alguma conversão não é concluída. Não cria
  motor de transcrição; `--legendar` é rejeitado para evitar ambiguidade.
- **Módulo `cli/gif.py`**: orquestra a conversão em lote (`RelatorioGif`,
  `caminho_gif_livre`, `converter_midia_em_gif`) e mantém `cli/principal.py`
  como único ponto de estado da CLI.

## [2.4.0] — 2026-11-12

### Adicionado

- **Conversão de vídeo em GIF animado (GUI)**: nova opção **GIF Animado
  (WhatsApp)** no seletor de tipo de mídia. O vídeo é baixado em MP4 e
  convertido via FFmpeg em duas passagens (`palettegen`/`paletteuse`),
  mantendo o **FPS original** e reduzindo a largura para **320 px** com
  Lanczos; os `.gif` são gravados em `./midias`. O modo GIF não transcreve nem
  traduz (um GIF não tem áudio) — o corpo exibe o relatório dos arquivos
  gerados.
- **Atalhos de pasta na GUI**: botões **📁 Transcrições** e **📁 Mídias** na
  barra superior abrem as pastas de saída no gerenciador de arquivos nativo.
  A abertura multiplataforma (`os.startfile` / `open` / `xdg-open`) vive em
  `gui/pastas.py`, com criação da pasta e erro amigável quando o comando
  nativo não está disponível.
- **Backend isolado**: `extracao/gif.py` expõe `converter_para_gif()` pela
  fachada do domínio, com validação de largura e mensagens claras para FFmpeg
  ausente ou falha de conversão.

### Alterado

- **Seletor de idioma puro na GUI**: a opção "Automático" e os pares foram
  removidos do menu de tradução — o seletor exibe apenas os idiomas puros
  disponíveis para destino, enquanto o idioma do áudio é detectado
  intrinsecamente no processamento inicial.
- **Separação do botão de processar e da barra de progresso**: o botão
  "Processar Mídia" agora é estritamente um botão (permanece visível no lugar,
  apenas desabilitado durante o processamento) e a barra de progresso aparece
  em uma linha dedicada apenas durante a execução.
- O seletor de mídia da GUI agora distingue `video`, `audio` e `gif`; o
  trabalhador roteia o modo GIF sem tocar no pipeline de transcrição,
  download existente ou na CLI.

## [2.3.0] — 2026-11-11

### Adicionado

- **Tradução local na GUI (duas passagens)**: a caixa *Transcrição Original*
  passa a receber sempre o texto no **idioma detectado no áudio**, e a caixa
  *Tradução Direta* recebe o texto no **idioma de destino** escolhido no
  seletor. Para inglês, a segunda passagem usa a tarefa nativa de tradução do
  Whisper (`translate`); para os demais idiomas, a transcrição forçada no
  destino. Nenhuma dependência nova: o mesmo motor local faz as duas
  passagens, e a barra de progresso mostra as etapas (original → tradução).
- **Pasta `traducoes/`**: os `.md`/`.srt` da segunda passagem são gravados
  ali (título `# Tradução — ...`), sem tocar em `transcricoes/`.
- **Aviso no painel direito** quando não há tradução: idioma detectado
  igual ao destino ou falha ao carregar o motor de tradução.

### Corrigido

- **Texto no painel errado (GUI)**: o seletor de idioma forçava o idioma da
  transcrição (ex.: áudio alemão + "Português → Inglês" gerava português na
  caixa *Transcrição Original*). Agora a transcrição original é sempre
  detectada automaticamente e a tradução é gerada em separado, cada uma na
  sua caixa.
- **Resultado antigo mascarando a nova seleção (GUI)**: a GUI reutilizava
  `.md` existentes (`status="pulado"`), então trocar o idioma/formato e
  processar de novo mostrava o texto antigo. A GUI agora sobrescreve as
  saídas (`sobrescrever=True`).

## [2.2.0] — 2026-11-11

### Adicionado

- **Barra de progresso no lugar do botão (GUI)**: durante o processamento, o
  botão **Processar Mídia** dá lugar a uma barra de progresso no mesmo espaço,
  com percentual e etapa corrente (baixando → carregando o motor →
  transcrevendo → concluído). O avanço é real, não decorativo: o yt-dlp
  reporta a fração baixada e o faster-whisper reporta a fração do áudio
  consumida a cada segmento; as etapas são mapeadas para faixas da barra
  (download até 35%, motor até 40%, transcrição até 95%). As entradas e os
  seletores ficam bloqueados durante a execução.
- **Seletor de tipo de mídia ampliado (GUI)**: além de **Vídeo Completo
  (MP4)** e **Apenas Áudio (MP3)**, agora há MKV/WEBM/MOV e **WAV**, M4A,
  OPUS e FLAC (conversão via FFmpeg; formatos com perda usam 192 kbps e os
  sem perda preservam a qualidade).
- **Seletor de idioma/direção (GUI)**: o campo de idioma virou um menu
  fechado cujas **duas primeiras opções** são **Português → Inglês** e
  **Inglês → Português**; abaixo vêm a detecção automática e as demais
  línguas suportadas pelo Whisper. O par selecionado define o idioma de
  origem da transcrição e a direção exibida no painel *Tradução Direta*.
- **Parâmetros opcionais de progresso no backend** (retrocompatíveis, sem
  mudança de comportamento quando omitidos): `ao_progresso` em
  `baixar_midia`, `baixar_midia_apenas_audio`, `processar_arquivo` e
  `MotorTranscricao.transcrever`; `formato_video` em `baixar_midia` e
  `formato_audio` em `baixar_midia_apenas_audio`.

### Observação

- A tradução automática ainda não integra o pipeline local: o painel
  *Tradução Direta* mostra a direção escolhida e permanece reservado para a
  futura integração.

## [2.1.1] — 2026-11-11

### Corrigido

- **Interface gráfica — atualizações de tela silenciosamente descartadas
  (`gui/janela.py`)**: o processamento concluído, os arquivos `.md` eram
  gravados, mas a transcrição não chegava às caixas e o botão "Processar
  Mídia" ficava travado em "Processando...". Três defeitos encadeados:
  - `callable(funcao)(*argumentos)` chamava o **booleano** retornado por
    `callable()` (`TypeError: 'bool' object is not callable`): a chamada
    agora é guardada por `if funcao and callable(funcao)`;
  - `_agendar` recusava argumentos nomeados (`TypeError: ... unexpected
    keyword argument 'text'`, disparado pelo menu avançado): a assinatura
    passou a aceitar `*argumentos` e `**nomeados`, repassados intactos;
  - o `after()` chamado de outro fio levanta `RuntimeError: main thread is
    not in main loop` sempre que o `mainloop` não está despachando (o erro
    era engolido e a atualização descartada). O transporte entre fios
    passou a usar o padrão canônico do tkinter: fila `queue.Queue`
    (`_agendar`) drenada no fio da interface por um `after()` periódico
    de 50 ms (`_bombear_fila`) — nenhum fio de trabalho toca o
    interpretador Tcl e a janela pode ser fechada durante o
    processamento sem propagar erros.
- **Testes da GUI**: novos casos de regressão exercem o caminho completo
  relatado (fio de trabalho → fila → mainloop → widgets), antes não coberto
  — repasse de posicionais/nomeados, atualização partindo de outro fio e o
  pipeline inteiro preenchendo a caixa de transcrição e reabilitando o
  botão.

## [2.1.0] — 2026-11-11

### Adicionado

- **Interface gráfica (GUI)** com customtkinter, no novo pacote `gui/`:
  - `python main.py` sem argumentos (ou com `--gui`) abre a janela; qualquer
    outro conjunto de argumentos segue para a CLI, inalterada;
  - layout do rascunho do projeto: menu sanduíche (☰) com ambiente detectado
    (motor, GPU/CPU, modelo, versões) e atalhos de pastas; seletor de tipo de
    mídia; barra URL + idioma + "Processar Mídia"; corpo em duas colunas
    ("Transcrição Original" e "Tradução Direta", painel reservado);
  - **processamento em fio separado** (`gui/trabalhador.py`): a janela não
    congela durante download/transcrição; atualizações de tela voltam ao
    fio da interface via `after()` (o tkinter não é thread-safe); barra de
    status, botão que desabilita durante a execução e confirmação ao fechar
    com processamento em andamento;
  - a GUI é estritamente camada de visualização: importa e consome as
    funções públicas do backend, sem reimplementar nada.
- **Download apenas áudio (MP3)**: `baixar_midia_apenas_audio(url, destino)`
  no módulo `download.py` (mesmo contrato de `baixar_midia`) — usado pelo
  seletor "Apenas Áudio (MP3)" da GUI; baixa só a melhor faixa de áudio e
  converte para MP3 (via FFmpeg), download muito mais leve.
- Dependência `customtkinter` (requirements.txt e pyproject.toml); sem a
  biblioteca Tk do sistema, a GUI avisa com a instrução de instalação exata
  e a CLI segue 100% funcional.
- 31 novos testes (155 no total): despacho GUI/CLI, orquestração do
  trabalhador com backend dublado (sem janela/rede), modo apenas áudio e
  testes de janela que pulam automaticamente sem Tk/display.

### Alterado

- `main.py` e `media_para_texto/__main__.py` agora roteiam entre GUI e CLI
  (regra isolada em `gui/despacho.py`, testada); `--versao` reporta 2.1.0.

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
