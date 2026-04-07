#!/usr/bin/env bash
# ================================================================
# MirrorClone Telegram - Script de Execução Rápida
# Execute: bash run.sh
# ================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$SCRIPT_DIR/venv"

# ================================================================
# Configuração de display para WSL2 com WSLg (Windows 11)
# ================================================================
_WSL_KERNEL=$(uname -r 2>/dev/null)
if echo "$_WSL_KERNEL" | grep -qi "microsoft"; then
    # Ambiente WSL detectado — usa WSLg (nativo no Windows 11 + WSL2)
    _RUNTIME_DIR="/run/user/$(id -u)"

    # DISPLAY via WSLg (X11 socket do WSLg)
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

    # Garante que o XDG_RUNTIME_DIR está correto para WSLg
    export XDG_RUNTIME_DIR="$_RUNTIME_DIR"
    [ ! -d "$XDG_RUNTIME_DIR" ] && mkdir -p "$XDG_RUNTIME_DIR"
fi

echo "⚡ MirrorClone Telegram — Iniciando..."
echo ""

# Cria venv se não existir
if [ ! -d "$VENV" ]; then
    echo "📦 Criando ambiente virtual..."
    python3 -m venv "$VENV"
fi

# Instala dependências se necessário
if ! "$VENV/bin/python3" -c "import customtkinter" 2>/dev/null; then
    echo "📦 Instalando dependências..."
    "$VENV/bin/pip" install -r "$SCRIPT_DIR/requirements.txt"
fi

# Limpa caches Python desatualizados (garante código novo sempre executa)
echo "🧹 Limpando caches Python..."
find "$SCRIPT_DIR" -type d -name __pycache__ \
    ! -path "$SCRIPT_DIR/venv/*" \
    -exec rm -rf {} + 2>/dev/null || true

# Verifica .env
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    echo "⚠️  Arquivo .env não encontrado."
    echo "   Copie .env.example para .env e preencha com seu API_ID e API_HASH"
    echo "   Você também pode preencher diretamente na GUI (aba Configurações Avançadas)"
    echo ""
fi

echo "🚀 Abrindo interface gráfica..."
"$VENV/bin/python3" "$SCRIPT_DIR/main.py"
