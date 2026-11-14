"""
Interface gráfica em Flet — nova camada de visualização do programa.

A ``gui2`` espelha a interface anterior (``media_para_texto.gui``) sem alterar
o motor nem o formato dos comandos de terminal existentes. A CLI ganha apenas
o atalho explícito ``--gui2`` (e a função
``media_para_texto.cli.iniciar_interface_grafica_2``) para abrir esta janela
durante a migração. Ela conversa com o backend exatamente pelos mesmos pontos
públicos, através de ``gui2.trabalhador``, que executa o pipeline em um fio
separado e reporta o andamento por callbacks.

Módulos:
    despacho    -> decisão entre interface gráfica e CLI;
    botoes      -> botões reutilizáveis (atalhos de pasta);
    dropdown    -> fábrica dos seletores suspensos (Material);
    formatos    -> catálogo do seletor de tipo de mídia;
    idiomas     -> catálogo do seletor de idioma/destino da tradução;
    painel      -> painel avançado em diálogo (abas Ambiente/Motor/Pastas);
    trabalhador -> ponte com o backend (fio de segundo plano, callbacks);
    pastas      -> abertura segura das pastas de saída no sistema;
    janela      -> widgets e layout em Flet.
"""

from __future__ import annotations

from media_para_texto.gui2.despacho import deve_abrir_interface_grafica

__all__ = ["deve_abrir_interface_grafica", "iniciar"]


def iniciar() -> None:
    """
    Abre a janela principal e entra no loop de eventos do Flet (bloqueante).

    O import do Flet e da janela é feito apenas na chamada — a CLI continua
    funcionando em ambientes sem dependências gráficas.
    """
    try:
        import flet as ft
    except ImportError as exc:  # pragma: no cover - depende do ambiente.
        raise SystemExit(
            "A interface em Flet requer a biblioteca 'flet'. "
            "Instale as dependências com: pip install -r requirements.txt"
        ) from exc

    from media_para_texto.gui2.janela import main

    ft.run(main)
