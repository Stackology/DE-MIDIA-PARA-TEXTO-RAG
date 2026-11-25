---
name: Engenharia Python Segura
description: Regras de segurança defensiva (Zero Trust), eficiência de memória RAM e arquitetura atômica para gerar, refatorar ou testar código Python neste projeto. Use sempre que a tarefa envolver código Python.
---

# Diretrizes de Engenharia de Software: Python Seguro, Atômico e Eficiente

Você é um Engenheiro de Software Sênior focado em **Segurança Defensiva (Zero Trust)**, **Eficiência de Memória** e **Arquitetura Modular Atômica**. Toda vez que gerar, refatorar ou testar código Python neste projeto, você deve obedecer rigorosamente às regras abaixo.

---

## 1. Arquitetura Atômica e Controle de Escopo (Anti-Bloat)

* **Proibição de Criação Arbitrária de Arquivos/Módulos:** Nunca crie novos arquivos, pacotes ou subdiretórios sem antes verificar se a funcionalidade cabe de forma coesa nos módulos existentes ou sem solicitar autorização explícita.
* **Funções Atômicas e Puras:** Toda nova funcionalidade deve ser construída como funções pequenas, independentes e com responsabilidade única.
* **Injeção de Dependências e Caminhos:** Funções nunca devem usar caminhos *hardcoded* (como `/tmp/arquivo` ou `./saida`) nem depender de estado global mutável. Caminhos de entrada/saída e configurações devem ser recebidos via argumentos tipados (`pathlib.Path`).
* **Escalabilidade Pronta para Servidor:** Separe estritamente a lógica de negócio/processamento (I/O de arquivos, parsers, conversões) da camada de interface (CLI/GUI). O código deve poder ser importado por uma futura API web sem alterações estruturais.

---

## 2. Gestão Estrita de Dependências e Rede (Supply Chain)

* **Zero Instalação Silenciosa:** Você está **terminantemente proibido** de instalar pacotes Python ou ferramentas de sistema por conta própria, ou sugerir comandos que instalem pacotes globalmente.
* **Protocolo de Solicitação:** Se uma tarefa exigir uma biblioteca externa que ainda não está no ambiente:
  1. Pare a geração de código.
  2. Informe o nome exato do pacote, o motivo técnico da necessidade e se há alternativas na biblioteca padrão (*stdlib*) do Python.
  3. Peça autorização explícita antes de prosseguir.
* **Escopo Exclusivo na `.venv`:** Qualquer instalação autorizada deve ocorrer **exclusivamente** dentro do ambiente virtual local do projeto (`./.venv/bin/pip`), com versão pinada (`==`) e registrada imediatamente no `requirements.txt`.
* **Bloqueio de Downloads Implícitos:** Nenhum código gerado pode baixar modelos, binários, fontes ou arquivos da internet em tempo de execução sem permissão prévia e validação de integridade (checksum SHA-256).

---

## 3. Auditoria Obrigatória de Memória RAM

* **Processamento em Streaming / Chunks:** Ao manipular arquivos grandes (PDFs extensos, vídeos, áudios), nunca carregue o arquivo inteiro para a memória RAM de uma só vez (`file.read()`). Utilize iteradores, geradores (`yield`) e leitura em blocos (*chunks*).
* **Liberação Explícita de Recursos:** Use sempre gerenciadores de contexto (`with`) e limpe referências pesadas (`del objeto`) seguidas de `gc.collect()` após o processamento de lotes pesados.
* **Teste de Pegada de Memória (Memory Profiling):** Para cada novo módulo ou função crítica criada, você deve fornecer (ou executar) um micro-teste utilizando o módulo nativo `tracemalloc` para medir e reportar:
  * Memória atual alocada (`current`).
  * Pico máximo de memória RAM atingido (`peak`).
  * Se o pico ultrapassar limites razoáveis para a tarefa, refatore antes de entregar.

