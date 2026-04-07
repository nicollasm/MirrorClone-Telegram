"""
MirrorClone Telegram - Aba Dashboard
======================================
Exibe estatísticas em tempo real da clonagem ativa:
- Total processado, enviados, ignorados
- Velocidade (mídias/hora)
- ETA estimado
- Score de risco anti-ban
- Barra de progresso animada
- Log em tempo real

CORREÇÕES (v2):
- refresh_jobs() e refresh_accounts() com tratamento de erro robusto
- Parsing de job_id e account_id mais tolerante a variações de formato
"""

import time
import asyncio
import threading
from typing import Optional, Dict, Any

import customtkinter as ctk

from gui.components import (
    GlassCard, StatCard, LogPanel, PrimaryButton, DangerButton,
    StatusBadge, COLORS, FONT_TITLE, FONT_SUBTITLE, FONT_BODY, FONT_SMALL,
    FONT_STAT
)


class DashboardTab(ctk.CTkFrame):
    """
    Aba principal com visão geral e controles da clonagem ativa.
    """

    def __init__(self, parent, app, **kwargs):
        kwargs.setdefault("fg_color", COLORS["bg_primary"])
        super().__init__(parent, **kwargs)
        self.app = app
        self._job_id: Optional[int] = None
        self._is_running: bool = False
        self._stats: Dict[str, Any] = {}

        # Mapeamento de jobs: "label exibida" → job_id
        self._job_id_map: Dict[str, int] = {}
        # Mapeamento de contas: "label exibida" → account_id
        self._account_id_map: Dict[str, int] = {}

        self._build_ui()

    def _build_ui(self):
        """Constrói toda a interface do dashboard."""

        # ── Cabeçalho ────────────────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 10))

        title_frame = ctk.CTkFrame(header, fg_color="transparent")
        title_frame.pack(side="left")

        ctk.CTkLabel(
            title_frame,
            text="⚡ MirrorClone Telegram",
            font=FONT_TITLE,
            text_color=COLORS["text_primary"],
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_frame,
            text="Clonador profissional de canais Telegram",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w")

        self._status_badge = StatusBadge(header, status="idle")
        self._status_badge.pack(side="right", padx=(0, 10))

        # ── Cards de Estatísticas ─────────────────────────────────────
        stats_frame = ctk.CTkFrame(self, fg_color="transparent")
        stats_frame.pack(fill="x", padx=20, pady=(0, 10))

        self._stat_sent = StatCard(
            stats_frame, "Enviados", "0",
            icon="📤", color=COLORS["accent_green"]
        )
        self._stat_sent.pack(side="left", padx=(0, 8), expand=True, fill="x")

        self._stat_found = StatCard(
            stats_frame, "Encontradas", "0",
            icon="🔍", color=COLORS["accent_blue"]
        )
        self._stat_found.pack(side="left", padx=(0, 8), expand=True, fill="x")

        self._stat_skipped = StatCard(
            stats_frame, "Ignoradas", "0",
            icon="⏭", color=COLORS["text_secondary"]
        )
        self._stat_skipped.pack(side="left", padx=(0, 8), expand=True, fill="x")

        self._stat_speed = StatCard(
            stats_frame, "Velocidade", "0/h",
            icon="🚀", color=COLORS["accent_purple"]
        )
        self._stat_speed.pack(side="left", padx=(0, 8), expand=True, fill="x")

        self._stat_errors = StatCard(
            stats_frame, "Erros", "0",
            icon="⚠", color=COLORS["accent_yellow"]
        )
        self._stat_errors.pack(side="left", padx=(0, 8), expand=True, fill="x")

        self._stat_risk = StatCard(
            stats_frame, "Risco Ban", "0%",
            icon="🛡", color=COLORS["accent_red"]
        )
        self._stat_risk.pack(side="left", expand=True, fill="x")

        # ── Controles de Clonagem ─────────────────────────────────────
        ctrl_card = GlassCard(self, title="🎯 Clonagem Ativa")
        ctrl_card.pack(fill="x", padx=20, pady=(0, 10))

        inner = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=(0, 14))

        # Linha de seletores e botões
        ctrl_row = ctk.CTkFrame(inner, fg_color="transparent")
        ctrl_row.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            ctrl_row, text="Job:",
            font=FONT_SMALL, text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 6))

        self._job_selector = ctk.CTkComboBox(
            ctrl_row,
            values=["Nenhum job configurado"],
            width=280,
            font=FONT_BODY,
            fg_color=COLORS["bg_tertiary"],
            border_color=COLORS["bg_border"],
            button_color=COLORS["accent_blue"],
            dropdown_fg_color=COLORS["bg_secondary"],
            command=self._on_job_selected,
        )
        self._job_selector.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(
            ctrl_row, text="Conta:",
            font=FONT_SMALL, text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 6))

        self._account_selector = ctk.CTkComboBox(
            ctrl_row,
            values=["Nenhuma conta"],
            width=220,
            font=FONT_BODY,
            fg_color=COLORS["bg_tertiary"],
            border_color=COLORS["bg_border"],
            button_color=COLORS["accent_blue"],
            dropdown_fg_color=COLORS["bg_secondary"],
        )
        self._account_selector.pack(side="left", padx=(0, 16))

        self._btn_start = PrimaryButton(
            ctrl_row, text="▶  Iniciar Clonagem",
            command=self._on_start_click,
            width=160,
        )
        self._btn_start.pack(side="left", padx=(0, 8))

        self._btn_stop = DangerButton(
            ctrl_row, text="⏹  Parar",
            command=self._on_stop_click,
            width=100,
            state="disabled",
        )
        self._btn_stop.pack(side="left")

        # Barra de progresso + ETA
        progress_row = ctk.CTkFrame(inner, fg_color="transparent")
        progress_row.pack(fill="x", pady=(4, 0))

        ctk.CTkLabel(
            progress_row, text="Progresso:",
            font=FONT_SMALL, text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 8))

        self._progress_bar = ctk.CTkProgressBar(
            progress_row,
            height=10,
            corner_radius=5,
            progress_color=COLORS["accent_blue"],
            fg_color=COLORS["bg_tertiary"],
        )
        self._progress_bar.pack(side="left", fill="x", expand=True)
        self._progress_bar.set(0)

        self._eta_label = ctk.CTkLabel(
            progress_row, text="ETA: --",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
        )
        self._eta_label.pack(side="right", padx=(8, 0))

        # ── Log Panel ─────────────────────────────────────────────────
        self._log_panel = LogPanel(self)
        self._log_panel.pack(fill="both", expand=True, padx=20, pady=(0, 16))

    # ==============================================================
    # EVENT HANDLERS
    # ==============================================================

    def _on_job_selected(self, value: str):
        """Ao selecionar um job no dropdown."""
        pass  # Lógica no start_click via mapa

    def _on_start_click(self):
        """Inicia a clonagem pelo job e conta selecionados."""
        job_label = self._job_selector.get()
        acc_label = self._account_selector.get()

        # Obtém job_id do mapa
        job_id = self._job_id_map.get(job_label)
        if not job_id:
            # Tentativa de parse legacy "#{id} ..."
            try:
                job_id = int(job_label.split("#")[1].split(" ")[0])
            except (IndexError, ValueError):
                self.app.show_error("Selecione um job válido antes de iniciar.")
                return

        # Obtém account_id do mapa
        account_id = self._account_id_map.get(acc_label)
        if not account_id:
            try:
                account_id = int(acc_label.split("[")[1].split("]")[0])
            except (IndexError, ValueError):
                self.app.show_error("Selecione uma conta válida antes de iniciar.")
                return

        self._job_id = job_id
        self._is_running = True
        self._btn_start.configure(state="disabled")
        self._btn_stop.configure(state="normal")
        self._status_badge.set_status("running")
        self._progress_bar.configure(progress_color=COLORS["accent_green"])

        self.add_log(f"⚡ Iniciando Job #{job_id}...", "INFO")

        # Delega para a app principal (roda no event loop asyncio)
        self.app.start_cloning(job_id, account_id)

    def _on_stop_click(self):
        """Para a clonagem atual."""
        if self._job_id and self._is_running:
            self.app.stop_cloning(self._job_id)
        self._is_running = False
        self._btn_start.configure(state="normal")
        self._btn_stop.configure(state="disabled")
        self._status_badge.set_status("paused")
        self.add_log("⏸ Clonagem pausada pelo usuário.", "WARNING")

    # ==============================================================
    # ATUALIZAÇÃO DE DADOS
    # ==============================================================

    def update_stats(self, stats: Dict[str, Any]):
        """Atualiza todos os cards de estatísticas (chamado pelo engine)."""
        self._stats = stats
        self._stat_sent.set_value(str(stats.get("total_sent", 0)))
        self._stat_found.set_value(str(stats.get("total_found", 0)))
        self._stat_skipped.set_value(str(stats.get("total_skipped", 0)))
        self._stat_errors.set_value(str(stats.get("error_count", 0)))

        speed = stats.get("speed", 0)
        self._stat_speed.set_value(f"{speed:.0f}/h")

        risk = stats.get("risk_score", 0)
        self._stat_risk.set_value(f"{risk}%")

        if risk >= 70:
            self._stat_risk.configure(fg_color=COLORS["accent_red"])
        elif risk >= 40:
            self._stat_risk.configure(fg_color=COLORS["accent_yellow"])
        else:
            self._stat_risk.configure(fg_color=COLORS["bg_secondary"])

        # ETA estimado
        sent  = stats.get("total_sent", 0)
        found = stats.get("total_found", 0)
        if found > 0 and sent > 0 and speed > 0:
            remaining = found - sent
            hours = remaining / speed
            if hours < 1:
                eta_str = f"ETA: ~{hours * 60:.0f} min"
            else:
                eta_str = f"ETA: ~{hours:.1f}h"
            self._eta_label.configure(text=eta_str)

            progress = min(sent / found, 1.0) if found > 0 else 0
            self._progress_bar.set(progress)

    def add_log(self, message: str, level: str = "INFO"):
        """Adiciona mensagem ao log panel."""
        self._log_panel.append(message, level)

    def refresh_jobs(self):
        """
        Atualiza a lista de jobs no dropdown do Dashboard.
        Usa mapa de label → job_id para parsing robusto.
        """
        try:
            from core.db import get_db
            jobs = get_db().get_jobs()
        except Exception as e:
            self._job_selector.configure(values=["Erro ao carregar jobs"])
            self._job_selector.set("Erro ao carregar jobs")
            self._job_id_map = {}
            return

        if jobs:
            self._job_id_map = {}
            values = []
            for j in jobs:
                label = f"#{j['id']} {j.get('name', '')} [{j.get('status', 'idle')}]"
                values.append(label)
                self._job_id_map[label] = j["id"]

            self._job_selector.configure(values=values)
            self._job_selector.set(values[0])
        else:
            self._job_selector.configure(values=["Nenhum job configurado"])
            self._job_selector.set("Nenhum job configurado")
            self._job_id_map = {}

    def refresh_accounts(self):
        """
        Atualiza a lista de contas no dropdown do Dashboard.
        Usa mapa de label → account_id para parsing robusto.
        """
        try:
            from core.db import get_db
            accounts = get_db().get_accounts()
        except Exception as e:
            self._account_selector.configure(values=["Erro ao carregar contas"])
            self._account_selector.set("Erro ao carregar contas")
            self._account_id_map = {}
            return

        if accounts:
            self._account_id_map = {}
            values = []
            for a in accounts:
                label = f"{a['phone']} [{a['id']}] ({a.get('status', 'offline')})"
                values.append(label)
                self._account_id_map[label] = a["id"]

            self._account_selector.configure(values=values)
            self._account_selector.set(values[0])
        else:
            self._account_selector.configure(values=["Nenhuma conta"])
            self._account_selector.set("Nenhuma conta")
            self._account_id_map = {}

    def on_clone_completed(self):
        """Chamado quando a clonagem é concluída com sucesso."""
        self._is_running = False
        self._btn_start.configure(state="normal")
        self._btn_stop.configure(state="disabled")
        self._status_badge.set_status("completed")
        self._progress_bar.set(1.0)
        self.add_log("🎉 Clonagem concluída!", "SUCCESS")
