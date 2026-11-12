"""
Interface de linha de comando (CLI) do conversor de mídia & downloader.

Pacote de apresentação: interpreta argumentos, reporta o ambiente detectado,
baixa mídias via URL quando solicitado e apresenta o progresso do pipeline.
A lógica de processamento vive no módulo pipeline, permitindo reutilização
por GUIs e automações.

Organização (uma responsabilidade por módulo):
    codigos_saida -> códigos de saída (contrato para scripts);
    argumentos    -> definição das flags (argparse);
    coleta        -> resolução das origens (--url/--arquivo/posicional);
    diagnostico   -> relatório de hardware e ferramentas (--diagnostico);
    gif           -> conversão de mídias em GIF animado (--gif);
    relatorios    -> formatação das mensagens do terminal;
    principal     -> orquestração e ponto de entrada main().
"""

from __future__ import annotations

from media_para_texto.cli.codigos_saida import (
    EXIT_FALHA,
    EXIT_INTERROMPIDO,
    EXIT_OK,
    EXIT_USO,
)
from media_para_texto.cli.principal import main

__all__ = [
    "EXIT_FALHA",
    "EXIT_INTERROMPIDO",
    "EXIT_OK",
    "EXIT_USO",
    "main",
]
