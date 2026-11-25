SYSTEM PRESET & CODE GUIDELINES (AGENT INSTRUCTIONS)

Este documento estabelece as diretrizes arquiteturais, os padrões de código e o estilo de desenvolvimento obrigatórios para qualquer implementação de software neste projeto.

## 1. Filosofia de Engenharia

1. **Determinismo e Execução Local (Offline-First):**
    
    - O software deve ser 100% autônomo, determinístico e local.
        
    - Proibida a dependência de APIs pagas, serviços em nuvem ou processamento externo para funcionalidades core.
        
    - Privacidade total dos dados do usuário (I/O totalmente local).
        
2. **Eficiência e Footprint de Hardware Universal (Anti-Slop):**
    
    - Escreva código enxuto, priorizando baixo consumo de memória (RAM/VRAM) e ciclo de CPU.
        
    - O software deve rodar desde uma estação desktop robusta (ex: GPU NVIDIA dedicada com CUDA) até hardwares modestos (ex: notebook antigo, processador Ryzen 3 sem GPU dedicada, iGPU integradas e futuras portas para arquitetura ARM/Mobile).
        
    - Não presuma hardware infinito.
        
3. **Arquitetura Modular (Acoplamento Fraco / Coesão Alta):**
    
    - Projete cada módulo de forma independente (ex: Extração de Mídia, Transcrição Speech-to-Text, Formatação e Geração de Saída).
        
    - Componentes devem ser facilmente intercambiáveis ou plugáveis (desktop CLI, GUI, automações ou versões mobile).
        

## 2. Estratégia de Fallback e Inspeção de Hardware

Toda execução intensiva (como modelos de Inteligência Artificial local) deve implementar detecção automática de ambiente:

- **Hardware com GPU Dedicada (CUDA):**
    
    - Utilizar motores otimizados para GPU (ex: `faster-whisper` em `float16`).
        
    - Permitir modelos de maior precisão (`small`, `medium`).
        
- **Hardware sem GPU / CPU Limitada:**
    
    - Chavear automaticamente para execução em CPU utilizando compilações em C/C++ otimizadas para instruções de CPU como AVX2 (ex: `whisper.cpp` ou `faster-whisper` via CPU).
        
    - Selecionar automaticamente modelos quantizados e leves (`tiny`, `base`).
        

## 3. Pilha Tecnológica e Padrões de I/O de Mídia

- **Abordagem Universal de Mídia:**
    
    - Não crie leitores específicos para cada extensão. Utilize o **FFmpeg** via chamadas de sistema determinísticas (`subprocess` em Python ou `FFmpegKit` no mobile) para _demuxing_ e normalização.
        
    - Padrão de extração de áudio para STT: `WAV`, mono, `16000 Hz`, codec `pcm_s16le`.
        
- **Formatação de Saída:**
    
    - Gerar conteúdos em Markdown (`.md`) e Legendas (`.srt`) contendo marcações temporais (`timestamps`) estruturadas e precisas para facilitar a indexação semântica em sistemas de RAG.
        

## 4. Padrões de Documentação de Código (CRÍTICO)

O agente deve seguir rigorosamente as regras abaixo ao gerar ou refatorar código:

1. **Clareza e Precisão:**
    
    - Todo arquivo, classe e função deve conter docstrings claras descrevendo responsabilidade, entradas (`args`), saídas (`returns`) e exceções esperadas.
        
2. **Direto ao Ponto (Sem Prolixidade Téorica):**
    
    - A documentação e os comentários devem explicar **o que o código faz** e **por que determinado padrão foi escolhido** (ex: o porquê dos argumentos do FFmpeg).
        
    - **NÃO** faça citações acadêmicas, históricas ou referências longas a livros, a menos que explicitamente solicitado.
        
    - Foque na documentação operacional técnica.
        
3. **Comentários de Bloco:**
    
    - Comente o raciocínio lógico em passos complexos (ex: fluxo de verificação de hardware, preparação de buffers de áudio, parsing de blocos de tempo).
        

## 5. Formato Padrão do Código (Exemplo Esperado)

```
"""
Módulo de manipulação e extração de áudio via FFmpeg.
Responsável por converter contêineres de vídeo/áudio em arquivos WAV padronizados.
"""

import subprocess
from pathlib import Path

def extrair_audio_otimizado(caminho_entrada: Path, caminho_saida: Path) -> None:
    """
    Executa o FFmpeg para isolar e padronizar o áudio da mídia de entrada.

    Args:
        caminho_entrada (Path): Caminho para o arquivo de vídeo/áudio original.
        caminho_saida (Path): Caminho onde o áudio WAV 16kHz será salvo.

    Raises:
        RuntimeError: Se o comando FFmpeg falhar na execução.
    """
    # Comando determinístico: 1 canal (mono), 16kHz de amostragem, codec pcm_s16le
    comando = [
        "ffmpeg", "-y",
        "-i", str(caminho_entrada),
        "-ar", "16000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        str(caminho_saida)
    ]

    resultado = subprocess.run(comando, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if resultado.returncode != 0:
        raise RuntimeError(f"Falha ao extrair áudio do arquivo: {caminho_entrada.name}")
```
## 6. Convenção de commits 
Sempre que concluir com sucesso uma tarefa ou alteração isolada de código, execute automaticamente um commit atômico usando a identidade OpenCode Agent <opencode@local.ai> e uma mensagem descritiva no padrão conventional commits (ex: feat: ..., fix: ...). Nunca utilize a minha identidade pessoal para os seus commits.

## 7. Agentes e skills do projeto

- `engenheiro-python` (agente `all`): use para implementar ou refatorar código Python; ele carrega a skill de segurança antes de editar.
- `revisor-seguranca` (subagente somente-leitura): use para auditar mudanças antes do commit.
- `engenharia-python-segura` (skill): carregue com `@engenharia-python-segura` sempre que a tarefa envolver código Python.

Ao gerar ou refatorar Python, carregue a skill `engenharia-python-segura` e aplique o checklist de entrega antes de finalizar.