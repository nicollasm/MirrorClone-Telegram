"""
MirrorClone Telegram - Janela Principal da Aplicação
====================================================
Orquestra todas as abas, gerencia o event loop asyncio
em uma thread separada e fornece a bridge GUI ↔ asyncio.

Arquitetura:
- Thread principal (Tkinter): GUI + renderização
- Thread secundária (asyncio): operações Telegram assíncronas
- Comunicação via queue.Queue e widget.after()

CORREÇÕES APLICADAS (v2):
- refresh_all_dropdowns() atualiza Dashboard + Config + History
- show_info() / show_error() thread-safe via call_in_gui_thread
- Navegação entre abas chama refresh correto em cada aba
"""

import asyncio
import threading
import queue
import logging
from typing import Optional, Dict, Any, Callable

import customtkinter as ctk
from tkinter import messagebox

from gui.components import configure_theme, COLORS, FONT_SMALL
from gui.tab_dashboard import DashboardTab
from gui.tab_accounts import AccountsTab
from gui.tab_config import ConfigTab
from gui.tab_history import HistoryTab
from gui.tab_advanced import AdvancedTab
from config.settings import APP_NAME, APP_VERSION, WINDOW_SIZE

logger = logging.getLogger(__name__)


class App(ctk.CTk):
    """
    Janela principal do MirrorClone Telegram.

    Responsabilidades:
    - Inicializar e organizar todas as abas
    - Gerenciar o event loop asyncio em thread separada
    - Servir como bridge entre GUI (Tkinter) e core (asyncio)
    - Propagar updates de progresso para o dashboard
    """

    def __init__(self):
        super().__init__()

        configure_theme()

        # Configuração da janela principal
        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry(WINDOW_SIZE)
        self.minsize(1100, 700)
        self.configure(fg_color=COLORS["bg_primary"])

        # Configura ícone se disponível
        try:
            from pathlib import Path
            icon_path = Path(__file__).parent.parent / "assets" / "icon.ico"
            if icon_path.exists():
                self.iconbitmap(str(icon_path))
        except Exception:
            pass

        # Fila de tarefas para callbacks GUI (thread-safe)
        self._task_queue: queue.Queue = queue.Queue()

        # Inicia event loop asyncio em thread separada (daemon)
        self._loop = asyncio.new_event_loop()
        self._async_thread = threading.Thread(
            target=self._run_async_loop,
            daemon=True,
            name="AsyncioThread"
        )
        self._async_thread.start()

        # Constrói a interface gráfica
        self._build_ui()

        # Inicia polling da fila de callbacks GUI
        self._poll_gui_queue()

        # Atualiza dropdowns após inicialização completa
        self.after(800, self.refresh_all_dropdowns)

        # Protocolo de fechamento da janela
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ==============================================================
    # CONSTRUÇÃO DA INTERFACE
    # ==============================================================

    def _build_ui(self):
        """Constrói a barra lateral de navegação e as abas de conteúdo."""

        # Container principal
        main = ctk.CTkFrame(self, fg_color=COLORS["bg_primary"])
        main.pack(fill="both", expand=True)

        # ── Sidebar de navegação ──────────────────────────────────────
        sidebar = ctk.CTkFrame(
            main,
            width=210,
            fg_color=COLORS["bg_secondary"],
            corner_radius=0,
        )
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        # Logo / Branding
        brand = ctk.CTkFrame(sidebar, fg_color="transparent", height=80)
        brand.pack(fill="x", pady=(0, 10))
        brand.pack_propagate(False)

        ctk.CTkLabel(
            brand, text="⚡",
            font=("Segoe UI Emoji", 32),
            text_color=COLORS["accent_blue"],
        ).pack(side="left", padx=(16, 6), pady=20)

        name_frame = ctk.CTkFrame(brand, fg_color="transparent")
        name_frame.pack(side="left", pady=20)

        ctk.CTkLabel(
            name_frame, text="MirrorClone",
            font=("Inter", 14, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(anchor="w")

        ctk.CTkLabel(
            name_frame, text="Telegram",
            font=("Inter", 11),
            text_color=COLORS["accent_blue"],
        ).pack(anchor="w")

        # Divisória visual
        ctk.CTkFrame(sidebar, height=1, fg_color=COLORS["bg_border"]).pack(
            fill="x", padx=12
        )

        # Botões de navegação da sidebar
        self._nav_buttons: Dict[str, ctk.CTkButton] = {}
        self._current_tab = "dashboard"

        nav_items = [
            ("dashboard", "📊", "Dashboard"),
            ("accounts",  "👤", "Contas"),
            ("config",    "⚙️",  "Configurações"),
            ("history",   "📋", "Histórico"),
            ("advanced",  "🔧", "Avançado"),
        ]

        nav_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav_frame.pack(fill="x", pady=12)

        for key, icon, label in nav_items:
            btn = ctk.CTkButton(
                nav_frame,
                text=f"  {icon}  {label}",
                height=42,
                anchor="w",
                font=("Inter", 13),
                fg_color=COLORS["accent_blue"] if key == "dashboard" else "transparent",
                hover_color=COLORS["bg_hover"],
                text_color=COLORS["text_primary"],
                corner_radius=8,
                command=lambda k=key: self._navigate(k),
            )
            btn.pack(fill="x", padx=8, pady=2)
            self._nav_buttons[key] = btn

        # Versão na parte inferior da sidebar
        ctk.CTkLabel(
            sidebar,
            text=f"v{APP_VERSION}",
            font=FONT_SMALL,
            text_color=COLORS["text_muted"],
        ).pack(side="bottom", pady=12)

        # ── Área de conteúdo (abas) ───────────────────────────────────
        content = ctk.CTkFrame(main, fg_color=COLORS["bg_primary"])
        content.pack(side="left", fill="both", expand=True)

        # Cria todas as abas (apenas dashboard visível inicialmente)
        self.tab_dashboard = DashboardTab(content, app=self)
        self.tab_accounts  = AccountsTab(content, app=self)
        self.tab_config    = ConfigTab(content, app=self)
        self.tab_history   = HistoryTab(content, app=self)
        self.tab_advanced  = AdvancedTab(content, app=self)

        self._tab_frames = {
            "dashboard": self.tab_dashboard,
            "accounts":  self.tab_accounts,
            "config":    self.tab_config,
            "history":   self.tab_history,
            "advanced":  self.tab_advanced,
        }

        # Exibe apenas o dashboard inicialmente
        for frame in self._tab_frames.values():
            frame.place_forget()
        self.tab_dashboard.place(relx=0, rely=0, relwidth=1, relheight=1)

    def _navigate(self, tab_key: str):
        """Navega para uma aba específica com refresh automático."""
        if tab_key == self._current_tab:
            return

        # Esconde todas as abas
        for frame in self._tab_frames.values():
            frame.place_forget()

        # Mostra a aba selecionada
        self._tab_frames[tab_key].place(relx=0, rely=0, relwidth=1, relheight=1)

        # Atualiza estilo dos botões de navegação
        for key, btn in self._nav_buttons.items():
            btn.configure(
                fg_color=COLORS["accent_blue"] if key == tab_key else "transparent"
            )

        self._current_tab = tab_key

        # Refresh automático ao entrar em certas abas
        if tab_key == "history":
            self.tab_history.refresh()
        elif tab_key == "accounts":
            self.tab_accounts.refresh()
        elif tab_key == "config":
            self.tab_config.refresh_job_list()
        elif tab_key == "dashboard":
            self.refresh_all_dropdowns()

    # ==============================================================
    # BRIDGE GUI ↔ ASYNCIO
    # ==============================================================

    def _run_async_loop(self):
        """Executa o event loop asyncio na thread secundária."""
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def run_async(self, coro):
        """
        Agenda uma corrotina para execução no event loop asyncio.
        Thread-safe: pode ser chamado da thread GUI.
        """
        asyncio.run_coroutine_threadsafe(coro, self._loop)

    def _poll_gui_queue(self):
        """
        Verifica periodicamente a fila de callbacks da GUI.
        Chamado a cada 50ms pela thread principal (Tkinter).
        Processa todos os callbacks pendentes de uma vez.
        """
        try:
            while True:
                callback = self._task_queue.get_nowait()
                try:
                    callback()
                except Exception as e:
                    logger.error(f"Erro em callback GUI: {e}")
        except queue.Empty:
            pass
        finally:
            self.after(50, self._poll_gui_queue)

    def call_in_gui_thread(self, callback: Callable):
        """
        Enfileira um callback para execução na thread GUI.
        Seguro para chamar da thread asyncio.
        """
        self._task_queue.put(callback)

    # ==============================================================
    # CLONAGEM
    # ==============================================================

    def start_cloning(self, job_id: int, account_id: int):
        """Inicia o job de clonagem no event loop asyncio."""
        async def _start():
            from core.cloner import get_cloner_engine
            engine = get_cloner_engine()

            def log_cb(msg: str, level: str):
                self.call_in_gui_thread(
                    lambda m=msg, l=level: self.tab_dashboard.add_log(m, l)
                )

            def progress_cb(stats: Dict[str, Any]):
                self.call_in_gui_thread(
                    lambda s=stats: self.tab_dashboard.update_stats(s)
                )

            success = await engine.start_job(
                job_id=job_id,
                account_id=account_id,
                log_callback=log_cb,
                progress_callback=progress_cb,
            )
            if not success:
                self.call_in_gui_thread(
                    lambda: self.show_error(
                        "Não foi possível iniciar o job.\n"
                        "Verifique se a conta está online e o job existe."
                    )
                )
                self.call_in_gui_thread(
                    lambda: self.tab_dashboard._on_stop_click()
                )

        self.run_async(_start())

    def stop_cloning(self, job_id: int):
        """Para o job de clonagem."""
        async def _stop():
            from core.cloner import get_cloner_engine
            engine = get_cloner_engine()
            await engine.stop_job(job_id)

        self.run_async(_stop())

    # ==============================================================
    # CALLBACKS ENTRE MÓDULOS
    # ==============================================================

    def on_account_added(self):
        """Chamado quando uma nova conta é adicionada com sucesso."""
        self.call_in_gui_thread(self.refresh_all_dropdowns)
        self.call_in_gui_thread(self.tab_accounts.refresh)

    def refresh_all_dropdowns(self):
        """
        Atualiza TODOS os dropdowns e listas em toda a aplicação.

        CORRIGIDO: agora atualiza também ConfigTab e HistoryTab,
        não apenas o Dashboard.
        """
        try:
            self.tab_dashboard.refresh_jobs()
        except Exception as e:
            logger.debug(f"refresh_jobs: {e}")

        try:
            self.tab_dashboard.refresh_accounts()
        except Exception as e:
            logger.debug(f"refresh_accounts: {e}")

        # Atualiza lista de jobs na aba de configuração
        try:
            self.tab_config.refresh_job_list()
        except Exception as e:
            logger.debug(f"tab_config.refresh_job_list: {e}")

        # Atualiza histórico (lista de jobs com status atualizado)
        try:
            self.tab_history.refresh()
        except Exception as e:
            logger.debug(f"tab_history.refresh: {e}")

    # ==============================================================
    # NOTIFICAÇÕES
    # ==============================================================

    def show_error(self, message: str):
        """Exibe um diálogo de erro (thread-safe via after)."""
        self.after(0, lambda: messagebox.showerror("Erro", message, parent=self))

    def show_info(self, message: str):
        """Exibe um diálogo informativo (thread-safe via after)."""
        self.after(0, lambda: messagebox.showinfo("Sucesso", message, parent=self))

    def show_warning(self, message: str):
        """Exibe um diálogo de aviso (thread-safe via after)."""
        self.after(0, lambda: messagebox.showwarning("Aviso", message, parent=self))

    # ==============================================================
    # FECHAMENTO
    # ==============================================================

    def _on_close(self):
        """Encerra a aplicação com limpeza de resources assíncronos."""
        async def _cleanup():
            try:
                from core.cloner import get_cloner_engine
                await get_cloner_engine().stop_all()
            except Exception:
                pass

            try:
                from core.account_manager import get_account_manager
                await get_account_manager().disconnect_all()
            except Exception:
                pass

            # Para o loop asyncio
            self._loop.stop()

        self.run_async(_cleanup())

        # Aguarda um segundo para a limpeza e fecha forçado
        self.after(1000, self._force_close)

    def _force_close(self):
        """Fecha a janela após a limpeza."""
        try:
            self.destroy()
        except Exception:
            import sys
            sys.exit(0)
