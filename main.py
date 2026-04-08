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
import logging.handlers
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
if sys.version_info < (3, 12):
    print("❌ ERRO: MirrorClone Telegram requer Python 3.12 ou superior.")
    print(f"   Versão atual: {sys.version}")
    sys.exit(1)


# ================================================================
# Configura logging global
# ================================================================
def setup_logging() -> logging.Logger:
    """Configura o logging para arquivo e console."""
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "mirrorclone.log"

    # Handler de arquivo (rotativo) – captura TUDO no arquivo
    file_handler = logging.handlers.RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB por arquivo
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    ))

    # Handler de console com Rich (fallback para StreamHandler puro se necessário)
    try:
        from rich.logging import RichHandler
        console_handler = RichHandler(
            show_path=False,
            rich_tracebacks=True,
            show_time=False,
            level=logging.INFO
        )
    except Exception:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(logging.Formatter(
            "[%(levelname)s] %(message)s"
        ))

    # Silencia libs barulhentas
    logging.getLogger("telethon").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("PIL").setLevel(logging.WARNING)

    # Configura root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    return logging.getLogger("mirrorclone.main")


logger = setup_logging()


def main():
    """Função principal — inicializa banco e executa o aplicativo."""
    logger.info("=" * 60)
    logger.info("  MirrorClone Telegram — Iniciando...")
    logger.info(f"  Python {sys.version}")
    logger.info("=" * 60)

    # ── Inicializa o banco de dados ───────────────────────────────
    logger.info("Inicializando banco de dados...")
    try:
        from core.db import get_db
        db = get_db()
        jobs = db.get_jobs()
        accounts = db.get_accounts()
        logger.info(
            f"Banco OK — {len(jobs)} job(s), {len(accounts)} conta(s)"
        )
    except Exception as e:
        logger.critical(f"Erro fatal ao inicializar banco: {e}", exc_info=True)
        print(f"\n❌ ERRO CRÍTICO ao inicializar banco: {e}")
        sys.exit(1)

    # ── Cria e exibe a janela principal ───────────────────────────
    logger.info("Iniciando interface gráfica...")
    try:
        import tkinter as tk
        from tkinter import messagebox
        from gui.app import App

        # Intercepta QUALQUER exceção em callbacks Tkinter
        def _tk_exception_handler(exc_type, exc_value, exc_tb):
            """Captura erros de callbacks Tkinter e loga + mostra ao usuário."""
            msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
            logger.error(f"Exceção em callback Tkinter:\n{msg}")
            try:
                messagebox.showerror(
                    "Erro Interno",
                    f"{exc_type.__name__}: {exc_value}\n\n"
                    f"Detalhes completos em: logs/mirrorclone.log"
                )
            except Exception:
                pass

        tk.Tk.report_callback_exception = lambda self, *args: _tk_exception_handler(*args)

        app = App()
        logger.info("Interface carregada. Iniciando event loop Tkinter...")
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
