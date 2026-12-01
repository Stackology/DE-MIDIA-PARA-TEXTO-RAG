#!/usr/bin/env bash
# ============================================================================
# Media para Texto — build Linux (PyInstaller + AppImage), Release 1.0.0
#
# Uso:
#   ./scripts/build_linux.sh              # onedir + AppDir + AppImage (se houver appimagetool)
#   ./scripts/build_linux.sh --onefile    # um único executável + AppImage
#   ./scripts/build_linux.sh --no-appimage# apenas PyInstaller + AppDir
#
# Requisitos:
#   - Python 3.10+ com as dependências de requirements.txt
#   - PyInstaller instalado no mesmo interpretador (pip install pyinstaller)
#   - appimagetool no PATH (opcional; sem ele o AppDir fica pronto para uso)
#   - FFmpeg no sistema em tempo de execução (não é embutido no binário)
# ============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON="${PYTHON:-$ROOT_DIR/.venv/bin/python}"
if [ ! -x "$PYTHON" ]; then
    PYTHON="$(command -v python3 || true)"
fi
if [ -z "$PYTHON" ] || [ ! -x "$PYTHON" ]; then
    echo "ERRO: Python 3 não encontrado. Defina PYTHON=/caminho/do/python." >&2
    exit 1
fi

ONE_FILE=0
GERAR_APPIMAGE=1
for argumento in "$@"; do
    case "$argumento" in
        --onefile)
            ONE_FILE=1
            ;;
        --no-appimage)
            GERAR_APPIMAGE=0
            ;;
        -h|--help)
            sed -n '2,20p' "$0"
            exit 0
            ;;
        *)
            echo "ERRO: argumento desconhecido: $argumento" >&2
            echo "Use --onefile, --no-appimage ou --help." >&2
            exit 2
            ;;
    esac
done

VERSION="$("$PYTHON" -c 'from media_para_texto.versao import __versao__; print(__versao__)')"
ARCH="${ARCH:-$(uname -m)}"
APPIMAGE_TOOL="${APPIMAGETOOL:-$(command -v appimagetool || true)}"

echo "==> Media para Texto v${VERSION} (${ARCH})"
echo "==> Interpretador: $PYTHON"

# 1) Verificação antecipada do PyInstaller (falha antes de apagar builds).
if ! "$PYTHON" -m PyInstaller --version >/dev/null 2>&1; then
    echo "ERRO: PyInstaller não está instalado neste interpretador." >&2
    echo "Instale com: $PYTHON -m pip install pyinstaller" >&2
    exit 1
fi

# 2) Limpeza determinística de builds anteriores (nada de cache reaproveitado).
echo "==> Limpando build/ e dist/"
rm -rf "$ROOT_DIR/build" "$ROOT_DIR/dist"

# 3) PyInstaller com a spec versionada.
echo "==> Executando PyInstaller"
MEDIA_PARA_TEXTO_ONEFILE="$ONE_FILE" \
    "$PYTHON" -m PyInstaller --clean --noconfirm "$ROOT_DIR/media-para-texto.spec"

BINARIO="$ROOT_DIR/dist/media-para-texto"
if [ "$ONE_FILE" -eq 1 ]; then
    if [ ! -x "$BINARIO" ]; then
        echo "ERRO: binário onefile não foi gerado em $BINARIO" >&2
        exit 1
    fi
else
    if [ ! -x "$BINARIO/media-para-texto" ]; then
        echo "ERRO: binário onedir não foi gerado em $BINARIO/media-para-texto" >&2
        exit 1
    fi
fi

# 4) Estrutura AppDir (padrão AppImage): binário, desktop, ícone e AppRun.
echo "==> Montando AppDir"
APPDIR="$ROOT_DIR/dist/AppDir"
rm -rf "$APPDIR"
mkdir -p \
    "$APPDIR/usr/bin" \
    "$APPDIR/usr/lib/media-para-texto" \
    "$APPDIR/usr/share/applications" \
    "$APPDIR/usr/share/icons/hicolor/scalable/apps" \
    "$APPDIR/usr/share/icons/hicolor/256x256/apps"

if [ "$ONE_FILE" -eq 1 ]; then
    install -m 0755 "$BINARIO" "$APPDIR/usr/lib/media-para-texto/media-para-texto"
else
    cp -a "$BINARIO/." "$APPDIR/usr/lib/media-para-texto/"
fi

# Cliente desktop do Flet (opcional): o hook do PyInstaller embute o cliente do
# cache em _internal/flet_desktop/app/flet (onedir) ou dentro do binário
# (onefile). Só copiamos um cliente à parte quando o usuário exige um caminho
# específico (FLET_VIEW_PATH) ou quando o onedir não trouxe o cliente.
FLET_CLIENT_DIR=""
if [ -n "${FLET_VIEW_PATH:-}" ] && [ -x "${FLET_VIEW_PATH}/flet" ]; then
    FLET_CLIENT_DIR="$FLET_VIEW_PATH"
