#!/usr/bin/env bash
# Script de conveniência do Conversor de Mídia para Texto & Downloader (RAG).
#
# O que faz: transcreve TODA mídia presente em ./entrada e grava os arquivos
# .md e .srt em ./transcricoes, adaptando-se automaticamente ao hardware
# (GPU NVIDIA com CUDA quando disponível; CPU com modelo quantizado caso
# contrário).
#
# Uso:
#   ./converter.sh                 # transcreve tudo que estiver em ./entrada
#   ./converter.sh --idioma pt      # repassa opções ao programa
#   ./converter.sh --sobrescrever   # reprocessa mesmo se o .md já existir
#   ./converter.sh --legendar       # também queima a legenda nos vídeos
#
# Para baixar e transcrever direto de uma URL (sem usar ./entrada):
#   .venv/bin/python main.py --url 'https://youtu.be/xxxx' --pasta-saida transcricoes
#
# Outras opções: rode 'python main.py --help' para a lista completa.
set -euo pipefail

cd "$(dirname "$0")"

# Usa o ambiente virtual do projeto quando existir; senão, o Python do sistema.
if [ -x ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
else
    PYTHON="python3"
fi

exec "$PYTHON" main.py entrada -o transcricoes "$@"
