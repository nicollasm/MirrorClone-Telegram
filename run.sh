#!/usr/bin/env bash
# ================================================================
# MirrorClone Telegram - Script de Execução Rápida
# Execute: bash run.sh
# ================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV="$SCRIPT_DIR/venv"

echo "⚡ MirrorClone Telegram — Iniciando..."
echo ""

# Cria venv se não existir
if [ ! -d "$VENV" ]; then
    echo "📦 Criando ambiente virtual..."
    python3 -m venv "$VENV"
fi

# Instala dependências se necessário
if ! "$VENV/bin/python" -c "import customtkinter" 2>/dev/null; then
    echo "📦 Instalando dependências..."
    "$VENV/bin/pip" install -r "$SCRIPT_DIR/requirements.txt"
fi

# Verifica .env
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    echo "⚠️  Arquivo .env não encontrado."
    echo "   Copie .env.example para .env e preencha com seu API_ID e API_HASH"
    echo "   Você também pode preencher diretamente na GUI (aba Configurações Avançadas)"
    echo ""
fi

echo "🚀 Abrindo interface gráfica..."
"$VENV/bin/python" "$SCRIPT_DIR/main.py"
