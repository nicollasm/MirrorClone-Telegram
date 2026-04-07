"""
MirrorClone Telegram - Modo DEBUG
===================================
Versão instrumentada do main.py com logging verboso para
capturar exatamente onde o save/load de jobs falha.

Uso: python main_debug.py
"""

import sys
import logging
import logging.handlers
import traceback
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# ── Logging ultra-verbose ──────────────────────────────────────────
def setup_debug_logging():
    log_dir = PROJECT_ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "mirrorclone_debug.log"

    # Console: mostra TUDO
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.DEBUG)
    console.setFormatter(logging.Formatter(
        "[%(levelname)s][%(name)s] %(message)s"
    ))

    # Arquivo: também tudo
    file_h = logging.handlers.RotatingFileHandler(
        log_file, maxBytes=10*1024*1024, backupCount=3, encoding="utf-8"
    )
    file_h.setLevel(logging.DEBUG)
    file_h.setFormatter(logging.Formatter(
        "[%(asctime)s][%(levelname)s][%(name)s] %(message)s"
    ))

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(console)
    root.addHandler(file_h)

    # Silencia libs barulhentas
    logging.getLogger("telethon").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("PIL").setLevel(logging.WARNING)

    return logging.getLogger("DEBUG_MAIN")


logger = setup_debug_logging()


def main():
    logger.info("=" * 60)
    logger.info("MirrorClone DEBUG MODE iniciando...")
    logger.info(f"Python {sys.version}")
    logger.info(f"CWD: {PROJECT_ROOT}")
    logger.info("=" * 60)

    # 1. Inicializa banco
    logger.info("[BANCO] Inicializando...")
    try:
        from core.db import get_db
        db = get_db()
        jobs_iniciais = db.get_jobs()
        logger.info(f"[BANCO] OK — {len(jobs_iniciais)} jobs no banco")
    except Exception as e:
        logger.critical(f"[BANCO] ERRO FATAL: {e}", exc_info=True)
        return

    # 2. Monkey-patch ConfigTab._save_job para debug
    logger.info("[PATCH] Aplicando debug patches na GUI...")

    def patch_config_tab():
        """Substitui métodos críticos com versões instrumentadas."""
        import gui.tab_config as tc

        original_save = tc.ConfigTab._save_job
        original_refresh = tc.ConfigTab.refresh_job_list

        def debug_save_job(self):
            logger.info("[CONFIG]._save_job() CHAMADO")
            logger.info(f"  source = {self._source_input.get()!r}")
            logger.info(f"  dest   = {self._dest_input.get()!r}")
            logger.info(f"  name   = {self._job_name.get()!r}")
            logger.info(f"  mode   = {self._mode_var.get()!r}")
            logger.info(f"  _editing_job_id = {self._editing_job_id}")
            try:
                original_save(self)
                logger.info("[CONFIG]._save_job() CONCLUIDO SEM ERRO")
                from core.db import get_db
                jobs = get_db().get_jobs()
                logger.info(f"[BANCO] Jobs após save: {[f'#{j[\"id\"]} {j[\"name\"]}' for j in jobs]}")
            except Exception as e:
                logger.error(f"[CONFIG]._save_job() ERRO: {e}", exc_info=True)
                raise

        def debug_refresh_job_list(self):
            logger.info("[CONFIG].refresh_job_list() CHAMADO")
            try:
                original_refresh(self)
                logger.info("[CONFIG].refresh_job_list() OK")
            except Exception as e:
                logger.error(f"[CONFIG].refresh_job_list() ERRO: {e}", exc_info=True)
                raise

        tc.ConfigTab._save_job = debug_save_job
        tc.ConfigTab.refresh_job_list = debug_refresh_job_list
        logger.info("[PATCH] ConfigTab instrumentado com sucesso")

    # 3. Inicia GUI
    logger.info("[GUI] Carregando interface...")
    try:
        import tkinter as tk
        from tkinter import messagebox
        from gui.app import App

        # Aplica patches ANTES de criar a App
        patch_config_tab()

        def _tk_exception_handler(exc_type, exc_value, exc_tb):
            msg = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
            logger.error(f"[TK EXCEPTION]\n{msg}")
            try:
                messagebox.showerror(
                    "Erro Interno",
                    f"{exc_type.__name__}: {exc_value}\n\n"
                    f"Detalhes: logs/mirrorclone_debug.log"
                )
            except Exception:
                pass

        tk.Tk.report_callback_exception = lambda self, *args: _tk_exception_handler(*args)

        app = App()
        logger.info("[GUI] Interface carregada. Entrando no mainloop...")
        app.mainloop()

    except KeyboardInterrupt:
        logger.info("[GUI] Encerrado pelo usuário (Ctrl+C).")
    except Exception as e:
        logger.critical(f"[GUI] ERRO FATAL: {e}", exc_info=True)
        raise
    finally:
        logger.info("[MAIN] Encerrado.")


if __name__ == "__main__":
    main()