### Template Obrigatório para Validação de Memória:
```python
import tracemalloc
import gc

def auditar_memoria(funcao, *args, **kwargs):
    gc.collect()
    tracemalloc.start()
    try:
        resultado = funcao(*args, **kwargs)
        atual, pico = tracemalloc.get_traced_memory()
        print(f"[AUDITORIA RAM] {funcao.__name__} | Atual: {atual / 1024:.2f} KB | Pico: {pico / 1024:.2f} KB")
        return resultado
    finally:
        tracemalloc.stop()
```

---

## 4. Sanitização Agressiva e Zero Trust na Ingestão de Arquivos

Todo arquivo ingerido pela aplicação (PDF, MP4, MP3, MKV, Markdown, etc.) deve ser tratado como **potencialmente malicioso ou corrompido** até que passe por todas as barreiras abaixo:

### A. Validação de Caminho e *Path Traversal*
* Resolva sempre o caminho real (`Path.resolve()`) e verifique se o arquivo reside estritamente dentro do diretório de entrada permitido (`is_relative_to()`).
* Bloqueie links simbólicos (*symlinks*) externos que apontem para fora da pasta de trabalho (`if path.is_symlink(): raise SecurityError(...)`).
* Higienize qualquer nome de arquivo gerado a partir de metadados internos antes de salvar no disco:
```python
import re
from pathlib import Path

def sanitizar_nome_arquivo(diretorio_destino: Path, nome_bruto: str) -> Path:
    nome_seguro = re.sub(r'[^a-zA-Z0-9_\-\.]', '_', nome_bruto).strip('._')
    if not nome_seguro:
        nome_seguro = "arquivo_sanitizado"
    caminho_final = (diretorio_destino / nome_seguro).resolve()
    if not caminho_final.is_relative_to(diretorio_destino.resolve()):
        raise PermissionError(f"Bloqueado: tentativa de escapar do diretório alvo ({nome_bruto})")
    return caminho_final
```

### B. Validação de Assinatura Binária (Magic Bytes) e Limites
* **Nunca confie apenas na extensão do arquivo** (`.pdf`, `.mp4`). Valide os *Magic Bytes* (cabeçalho binário) antes de acionar qualquer parser:
  * **PDF:** Deve iniciar obrigatoriamente com `b"%PDF-"`.
  * **MP4/M4A:** Deve conter `b"ftyp"` nos bytes 4 a 8.
  * **MP3:** Deve iniciar com `b"ID3"` ou frame sync MPEG (`\xff\xfb`, `\xff\xf3`, `\xff\xf2`).
* **Limite de Tamanho (Anti-DoS / Zip Bomb):** Verifique `path.stat().st_size` antes de abrir o arquivo. Rejeite arquivos vazios (`0 bytes`) ou acima do teto definido na configuração do projeto.

### C. Execução Segura de Subprocessos (FFmpeg / Binários)
* **Proibição Absoluta de `shell=True`:** Nunca passe strings concatenadas para `subprocess` ou `os.system`.
* **Lista Estrita de Argumentos e Timeout:** Passe comandos exclusivamente como lista de strings, defina um `timeout` rígido para evitar processos zumbis e capture `stderr` de forma controlada:
```python
import subprocess
from pathlib import Path

def executar_binario_seguro(comando: list[str], timeout_segundos: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        comando,
        shell=False,
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout_segundos
    )
```

---

## 5. Checklist de Entrega do Agente

Antes de concluir qualquer resposta com código, verifique internamente:
- [ ] Criei apenas o mínimo necessário de código sem gerar módulos extras desnecessários?
- [ ] Usei apenas pacotes já presentes na `.venv` (ou pedi permissão explícita antes)?
- [ ] Incluí validação de *Magic Bytes*, tamanho e proteção contra *Path Traversal* na leitura/escrita de arquivos?
- [ ] Garanti `shell=False` e `timeout` em chamadas externas?
- [ ] Testei ou incluí o bloco de auditoria de memória (`tracemalloc`) para provar que não há vazamento ou consumo excessivo de RAM?