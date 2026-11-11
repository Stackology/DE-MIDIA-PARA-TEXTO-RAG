"""
Códigos de saída da CLI (contrato estável para scripts e automações).

Valores:
    0   -> sucesso;
    1   -> falha de processamento, download ou ambiente;
    2   -> uso inválido (argumentos malformados ou origem inexistente);
    130 -> interrompido pelo usuário (Ctrl+C).
"""

from __future__ import annotations

EXIT_OK = 0
EXIT_FALHA = 1
EXIT_USO = 2
EXIT_INTERROMPIDO = 130
