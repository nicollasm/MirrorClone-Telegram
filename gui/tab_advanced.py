"""
MirrorClone Telegram - Aba de Configurações Avançadas
=====================================================
Configurações globais do sistema:
- API Telegram padrão (API_ID / API_HASH)
- Tema visual
- Política de retry
- Configurações de logging
- Sobre o app
"""

import customtkinter as ctk
from typing import Optional

from gui.components import (
    GlassCard, LabeledInput, PrimaryButton,
    Tooltip, COLORS, FONT_SUBTITLE, FONT_BODY, FONT_SMALL
)
from config.settings import APP_NAME, APP_VERSION


class AdvancedTab(ctk.CTkFrame):
    """Aba de configurações avançadas e informações do sistema."""

    def __init__(self, parent, app, **kwargs):
        kwargs.setdefault("fg_color", COLORS["bg_primary"])
        super().__init__(parent, **kwargs)
        self.app = app
        self._build_ui()
        self._load_settings()

    def _build_ui(self):
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 10))

        ctk.CTkLabel(
            header,
            text="🔧 Configurações Avançadas",
            font=("Inter", 20, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(side="left")

        # Scrollable container
        scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=COLORS["bg_primary"],
            scrollbar_button_color=COLORS["bg_tertiary"],
        )
        scroll.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        # -- API Telegram Global --
        api_card = GlassCard(scroll, title="🔑 API Telegram Padrão")
        api_card.pack(fill="x", pady=(0, 10))

        api_inner = ctk.CTkFrame(api_card, fg_color="transparent")
        api_inner.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkLabel(
            api_inner,
            text=(
                "Valores padrão usados ao adicionar novas contas. "
                "Obtenha em https://my.telegram.org/apps"
            ),
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
            wraplength=700,
        ).pack(anchor="w", pady=(0, 8))

        row = ctk.CTkFrame(api_inner, fg_color="transparent")
        row.pack(fill="x")

        self._api_id = LabeledInput(
            row, "API ID",
            placeholder="12345678",
            tooltip="Obtido em my.telegram.org/apps",
            width=160,
        )
        self._api_id.pack(side="left", padx=(0, 12))

        self._api_hash = LabeledInput(
            row, "API Hash",
            placeholder="abcdef1234567890abcdef1234567890",
            tooltip="Obtido em my.telegram.org/apps",
        )
        self._api_hash.pack(side="left", fill="x", expand=True)

        PrimaryButton(
            api_inner, text="💾 Salvar API",
            command=self._save_api,
            width=130,
        ).pack(anchor="w", pady=(10, 0))

        # -- Anti-Ban Global --
        ban_card = GlassCard(scroll, title="🛡️ Política Anti-Ban Global")
        ban_card.pack(fill="x", pady=(0, 10))

        ban_inner = ctk.CTkFrame(ban_card, fg_color="transparent")
        ban_inner.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkLabel(
            ban_inner,
            text="Estas configurações se aplicam como padrão para novos jobs.",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", pady=(0, 10))

        r1 = ctk.CTkFrame(ban_inner, fg_color="transparent")
        r1.pack(fill="x", pady=(0, 8))

        self._max_retries = LabeledInput(
            r1, "Máximo de Tentativas por Mídia",
            placeholder="5",
            tooltip="Quantas vezes tentar reenviar uma mídia que falhou",
            width=160,
        )
        self._max_retries.pack(side="left", padx=(0, 12))

        self._flood_extra = LabeledInput(
            r1, "FloodWait Extra (segundos)",
            placeholder="10",
            tooltip="Segundos adicionais de espera após um FloodWait do Telegram",
            width=180,
        )
        self._flood_extra.pack(side="left")

        r2 = ctk.CTkFrame(ban_inner, fg_color="transparent")
        r2.pack(fill="x")

        ctk.CTkLabel(
            r2, text="Modo Stealth:",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 8))

        self._stealth_mode = ctk.CTkSwitch(
            r2, text="Ativo (delays extra, simula comportamento humano)",
            font=FONT_SMALL,
            text_color=COLORS["text_primary"],
        )
        self._stealth_mode.pack(side="left")
        Tooltip(
            self._stealth_mode,
            "No modo Stealth, delays são aumentados em até 50% aleatoriamente "
            "para simular comportamento humano e reduzir detecção automática."
        )

        PrimaryButton(
            ban_inner, text="💾 Salvar",
            command=self._save_advanced,
            width=130,
        ).pack(anchor="w", pady=(10, 0))

        # -- Logging --
        log_card = GlassCard(scroll, title="📋 Configurações de Log")
        log_card.pack(fill="x", pady=(0, 10))

        log_inner = ctk.CTkFrame(log_card, fg_color="transparent")
        log_inner.pack(fill="x", padx=16, pady=(0, 14))

        log_row = ctk.CTkFrame(log_inner, fg_color="transparent")
        log_row.pack(fill="x")

        ctk.CTkLabel(
            log_row, text="Nível de Log:",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 8))

        self._log_level = ctk.CTkSegmentedButton(
            log_row,
            values=["DEBUG", "INFO", "WARNING", "ERROR"],
            font=FONT_BODY,
        )
        self._log_level.set("INFO")
        self._log_level.pack(side="left")
        Tooltip(
            self._log_level,
            "DEBUG mostra tudo (mais verboso). ERROR mostra apenas falhas críticas."
        )

        ctk.CTkLabel(
            log_inner,
            text="Máximo de linhas no log da interface:",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", pady=(10, 2))

        self._max_log_lines = ctk.CTkSlider(
            log_inner, from_=100, to=5000, number_of_steps=49,
            width=300,
            progress_color=COLORS["accent_blue"],
        )
        self._max_log_lines.set(2000)
        self._max_log_lines.pack(anchor="w")

        PrimaryButton(
            log_inner, text="💾 Salvar",
            command=self._save_log_settings,
            width=130,
        ).pack(anchor="w", pady=(10, 0))

        # -- Sobre --
        about_card = GlassCard(scroll, title="ℹ️ Sobre o MirrorClone Telegram")
        about_card.pack(fill="x", pady=(0, 10))

        about_inner = ctk.CTkFrame(about_card, fg_color="transparent")
        about_inner.pack(fill="x", padx=16, pady=(0, 16))

        logo_label = ctk.CTkLabel(
            about_inner,
            text="⚡",
            font=("Segoe UI Emoji", 48),
            text_color=COLORS["accent_blue"],
        )
        logo_label.pack(pady=(10, 4))

        ctk.CTkLabel(
            about_inner,
            text=APP_NAME,
            font=("Inter", 22, "bold"),
            text_color=COLORS["text_primary"],
        ).pack()

        ctk.CTkLabel(
            about_inner,
            text=f"Versão {APP_VERSION}",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack()

        ctk.CTkLabel(
            about_inner,
            text=(
                "Clonador profissional de canais Telegram\n"
                "Construído com Python 3.12, Telethon e CustomTkinter\n\n"
                "⚠️ Use com responsabilidade. Respeite os Termos de Serviço do Telegram."
            ),
            font=FONT_BODY,
            text_color=COLORS["text_secondary"],
            justify="center",
        ).pack(pady=10)

        # Botão abrir docs
        ctk.CTkButton(
            about_inner,
            text="📖 Abrir README",
            width=150, height=36,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            font=FONT_BODY,
            command=self._open_readme,
        ).pack()

    def _load_settings(self):
        """Carrega configurações salvas no banco."""
        from core.db import get_db
        db = get_db()

        api_id = db.get_setting("api_id", "")
        api_hash = db.get_setting("api_hash", "")

        if api_id:
            self._api_id.set(api_id)
        if api_hash:
            self._api_hash.set(api_hash)

        self._max_retries.set(db.get_setting("max_retries", "5"))
        self._flood_extra.set(db.get_setting("flood_extra", "10"))

        if db.get_setting("stealth_mode", "0") == "1":
            self._stealth_mode.select()

    def _save_api(self):
        """Salva as credenciais da API Telegram."""
        api_id = self._api_id.get().strip()
        api_hash = self._api_hash.get().strip()

        if not api_id or not api_hash:
            self.app.show_error("Preencha o API ID e API Hash.")
            return

        from core.db import get_db
        db = get_db()
        db.set_setting("api_id", api_id)
        db.set_setting("api_hash", api_hash)
        self.app.show_info("✅ Credenciais de API salvas!")

    def _save_advanced(self):
        """Salva configurações de anti-ban."""
        from core.db import get_db
        db = get_db()
        db.set_setting("max_retries", self._max_retries.get() or "5")
        db.set_setting("flood_extra", self._flood_extra.get() or "10")
        db.set_setting("stealth_mode", "1" if self._stealth_mode.get() else "0")
        self.app.show_info("✅ Configurações anti-ban salvas!")

    def _save_log_settings(self):
        """Salva configurações de log."""
        from core.db import get_db
        db = get_db()
        db.set_setting("log_level", self._log_level.get())
        db.set_setting("max_log_lines", str(int(self._max_log_lines.get())))
        self.app.show_info("✅ Configurações de log salvas!")

    def _open_readme(self):
        """Abre o README no editor padrão."""
        import subprocess
        import sys
        from pathlib import Path
        readme = Path(__file__).parent.parent / "README.md"
        try:
            if sys.platform == "linux":
                subprocess.Popen(["xdg-open", str(readme)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(readme)])
            else:
                subprocess.Popen(["start", str(readme)], shell=True)
        except Exception as e:
            self.app.show_error(f"Não foi possível abrir o README: {e}")
