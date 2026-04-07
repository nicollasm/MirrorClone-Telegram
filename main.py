"""
MirrorClone Telegram - Ponto de Entrada Principal
==================================================
Inicializa logging, banco de dados e a interface gráfica.

Uso:
    python main.py

Requisitos:
    pip install -r requirements.txt
"""

import sys
import logging
import traceback
import threading
from pathlib import Path

# ================================================================
# Garante que o diretório raiz do projeto está no sys.path
# ================================================================
PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# ================================================================
# Verifica versão do Python
# ================================================================
if sys.version_info < (3, 10):
    print("❌ ERRO: MirrorClone Telegram requer Python 3.10 ou superior.")
    print(f"   Versão atual: {sys.version}")
    sys.exit(1)

# ================================================================
# Configura logging global
# ================================================================
def setup_logging():
    """Configura o logging para arquivo e console."""
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "mirrorclone.log"

    # Handler de arquivo (rotativo)
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))

    # Handler de console (menos verboso)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(
        "[%(levelname)s] %(message)s"
    ))

    # Handler para suprimir logs desnecessários do Telethon
    logging.getLogger("telethon").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)

    # Configura root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    return logging.getLogger("mirrorclone.main")


# Importa RotatingFileHandler ANTES de chamar setup_logging
import logging.handlers

logger = setup_logging()


def main():
    """Função principal — inicializa e executa o aplicativo."""
    logger.info("=" * 60)
    logger.info("  MirrorClone Telegram — Iniciando...")
    logger.info(f"  Python {sys.version}")
    logger.info("=" * 60)

    # Inicializa o banco de dados
    logger.info("Inicializando banco de dados...")
    from core.db import get_db
    db = get_db()

    # Cria e exibe a janela principal
    logger.info("Iniciando interface gráfica...")
    try:
        import tkinter as tk
        from tkinter import messagebox
        from gui.app import App

        # Intercepta QUALQUER exceção em callbacks Tkinter e mostra na tela
        def _tk_exception_handler(exc_type, exc_value, exc_tb):
            msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
            logger.error(f"Exceção no callback Tkinter:\n{msg}")
            try:
                messagebox.showerror(
                    "Erro Interno",
                    f"{exc_type.__name__}: {exc_value}\n\n"
                    f"Veja os detalhes em logs/mirrorclone.log"
                )
            except Exception:
                pass

        tk.Tk.report_callback_exception = lambda self, *args: _tk_exception_handler(*args)

        app = App()
        logger.info("Interface carregada com sucesso. Iniciando event loop Tkinter...")
        app.mainloop()
    except KeyboardInterrupt:
        logger.info("Encerrado pelo usuário (Ctrl+C).")
    except Exception as e:
        logger.critical(f"Erro fatal na interface: {e}", exc_info=True)
        raise
    finally:
        logger.info("MirrorClone Telegram encerrado.")


if __name__ == "__main__":
    main()
