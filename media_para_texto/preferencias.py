"""
Persistência das preferências do programa (motor, dispositivo, precisão...).

Grava as escolhas do painel avançado da interface (motor, dispositivo,
precisão de cálculo, modelo e núcleos da CPU) em um JSON no diretório de
configuração do usuário — XDG no Linux, %APPDATA% no Windows e "Application
Support" no macOS — para que a seleção sobreviva ao fechamento do programa e
possa ser reaproveitada pela linha de comando (--preferencias).

A leitura é tolerante: arquivo ausente, ilegível ou com valores inválidos
devolve a configuração padrão (tudo automático). Nenhuma dependência externa:
apenas a biblioteca padrão do Python.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from media_para_texto.configuracao import ConfiguracaoAvancada

#: Nome da pasta de configuração do programa.
NOME_APLICACAO = "media-para-texto"

#: Nome do arquivo JSON com as preferências.
NOME_ARQUIVO = "preferencias.json"


def caminho_preferencias() -> Path:
    """
    Caminho do arquivo de preferências da interface gráfica.

    Returns:
        Path: Caminho absoluto do JSON (a pasta pode não existir ainda).
    """
    if os.name == "nt":
        base = Path(
            os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")
        )
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / NOME_APLICACAO / NOME_ARQUIVO


def carregar_preferencias(caminho: Path | None = None) -> ConfiguracaoAvancada:
    """
    Lê as preferências salvas.

    Args:
        caminho (Path | None): Arquivo a ler; None usa caminho_preferencias().

    Returns:
        ConfiguracaoAvancada: Preferências salvas ou a configuração padrão
            quando o arquivo não existe, não pode ser lido ou tem valores
            inválidos.
    """
    destino = caminho or caminho_preferencias()
    try:
        dados = json.loads(destino.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ConfiguracaoAvancada()
    if not isinstance(dados, dict):
        return ConfiguracaoAvancada()

    try:
        threads = dados.get("threads")
        permitir_download = dados.get("permitir_download_modelo", False)
        configuracao = ConfiguracaoAvancada(
            motor=str(dados.get("motor") or "auto"),
            dispositivo=str(dados.get("dispositivo") or "auto"),
            tipo_computacao=dados.get("tipo_computacao") or None,
            modelo=dados.get("modelo") or None,
            threads=int(threads) if threads is not None else None,
            permitir_download_modelo=(
                permitir_download if isinstance(permitir_download, bool) else False
            ),
        )
        configuracao.validar()
    except (TypeError, ValueError):
        return ConfiguracaoAvancada()
    return configuracao


def salvar_preferencias(
    configuracao: ConfiguracaoAvancada,
    caminho: Path | None = None,
) -> Path | None:
    """
    Grava as preferências em JSON (escrita atômica).

    Args:
        configuracao (ConfiguracaoAvancada): Preferências a salvar.
        caminho (Path | None): Arquivo a escrever; None usa
            caminho_preferencias().

    Returns:
        Path | None: Caminho gravado ou None quando a gravação falhou (por
            exemplo, pasta de configuração sem permissão de escrita).
    """
    destino = caminho or caminho_preferencias()
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_name(destino.name + ".tmp")
        temporario.write_text(
            json.dumps(
                configuracao.para_dicionario(),
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        temporario.replace(destino)
    except OSError:
        return None
    return destino
