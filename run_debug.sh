#!/usr/bin/env bash
# ================================================================
# MirrorClone Telegram - Script de Execução COM LOGGING COMPLETO
# Execute: bash run_debug.sh
# Mostra TODOS os erros no terminal em tempo real
# ================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$SCRIPT_DIR/venv"

# Configuração de display WSL2
_WSL_KERNEL=$(uname -r 2>/dev/null)
if echo "$_WSL_KERNEL" | grep -qi "microsoft"; then
    _RUNTIME_DIR="/run/user/$(id -u)"
    if [ -z "$DISPLAY" ]; then
        if [ -S "$_RUNTIME_DIR/wayland-0" ]; then
            export DISPLAY=":0"
            export WAYLAND_DISPLAY="$_RUNTIME_DIR/wayland-0"
        elif [ -d "/tmp/.X11-unix" ] && ls /tmp/.X11-unix/X[0-9]* > /dev/null 2>&1; then
            _SOCK=$(ls /tmp/.X11-unix/X[0-9]* 2>/dev/null | head -1)
            export DISPLAY=":${_SOCK##*/X}"
        else
            export DISPLAY=":0"
        fi
    fi
    export XDG_RUNTIME_DIR="$_RUNTIME_DIR"
    [ ! -d "$XDG_RUNTIME_DIR" ] && mkdir -p "$XDG_RUNTIME_DIR"
fi

echo "⚡ MirrorClone Telegram — DEBUG MODE"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "DISPLAY=$DISPLAY"
echo "Python: $("$VENV/bin/python3" --version 2>&1)"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

"$VENV/bin/python3" -u "$SCRIPT_DIR/main_debug.py" 2>&1
