"""
MirrorClone Telegram - Configurações Globais
============================================
Centraliza todas as constantes e configurações padrão do sistema.
Pode ser sobrescrito pelas configurações salvas no banco de dados.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Carrega variáveis do .env
load_dotenv()

# ================================================================
# DIRETÓRIOS BASE
# ================================================================
BASE_DIR = Path(__file__).parent.parent  # Raiz do projeto
SESSIONS_DIR = BASE_DIR / "sessions"    # Arquivos .session do Telethon
CONFIG_DIR = BASE_DIR / "config"        # Configurações adicionais
DB_PATH = BASE_DIR / "mirrorclone.db"   # Banco SQLite principal

# Cria diretórios necessários se não existirem
SESSIONS_DIR.mkdir(exist_ok=True)
CONFIG_DIR.mkdir(exist_ok=True)

# ================================================================
# CREDENCIAIS TELEGRAM API
# ================================================================
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")

# ================================================================
# CONFIGURAÇÕES DE CLONAGEM (valores padrão)
# ================================================================
DEFAULT_BATCH_SIZE = 500            # Mídias por lote
DEFAULT_DELAY_BASE = 1.2           # Delay base entre envios (segundos)
DEFAULT_DELAY_RANDOM = 0.8        # Variação aleatória no delay (±segundos)
DEFAULT_DELAY_MIN = 0.8           # Delay mínimo absoluto
DEFAULT_DELAY_MAX = 3.5           # Delay máximo absoluto
DEFAULT_BATCH_PAUSE_MIN = 30      # Pausa mínima entre batches (segundos)
DEFAULT_BATCH_PAUSE_MAX = 90      # Pausa máxima entre batches (segundos)
DEFAULT_MAX_PARALLEL_ACCOUNTS = 3 # Máximo de contas simultâneas
DEFAULT_MAX_MEDIA_PER_HOUR = 200  # Limite de velocidade (mídias/hora)

# ================================================================
# ANTI-BAN
# ================================================================
# Tempo de espera quando FloodWaitError é recebido (em segundos extras)
FLOOD_WAIT_EXTRA = 10
# Multiplicador de delay após erro (back-off exponencial)
ERROR_BACKOFF_MULTIPLIER = 2.0
MAX_RETRIES = 5                   # Tentativas máximas por mensagem

# ================================================================
# INTERFACE
# ================================================================
APP_NAME = "MirrorClone Telegram"
APP_VERSION = "2.0.0"
THEME = "dark"
COLOR_THEME = "blue"
WINDOW_SIZE = "1300x820"
LOG_MAX_LINES = 2000              # Máximo de linhas no log da GUI

# ================================================================
# BANCO DE DADOS
# ================================================================
DB_VERSION = 2   # Incrementado para garantir migração se necessário

# ================================================================
# TIPOS DE MÍDIA ACEITOS
# ================================================================
ACCEPTED_MEDIA_MIMETYPES = {
    "video/mp4", "video/mpeg", "video/quicktime", "video/x-msvideo",
    "video/x-matroska", "video/webm", "video/3gpp", "video/x-flv",
    "video/avi", "video/mov", "video/mkv",
    "image/gif",  # GIFs animados tratados como vídeo
}
