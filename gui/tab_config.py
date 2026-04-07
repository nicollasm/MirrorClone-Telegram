"""
MirrorClone Telegram - Aba de Configurações de Job
====================================================
Interface para criar e gerenciar jobs de clonagem:
- Canal origem e destino
- Modo: histórico / live / ambos
- Batch size, delays, e limites de velocidade
- Filtros de data
- Configurações anti-ban por job

CORREÇÕES APLICADAS (v2):
  1. _save_job() usa db.create_job() / db.update_job() com parâmetros explícitos
  2. refresh_job_list() chamado APÓS commit (sem bloqueio de messagebox first)
  3. Feedback visual via label interno (sem messagebox que bloqueia refresh)
  4. _editing_job_id atualizado corretamente ao criar/editar
  5. refresh() chama refresh_job_list() e app.refresh_all_dropdowns()
  6. Todos os campos inicializam com valores padrão seguros
  7. Sem imports circulares — db importado localmente dentro dos métodos
"""

import customtkinter as ctk
from typing import Optional, Dict, Any

from gui.components import (
    GlassCard, LabeledInput, PrimaryButton, DangerButton,
    SectionDivider, Tooltip,
    COLORS, FONT_SUBTITLE, FONT_BODY, FONT_SMALL
)


class ConfigTab(ctk.CTkFrame):
    """
    Aba de configuração de jobs de clonagem.

    Layout: duas colunas
    - Esquerda: lista de jobs salvos (clicáveis)
    - Direita: formulário de edição do job selecionado
    """

    def __init__(self, parent, app, **kwargs):
        kwargs.setdefault("fg_color", COLORS["bg_primary"])
        super().__init__(parent, **kwargs)
        self.app = app
        self._editing_job_id: Optional[int] = None  # None = novo job
        self._build_ui()
        # Carrega lista de jobs após construir a UI
        self.after(100, self.refresh_job_list)

    # ==============================================================
    # CONSTRUÇÃO DA INTERFACE
    # ==============================================================

    def _build_ui(self):
        """Constrói a interface em duas colunas: lista de jobs + editor."""

        # Header com título e botão novo job
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 10))

        ctk.CTkLabel(
            header,
            text="⚙️ Configurações de Clonagem",
            font=("Inter", 20, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(side="left")

        PrimaryButton(
            header, text="➕ Novo Job",
            command=self._new_job,
            width=130,
        ).pack(side="right")

        # Barra de status (feedback inline — sem messagebox bloqueante)
        self._status_bar = ctk.CTkLabel(
            self,
            text="",
            font=FONT_SMALL,
            text_color=COLORS["accent_green"],
            anchor="w",
        )
        self._status_bar.pack(fill="x", padx=20, pady=(0, 4))

        # Layout de duas colunas
        main_frame = ctk.CTkFrame(self, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        # ── Coluna esquerda: lista de jobs ───────────────────────────
        left = ctk.CTkFrame(
            main_frame,
            fg_color=COLORS["bg_secondary"],
            corner_radius=12,
            border_width=1,
            border_color=COLORS["bg_border"],
            width=260,
        )
        left.pack(side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)

        ctk.CTkLabel(
            left, text="Jobs Salvos",
            font=("Inter", 13, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(anchor="w", padx=14, pady=(12, 4))

        ctk.CTkFrame(left, height=1, fg_color=COLORS["bg_border"]).pack(
            fill="x", padx=10, pady=(0, 6)
        )

        self._job_list_frame = ctk.CTkScrollableFrame(
            left,
            fg_color="transparent",
            scrollbar_button_color=COLORS["bg_tertiary"],
        )
        self._job_list_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        # ── Coluna direita: editor de job ────────────────────────────
        right = ctk.CTkScrollableFrame(
            main_frame,
            fg_color=COLORS["bg_primary"],
            scrollbar_button_color=COLORS["bg_tertiary"],
        )
        right.pack(side="left", fill="both", expand=True)
        self._right_panel = right

        self._build_editor(right)

    def _build_editor(self, parent):
        """Constrói o formulário de edição de job com todos os campos."""

        # ── Seção: Canais ────────────────────────────────────────────
        chan_card = GlassCard(parent, title="📡 Canais")
        chan_card.pack(fill="x", pady=(0, 10))

        ch_inner = ctk.CTkFrame(chan_card, fg_color="transparent")
        ch_inner.pack(fill="x", padx=16, pady=(0, 14))

        self._job_name = LabeledInput(
            ch_inner, "Nome do Job (opcional)",
            placeholder="Ex: Canal A → Canal B",
        )
        self._job_name.pack(fill="x", pady=(0, 8))

        self._source_input = LabeledInput(
            ch_inner, "📥 Canal Origem",
            placeholder="@username ou -100123456789",
            tooltip="Username (@canal) ou ID numérico do canal/grupo de origem",
        )
        self._source_input.pack(fill="x", pady=(0, 8))

        self._dest_input = LabeledInput(
            ch_inner, "📤 Canal Destino",
            placeholder="@username ou -100987654321",
            tooltip="Username ou ID do canal onde as mídias serão enviadas",
        )
        self._dest_input.pack(fill="x")

        # ── Seção: Modo de Operação ──────────────────────────────────
        mode_card = GlassCard(parent, title="🔄 Modo de Operação")
        mode_card.pack(fill="x", pady=(0, 10))

        mode_inner = ctk.CTkFrame(mode_card, fg_color="transparent")
        mode_inner.pack(fill="x", padx=16, pady=(0, 14))

        self._mode_var = ctk.StringVar(value="history")
        modes = [
            ("history", "📜 Histórico", "Clona mensagens antigas do canal"),
            ("live",    "📡 Live",      "Monitora novas mensagens em tempo real"),
            ("both",    "⚡ Ambos",     "Clona histórico E monitora novas mensagens"),
        ]

        mode_row = ctk.CTkFrame(mode_inner, fg_color="transparent")
        mode_row.pack(fill="x")

        for value, label, tip in modes:
            btn = ctk.CTkRadioButton(
                mode_row,
                text=label,
                variable=self._mode_var,
                value=value,
                font=FONT_BODY,
                text_color=COLORS["text_primary"],
                fg_color=COLORS["accent_blue"],
            )
            btn.pack(side="left", padx=(0, 20))
            Tooltip(btn, tip)

        # Filtros de Data (opcional)
        date_row = ctk.CTkFrame(mode_inner, fg_color="transparent")
        date_row.pack(fill="x", pady=(10, 0))

        self._date_from = LabeledInput(
            date_row, "Data Início (opcional)",
            placeholder="2024-01-01",
            tooltip="Formato: YYYY-MM-DD. Ignora mensagens antes desta data.",
            width=180,
        )
        self._date_from.pack(side="left", padx=(0, 12))

        self._date_to = LabeledInput(
            date_row, "Data Fim (opcional)",
            placeholder="2024-12-31",
            tooltip="Formato: YYYY-MM-DD. Ignora mensagens após esta data.",
            width=180,
        )
        self._date_to.pack(side="left")

        # ── Seção: Anti-Ban ──────────────────────────────────────────
        ban_card = GlassCard(parent, title="🛡️ Configurações Anti-Ban")
        ban_card.pack(fill="x", pady=(0, 10))

        ban_inner = ctk.CTkFrame(ban_card, fg_color="transparent")
        ban_inner.pack(fill="x", padx=16, pady=(0, 14))

        # Linha 1: Batch size + Delay base + Delay random
        row1 = ctk.CTkFrame(ban_inner, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 10))

        # --- Batch Size ---
        batch_frame = ctk.CTkFrame(row1, fg_color="transparent")
        batch_frame.pack(side="left", padx=(0, 20))

        ctk.CTkLabel(
            batch_frame, text="Batch Size",
            font=FONT_SMALL, text_color=COLORS["text_secondary"],
        ).pack(anchor="w")

        self._batch_size = ctk.CTkSlider(
            batch_frame, from_=50, to=1000, number_of_steps=19, width=180,
            progress_color=COLORS["accent_blue"],
            button_color=COLORS["accent_blue"],
        )
        self._batch_size.set(500)
        self._batch_size.pack()

        self._batch_size_label = ctk.CTkLabel(
            batch_frame, text="500 mídias por lote",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
        )
        self._batch_size_label.pack()
        self._batch_size.configure(
            command=lambda v: self._batch_size_label.configure(
                text=f"{int(v)} mídias por lote"
            )
        )
        Tooltip(self._batch_size, "Número de mídias enviadas antes de uma pausa longa")

        # --- Delay Base ---
        delay_frame = ctk.CTkFrame(row1, fg_color="transparent")
        delay_frame.pack(side="left", padx=(0, 20))

        ctk.CTkLabel(
            delay_frame, text="Delay Base (segundos)",
            font=FONT_SMALL, text_color=COLORS["text_secondary"],
        ).pack(anchor="w")

        self._delay_base = ctk.CTkSlider(
            delay_frame, from_=0.3, to=5.0, number_of_steps=47, width=180,
            progress_color=COLORS["accent_green"],
            button_color=COLORS["accent_green"],
        )
        self._delay_base.set(1.2)
        self._delay_base.pack()

        self._delay_base_label = ctk.CTkLabel(
            delay_frame, text="1.2s entre envios",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
        )
        self._delay_base_label.pack()
        self._delay_base.configure(
            command=lambda v: self._delay_base_label.configure(
                text=f"{v:.1f}s entre envios"
            )
        )

        # --- Delay Random ---
        rand_frame = ctk.CTkFrame(row1, fg_color="transparent")
        rand_frame.pack(side="left")

        ctk.CTkLabel(
            rand_frame, text="Variação Aleatória (±s)",
            font=FONT_SMALL, text_color=COLORS["text_secondary"],
        ).pack(anchor="w")

        self._delay_random = ctk.CTkSlider(
            rand_frame, from_=0.0, to=3.0, number_of_steps=30, width=180,
            progress_color=COLORS["accent_yellow"],
            button_color=COLORS["accent_yellow"],
        )
        self._delay_random.set(0.8)
        self._delay_random.pack()

        self._delay_random_label = ctk.CTkLabel(
            rand_frame, text="±0.8s de variação",
            font=FONT_SMALL, text_color=COLORS["text_muted"],
        )
        self._delay_random_label.pack()
        self._delay_random.configure(
            command=lambda v: self._delay_random_label.configure(
                text=f"±{v:.1f}s de variação"
            )
        )

        # Linha 2: Pausas + Rate Limit
        row2 = ctk.CTkFrame(ban_inner, fg_color="transparent")
        row2.pack(fill="x", pady=(0, 10))

        self._pause_min = LabeledInput(
            row2, "Pausa mín. entre batches (s)",
            placeholder="30",
            tooltip="Pausa mínima (segundos) após cada lote enviado",
            width=120,
        )
        self._pause_min.set("30")
        self._pause_min.pack(side="left", padx=(0, 12))

        self._pause_max = LabeledInput(
            row2, "Pausa máx. entre batches (s)",
            placeholder="90",
            tooltip="Pausa máxima (segundos) após cada lote enviado",
            width=120,
        )
        self._pause_max.set("90")
        self._pause_max.pack(side="left", padx=(0, 12))

        self._max_per_hour = LabeledInput(
            row2, "Limite de velocidade (mídias/hora)",
            placeholder="200",
            tooltip="Limite máximo de mídias enviadas por hora (0 = sem limite)",
            width=140,
        )
        self._max_per_hour.set("200")
        self._max_per_hour.pack(side="left")

        # Linha 3: Contas paralelas
        row3 = ctk.CTkFrame(ban_inner, fg_color="transparent")
        row3.pack(fill="x")

        ctk.CTkLabel(
            row3, text="Contas paralelas:",
            font=FONT_SMALL, text_color=COLORS["text_secondary"],
        ).pack(side="left", padx=(0, 8))

        self._max_parallel = ctk.CTkSegmentedButton(
            row3,
            values=["1", "2", "3", "5", "10"],
            font=FONT_BODY,
        )
        self._max_parallel.set("3")
        self._max_parallel.pack(side="left")
        Tooltip(self._max_parallel, "Número máximo de contas utilizadas simultaneamente")

        # ── Botões de ação ───────────────────────────────────────────
        btn_row = ctk.CTkFrame(parent, fg_color="transparent")
        btn_row.pack(fill="x", pady=(6, 0))

        PrimaryButton(
            btn_row, text="💾 Salvar Job",
            command=self._save_job,
            width=150,
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            btn_row, text="🧹 Limpar Formulário",
            command=self._clear_form,
            width=150,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            font=FONT_BODY,
        ).pack(side="left")

        DangerButton(
            btn_row, text="🗑 Excluir Job",
            command=self._delete_job,
            width=120,
        ).pack(side="right")

    # ==============================================================
    # LISTA DE JOBS (painel esquerdo)
    # ==============================================================

    def refresh_job_list(self):
        """
        Atualiza a lista de jobs no painel esquerdo.
        Chamado sempre após salvar, deletar ou ao entrar na aba.
        """
        # Limpa widgets existentes na lista
        for widget in self._job_list_frame.winfo_children():
            widget.destroy()

        try:
            from core.db import get_db
            jobs = get_db().get_jobs()
        except Exception as e:
            ctk.CTkLabel(
                self._job_list_frame,
                text=f"Erro ao carregar jobs:\n{e}",
                font=FONT_SMALL,
                text_color=COLORS["accent_red"],
                wraplength=220,
            ).pack(pady=20)
            return

        if not jobs:
            ctk.CTkLabel(
                self._job_list_frame,
                text="Nenhum job.\nClique em '+ Novo Job'.",
                font=FONT_SMALL,
                text_color=COLORS["text_muted"],
            ).pack(pady=20)
            return

        for job in jobs:
            self._add_job_item(job)

    def _add_job_item(self, job: Dict):
        """Adiciona um item de job na lista esquerda com highlight se selecionado."""
        is_active = job["id"] == self._editing_job_id

        item = ctk.CTkFrame(
            self._job_list_frame,
            fg_color=COLORS["accent_blue"] if is_active else COLORS["bg_tertiary"],
            corner_radius=8,
            cursor="hand2",
        )
        item.pack(fill="x", pady=3)

        ctk.CTkLabel(
            item,
            text=f"#{job['id']} {(job.get('name') or '')[:25]}",
            font=("Inter", 11, "bold"),
            text_color=COLORS["text_primary"] if is_active else COLORS["text_secondary"],
            anchor="w",
        ).pack(anchor="w", padx=10, pady=(6, 0))

        status_map = {
            "idle": "⏸", "running": "▶", "completed": "✔",
            "error": "✖", "paused": "⏸"
        }
        status_icon = status_map.get(job["status"], "?")
        ctk.CTkLabel(
            item,
            text=f"{status_icon} {job['status']} · {job['mode']}",
            font=FONT_SMALL,
            text_color=COLORS["text_muted"] if not is_active else COLORS["text_primary"],
        ).pack(anchor="w", padx=10, pady=(0, 6))

        # Bind de clique no item e nos filhos
        callback = lambda e, j=job: self._load_job(j)
        item.bind("<Button-1>", callback)
        for child in item.winfo_children():
            child.bind("<Button-1>", callback)

    def _load_job(self, job: Dict):
        """Carrega um job existente no formulário de edição."""
        self._editing_job_id = job["id"]

        # Preenche todos os campos com os valores do job
        self._job_name.set(job.get("name", "") or "")
        self._source_input.set(job.get("source_channel", "") or "")
        self._dest_input.set(job.get("dest_channel", "") or "")
        self._mode_var.set(job.get("mode", "history") or "history")
        self._date_from.set(job.get("filter_date_from") or "")
        self._date_to.set(job.get("filter_date_to") or "")

        # Sliders: garante que o valor está no range
        batch = max(50, min(1000, int(job.get("batch_size", 500))))
        self._batch_size.set(batch)
        self._batch_size_label.configure(text=f"{batch} mídias por lote")

        d_base = max(0.3, min(5.0, float(job.get("delay_base", 1.2))))
        self._delay_base.set(d_base)
        self._delay_base_label.configure(text=f"{d_base:.1f}s entre envios")

        d_rand = max(0.0, min(3.0, float(job.get("delay_random", 0.8))))
        self._delay_random.set(d_rand)
        self._delay_random_label.configure(text=f"±{d_rand:.1f}s de variação")

        self._pause_min.set(str(job.get("batch_pause_min", 30) or 30))
        self._pause_max.set(str(job.get("batch_pause_max", 90) or 90))
        self._max_per_hour.set(str(job.get("max_per_hour", 200) or 200))

        # Segmented button: garante valor válido
        max_p = str(job.get("max_parallel", 3) or 3)
        if max_p not in ["1", "2", "3", "5", "10"]:
            max_p = "3"
        self._max_parallel.set(max_p)

        # Refresh da lista para atualizar o highlight de seleção
        self.refresh_job_list()
        self._set_status(f"✏️ Editando Job #{job['id']}", COLORS["accent_blue"])

    # ==============================================================
    # AÇÕES DO FORMULÁRIO
    # ==============================================================

    def _new_job(self):
        """Limpa o formulário para criar um novo job."""
        self._editing_job_id = None
        self._clear_form()
        self.refresh_job_list()
        self._set_status("🆕 Novo job — preencha os campos e clique em Salvar.", COLORS["text_secondary"])

    def _clear_form(self):
        """Limpa todos os campos do formulário e reseta para valores padrão."""
        self._editing_job_id = None
        self._job_name.clear()
        self._source_input.clear()
        self._dest_input.clear()
        self._mode_var.set("history")
        self._date_from.clear()
        self._date_to.clear()
        self._batch_size.set(500)
        self._batch_size_label.configure(text="500 mídias por lote")
        self._delay_base.set(1.2)
        self._delay_base_label.configure(text="1.2s entre envios")
        self._delay_random.set(0.8)
        self._delay_random_label.configure(text="±0.8s de variação")
        self._pause_min.set("30")
        self._pause_max.set("90")
        self._max_per_hour.set("200")
        self._max_parallel.set("3")

    def _set_status(self, msg: str, color: str = COLORS["accent_green"]):
        """Atualiza a barra de status inline (não bloqueia a UI)."""
        self._status_bar.configure(text=msg, text_color=color)
        # Limpa a mensagem após 5 segundos
        self.after(5000, lambda: self._status_bar.configure(text=""))

    def _save_job(self):
        """
        Salva o job atual — cria novo ou atualiza existente.

        FLUXO CORRETO:
        1. Valida campos obrigatórios
        2. Coleta todos os valores
        3. Chama db.create_job() ou db.update_job()
        4. Atualiza _editing_job_id
        5. Chama refresh_job_list() IMEDIATAMENTE (sem messagebox antes)
        6. Chama app.refresh_all_dropdowns()
        7. Mostra mensagem de sucesso inline (não bloqueia)
        """
        source = self._source_input.get().strip()
        dest   = self._dest_input.get().strip()

        if not source:
            self._set_status("⚠️ Informe o canal de ORIGEM.", COLORS["accent_yellow"])
            return
        if not dest:
            self._set_status("⚠️ Informe o canal de DESTINO.", COLORS["accent_yellow"])
            return

        # Coleta e valida campos numéricos
        try:
            pause_min   = int(self._pause_min.get()   or "30")
            pause_max   = int(self._pause_max.get()   or "90")
            max_per_h   = int(self._max_per_hour.get() or "200")
            max_par     = int(self._max_parallel.get() or "3")
            batch_size  = int(self._batch_size.get())
            delay_base  = round(float(self._delay_base.get()),   2)
            delay_rand  = round(float(self._delay_random.get()), 2)
        except (ValueError, TypeError) as e:
            self._set_status(
                f"⚠️ Valores numéricos inválidos: {e}", COLORS["accent_red"]
            )
            return

        name      = self._job_name.get().strip() or f"{source} → {dest}"
        mode      = self._mode_var.get() or "history"
        date_from = self._date_from.get().strip() or None
        date_to   = self._date_to.get().strip()   or None

        try:
            from core.db import get_db
            db = get_db()

            if self._editing_job_id is not None:
                # ── ATUALIZAR job existente ──
                success = db.update_job(
                    job_id         = self._editing_job_id,
                    name           = name,
                    source_channel = source,
                    dest_channel   = dest,
                    mode           = mode,
                    batch_size     = batch_size,
                    delay_base     = delay_base,
                    delay_random   = delay_rand,
                    batch_pause_min= pause_min,
                    batch_pause_max= pause_max,
                    max_per_hour   = max_per_h,
                    max_parallel   = max_par,
                    filter_date_from=date_from,
                    filter_date_to  =date_to,
                )
                if success:
                    msg = f"✅ Job #{self._editing_job_id} atualizado!"
                else:
                    msg = f"⚠️ Job #{self._editing_job_id} não encontrado no banco."
            else:
                # ── CRIAR novo job ──
                job_id = db.create_job(
                    source_channel  = source,
                    dest_channel    = dest,
                    mode            = mode,
                    name            = name,
                    batch_size      = batch_size,
                    delay_base      = delay_base,
                    delay_random    = delay_rand,
                    batch_pause_min = pause_min,
                    batch_pause_max = pause_max,
                    max_parallel    = max_par,
                    max_per_hour    = max_per_h,
                    filter_date_from= date_from,
                    filter_date_to  = date_to,
                )
                self._editing_job_id = job_id
                msg = f"✅ Job #{job_id} criado com sucesso!"

        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            self._set_status(f"❌ Erro ao salvar: {e}", COLORS["accent_red"])
            # Também loga no console para debug
            import logging
            logging.getLogger(__name__).error(f"Erro ao salvar job:\n{tb}")
            return

        # Atualiza interface ANTES de mostrar mensagem para garantir refresh
        self.refresh_job_list()

        # Atualiza dropdowns em outras abas (dashboard, etc.)
        try:
            self.app.refresh_all_dropdowns()
        except Exception:
            pass

        # Mostra feedback inline (não bloqueia thread)
        self._set_status(msg, COLORS["accent_green"])

    def _delete_job(self):
        """Exclui o job em edição após confirmação."""
        if not self._editing_job_id:
            self._set_status("⚠️ Selecione um job para excluir.", COLORS["accent_yellow"])
            return

        from tkinter import messagebox
        if messagebox.askyesno(
            "Confirmar Exclusão",
            f"Excluir o Job #{self._editing_job_id} e todos seus logs?\n\n"
            f"Esta ação não pode ser desfeita."
        ):
            try:
                from core.db import get_db
                get_db().delete_job(self._editing_job_id)
                job_id = self._editing_job_id
                self._editing_job_id = None
                self._clear_form()
                self.refresh_job_list()
                try:
                    self.app.refresh_all_dropdowns()
                except Exception:
                    pass
                self._set_status(f"🗑️ Job #{job_id} excluído.", COLORS["accent_yellow"])
            except Exception as e:
                self._set_status(f"❌ Erro ao excluir: {e}", COLORS["accent_red"])
