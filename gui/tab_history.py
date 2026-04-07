"""
MirrorClone Telegram - Aba de Histórico de Clonagens
=====================================================
Exibe o histórico completo de todos os jobs executados,
com logs detalhados, estatísticas finais e opção de exportar.
"""

import customtkinter as ctk
from typing import Optional, Dict, List

from gui.components import (
    GlassCard, StatusBadge, LogPanel,
    COLORS, FONT_SUBTITLE, FONT_BODY, FONT_SMALL
)


class HistoryTab(ctk.CTkFrame):
    """Aba de histórico de todos os jobs de clonagem."""

    def __init__(self, parent, app, **kwargs):
        kwargs.setdefault("fg_color", COLORS["bg_primary"])
        super().__init__(parent, **kwargs)
        self.app = app
        self._selected_job_id: Optional[int] = None
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 10))

        ctk.CTkLabel(
            header,
            text="📋 Histórico de Clonagens",
            font=("Inter", 20, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(side="left")

        ctk.CTkButton(
            header, text="🔄 Atualizar",
            width=110, height=36,
            font=FONT_SMALL,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            command=self.refresh,
        ).pack(side="right")

        # Layout: lista à esquerda, detalhes à direita
        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        # Painel esquerdo: lista de jobs
        left = ctk.CTkFrame(
            main,
            fg_color=COLORS["bg_secondary"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["bg_border"],
            width=300,
        )
        left.pack(side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)

        ctk.CTkLabel(
            left, text="Todos os Jobs",
            font=("Inter", 13, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=14, pady=(12, 4))

        ctk.CTkFrame(left, height=1, fg_color=COLORS["bg_border"]).pack(
            fill="x", padx=10, pady=(0, 6)
        )

        self._job_list = ctk.CTkScrollableFrame(
            left,
            fg_color="transparent",
            scrollbar_button_color=COLORS["bg_tertiary"],
        )
        self._job_list.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        # Painel direito: detalhes do job selecionado
        right = ctk.CTkFrame(main, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)

        # Card de stats do job
        self._stats_card = GlassCard(right, title="📊 Estatísticas do Job")
        self._stats_card.pack(fill="x", pady=(0, 10))

        self._stats_inner = ctk.CTkFrame(self._stats_card, fg_color="transparent")
        self._stats_inner.pack(fill="x", padx=16, pady=(0, 14))

        stats_labels = [
            ("Status", "idle"), ("Enviados", "0"), ("Encontradas", "0"),
            ("Ignoradas", "0"), ("Erros", "0"), ("Iniciado em", "—"),
            ("Concluído", "—"),
        ]
        self._stat_values: Dict[str, ctk.CTkLabel] = {}
        col = 0
        for label, default in stats_labels:
            frame = ctk.CTkFrame(self._stats_inner, fg_color="transparent")
            frame.grid(row=0, column=col, padx=14, pady=6, sticky="w")

            ctk.CTkLabel(
                frame, text=label,
                font=FONT_SMALL,
                text_color=COLORS["text_secondary"],
            ).pack(anchor="w")

            val_lbl = ctk.CTkLabel(
                frame, text=default,
                font=("Inter", 14, "bold"),
                text_color=COLORS["text_primary"],
            )
            val_lbl.pack(anchor="w")
            self._stat_values[label] = val_lbl
            col += 1

        # Log do job selecionado
        self._log_panel = LogPanel(right)
        self._log_panel.pack(fill="both", expand=True)

        # Botões de ação para o job selecionado
        action_row = ctk.CTkFrame(right, fg_color="transparent")
        action_row.pack(fill="x", pady=(8, 0))

        ctk.CTkButton(
            action_row, text="📤 Exportar Log",
            width=130, height=36,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            font=FONT_SMALL,
            command=self._export_log,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            action_row, text="🗑 Excluir Job",
            width=120, height=36,
            fg_color=COLORS["accent_red"],
            hover_color="#C0392B",
            font=FONT_SMALL,
            command=self._delete_selected,
        ).pack(side="left")

    def refresh(self):
        """Atualiza a lista de jobs."""
        from core.db import get_db
        jobs = get_db().get_jobs()

        for widget in self._job_list.winfo_children():
            widget.destroy()

        if not jobs:
            ctk.CTkLabel(
                self._job_list,
                text="Nenhum job ainda.\nCrie um na aba Configurações.",
                font=FONT_SMALL,
                text_color=COLORS["text_muted"],
            ).pack(pady=20)
            return

        for job in jobs:
            self._add_job_item(job)

    def _add_job_item(self, job: Dict):
        """Adiciona um item de job à lista."""
        is_selected = job["id"] == self._selected_job_id

        item = ctk.CTkFrame(
            self._job_list,
            fg_color=COLORS["accent_blue"] + "33" if is_selected else COLORS["bg_tertiary"],
            corner_radius=8,
            border_width=1,
            border_color=COLORS["accent_blue"] if is_selected else COLORS["bg_border"],
            cursor="hand2",
        )
        item.pack(fill="x", pady=3)

        top_row = ctk.CTkFrame(item, fg_color="transparent")
        top_row.pack(fill="x", padx=10, pady=(6, 0))

        ctk.CTkLabel(
            top_row,
            text=f"#{job['id']} {(job['name'] or '')[:28]}",
            font=("Inter", 11, "bold"),
            text_color=COLORS["text_primary"],
            anchor="w",
        ).pack(side="left")

        StatusBadge(top_row, status=job["status"]).pack(side="right")

        ctk.CTkLabel(
            item,
            text=f"{job['source_channel'][:20]} → {job['dest_channel'][:20]}",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(anchor="w", padx=10, pady=(0, 2))

        progress_text = (
            f"📤 {job['total_sent']} · 🔍 {job['total_found']} · "
            f"⏱ {(job['started_at'] or '—')[:16]}"
        )
        ctk.CTkLabel(
            item,
            text=progress_text,
            font=FONT_SMALL,
            text_color=COLORS["text_muted"],
        ).pack(anchor="w", padx=10, pady=(0, 6))

        item.bind("<Button-1>", lambda e, j=job: self._select_job(j))
        for child in item.winfo_children():
            child.bind("<Button-1>", lambda e, j=job: self._select_job(j))
            for grandchild in child.winfo_children():
                grandchild.bind("<Button-1>", lambda e, j=job: self._select_job(j))

    def _select_job(self, job: Dict):
        """Seleciona um job e carrega seus detalhes."""
        self._selected_job_id = job["id"]
        self.refresh()
        self._load_job_details(job)

    def _load_job_details(self, job: Dict):
        """Carrega estatísticas e logs do job selecionado."""
        # Atualiza stat cards
        updates = {
            "Status": job["status"],
            "Enviados": str(job["total_sent"]),
            "Encontradas": str(job["total_found"]),
            "Ignoradas": str(job["total_skipped"]),
            "Erros": str(job["error_count"]),
            "Iniciado em": (job.get("started_at") or "—")[:16],
            "Concluído": (job.get("completed_at") or "—")[:16],
        }
        for label, value in updates.items():
            if label in self._stat_values:
                self._stat_values[label].configure(text=value)

        # Carrega logs
        from core.db import get_db
        logs = get_db().get_logs(job["id"], limit=500)

        self._log_panel.clear()
        for log in reversed(logs):  # Mais antigos primeiro
            self._log_panel.append(
                f"[{(log['created_at'] or '')[:19]}] {log['message']}",
                level=log.get("level", "INFO"),
            )

    def _export_log(self):
        """Exporta o log do job selecionado para um arquivo .txt."""
        if not self._selected_job_id:
            self.app.show_error("Selecione um job primeiro.")
            return

        from tkinter import filedialog
        from core.db import get_db
        import datetime

        filepath = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Texto", "*.txt"), ("Todos", "*.*")],
            initialfile=f"mirrorclone_log_job{self._selected_job_id}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
        )
        if not filepath:
            return

        logs = get_db().get_logs(self._selected_job_id, limit=99999)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"MirrorClone Telegram - Log do Job #{self._selected_job_id}\n")
            f.write("=" * 60 + "\n\n")
            for log in reversed(logs):
                f.write(
                    f"[{log['created_at']}] [{log['level']}] {log['message']}\n"
                )

        self.app.show_info(f"Log exportado para:\n{filepath}")

    def _delete_selected(self):
        """Exclui o job selecionado."""
        if not self._selected_job_id:
            return

        from tkinter import messagebox
        if messagebox.askyesno(
            "Confirmar Exclusão",
            f"Excluir o Job #{self._selected_job_id} e todos seus logs permanentemente?"
        ):
            from core.db import get_db
            get_db().delete_job(self._selected_job_id)
            self._selected_job_id = None
            self._log_panel.clear()
            self.refresh()
            self.app.refresh_all_dropdowns()