elif [ "$ONE_FILE" -eq 0 ] && [ -x "$BINARIO/_internal/flet_desktop/app/flet" ]; then
    echo "==> Cliente Flet já embutido pelo PyInstaller (--gui2 offline)."
elif [ "$ONE_FILE" -eq 1 ]; then
    echo "==> onefile: cliente Flet já vai dentro do binário (hook), se em cache."
else
    # Fallback para onedir sem cliente embutido: procura no cache do Flet.
    for candidato in \
        "${HOME:-}"/.flet/client/flet-desktop-*/flet \
        "${HOME:-}/.cache/flet/flet"; do
        if [ -x "$candidato/flet" ]; then
            FLET_CLIENT_DIR="$candidato"
            break
        fi
    done
fi

if [ -n "$FLET_CLIENT_DIR" ]; then
    echo "==> Embarcando cliente Flet de $FLET_CLIENT_DIR"
    mkdir -p "$APPDIR/usr/lib/media-para-texto/flet_client"
    cp -a "$FLET_CLIENT_DIR/." "$APPDIR/usr/lib/media-para-texto/flet_client/"
fi

# Lançador único: funciona para onedir e onefile e injeta o cliente Flet.
cat > "$APPDIR/usr/bin/media-para-texto" <<'LAUNCHER'
#!/usr/bin/env bash
set -euo pipefail
PREFIX="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [ -d "$PREFIX/usr/lib/media-para-texto/flet_client" ]; then
    export FLET_VIEW_PATH="$PREFIX/usr/lib/media-para-texto/flet_client"
fi
exec "$PREFIX/usr/lib/media-para-texto/media-para-texto" "$@"
LAUNCHER

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$HERE/usr/bin/media-para-texto" "$@"
APPRUN

install -m 0644 "$ROOT_DIR/assets/media-para-texto.desktop" \
    "$APPDIR/media-para-texto.desktop"
install -m 0644 "$ROOT_DIR/assets/media-para-texto.desktop" \
    "$APPDIR/usr/share/applications/media-para-texto.desktop"
install -m 0644 "$ROOT_DIR/assets/media-para-texto.svg" \
    "$APPDIR/media-para-texto.svg"
install -m 0644 "$ROOT_DIR/assets/media-para-texto.svg" \
    "$APPDIR/usr/share/icons/hicolor/scalable/apps/media-para-texto.svg"
install -m 0644 "$ROOT_DIR/assets/media-para-texto.png" \
    "$APPDIR/usr/share/icons/hicolor/256x256/apps/media-para-texto.png"
ln -sf media-para-texto.svg "$APPDIR/.DirIcon"
chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/media-para-texto"

# 5) Empacotamento AppImage (se appimagetool existir) ou AppDir pronto.
APPIMAGE="$ROOT_DIR/dist/MediaParaTexto-${VERSION}-${ARCH}.AppImage"
if [ "$GERAR_APPIMAGE" -eq 1 ] && [ -n "$APPIMAGE_TOOL" ]; then
    echo "==> Gerando AppImage com $APPIMAGE_TOOL"
    # APPIMAGE_EXTRACT_AND_RUN permite usar o appimagetool sem FUSE.
    APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$APPIMAGE_TOOL" --no-appstream "$APPDIR" "$APPIMAGE"
    echo "==> AppImage: $APPIMAGE"
else
    echo "==> appimagetool ausente ou desativado; AppDir pronto em: $APPDIR"
    echo "    Para gerar manualmente: ARCH=$ARCH appimagetool $APPDIR $APPIMAGE"
fi

# 6) Pacote portátil adicional (onedir) para distribuição sem AppImage.
if [ "$ONE_FILE" -eq 0 ]; then
    TARBALL="$ROOT_DIR/dist/MediaParaTexto-${VERSION}-linux-${ARCH}.tar.gz"
    echo "==> Gerando pacote portátil: $TARBALL"
    tar -C "$ROOT_DIR/dist" -czf "$TARBALL" media-para-texto
fi

echo
echo "==> Build concluído (v${VERSION})"
if [ "$ONE_FILE" -eq 1 ]; then
    echo "    Binário:  dist/media-para-texto"
else
    echo "    Binário:  dist/media-para-texto/media-para-texto"
fi
echo "    AppDir:   dist/AppDir"
if [ -f "$APPIMAGE" ]; then
    echo "    AppImage: dist/$(basename "$APPIMAGE")"
fi
