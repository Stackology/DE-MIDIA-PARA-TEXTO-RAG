"""
Interface gráfica (customtkinter) — camada de visualização do programa.

A GUI não implementa pipeline: importa e consome as funções já existentes do
backend (download, hardware, transcrição, saída) através de
gui.trabalhador, que executa todo o trabalho pesado em um fio separado.

Módulos:
    despacho    -> decide entre GUI e CLI no ponto de entrada;
    botoes      -> botões reutilizáveis (atalhos de pasta);
    dropdown    -> seletor suspenso moderno (sem menus nativos do Tk);
    painel      -> painel de configurações avançadas (abas: Ambiente/Motor/Pastas);
    trabalhador -> ponte com o backend (fio de segundo plano, callbacks);
    pastas      -> abertura segura das pastas de saída no sistema;
    janela      -> widgets e layout (customtkinter), rascunho do projeto.
"""

from media_para_texto.gui.despacho import deve_abrir_interface_grafica

__all__ = ["deve_abrir_interface_grafica", "iniciar"]


def iniciar() -> None:
    """
    Abre a janela principal e entra no loop de eventos (bloqueante).

    O import da janela é tardio (dentro da função): a GUI e suas dependências
    (Tk do sistema + customtkinter) só são exigidas quando alguém de fato abre
    a interface — o resto do programa, inclusive os testes, funciona sem elas.

    Raises:
        SystemExit: Quando a biblioteca Tk do sistema ou o customtkinter
            estiverem ausentes, com instruções de correção.
    """
    try:
        from media_para_texto.gui.janela import AppConversorMidia
    except ImportError as exc:
        raise SystemExit(
            f"Dependência gráfica ausente: {exc}\n\n"
            "Instale a biblioteca Tk do sistema e o customtkinter:\n"
            "    Manjaro/Arch:  sudo pacman -S tk\n"
            "    Ubuntu/Debian: sudo apt install python3-tk\n"
            "    pip install customtkinter"
        ) from exc

    aplicativo = AppConversorMidia()
    aplicativo.mainloop()
