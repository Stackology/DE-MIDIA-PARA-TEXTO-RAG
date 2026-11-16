"""
Ponto de entrada em linha de comando da auditoria de memória.

Uso:
    python -m media_para_texto.core.auditoria -- python main.py --arquivo aula.mp4

O script Python indicado é executado no próprio processo (o ``tracemalloc``
enxerga todas as alocações); comandos que não são Python rodam em um processo
separado e o relatório mostra o pico de RSS do processo filho.
"""

from __future__ import annotations

from media_para_texto.core.memoria import main

if __name__ == "__main__":  # pragma: no cover - uso por terminal.
    raise SystemExit(main())
