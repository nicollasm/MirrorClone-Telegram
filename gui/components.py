"""
MirrorClone Telegram - Componentes GUI Reutilizáveis
=====================================================
Widgets personalizados com design premium:
- Cards com gradiente e sombra
- Badges de status coloridos
- Tooltips informativos
- Log panel com Rich colorido
- Stat cards para o dashboard
"""

import tkinter as tk
import customtkinter as ctk
from typing import Optional, Callable


# ================================================================
# PALETA DE CORES (design system)
# ================================================================
COLORS = {
    # Backgrounds
    "bg_primary": "#0D1117",        # Fundo principal (quase preto)
    "bg_secondary": "#161B22",      # Cards e painéis
    "bg_tertiary": "#21262D",       # Inputs e elementos internos
    "bg_hover": "#30363D",          # Hover states
    "bg_border": "#30363D",         # Bordas sutis

    # Accent
    "accent_blue": "#2F81F7",       # Azul primário (botões CTA)
    "accent_blue_hover": "#1F6FEB",
    "accent_green": "#3FB950",      # Sucesso
    "accent_red": "#F85149",        # Erro/ban
    "accent_yellow": "#D29922",     # Aviso
    "accent_purple": "#8B949E",     # Neutro/info

    # Texto
    "text_primary": "#E6EDF3",      # Texto principal
    "text_secondary": "#8B949E",    # Texto secundário
    "text_muted": "#484F58",        # Texto muito sutil

    # Status
    "status_online": "#3FB950",
    "status_offline": "#8B949E",
    "status_banned": "#F85149",
    "status_error": "#D29922",

    # Gradientes (usados via Canvas ou PIL)
    "grad_start": "#1A1F2C",
    "grad_end": "#0D1117",
}

# Fontes
FONT_TITLE = ("Inter", 22, "bold")
FONT_SUBTITLE = ("Inter", 14, "bold")
FONT_BODY = ("Inter", 12)
FONT_SMALL = ("Inter", 10)
FONT_MONO = ("JetBrains Mono", 11)
FONT_STAT = ("Inter", 28, "bold")


def configure_theme():
    """Aplica o tema global ao CustomTkinter."""
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")


class GlassCard(ctk.CTkFrame):
    """
    Card com visual glassmorphism — fundo levemente translúcido,
    borda sutil e cantos arredondados.
    """

    def __init__(self, parent, title: str = None, **kwargs):
        kwargs.setdefault("fg_color", COLORS["bg_secondary"])
        kwargs.setdefault("corner_radius", 12)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", COLORS["bg_border"])
        super().__init__(parent, **kwargs)

        if title:
            self._title_label = ctk.CTkLabel(
                self,
                text=title,
                font=FONT_SUBTITLE,
                text_color=COLORS["text_primary"],
                anchor="w",
            )
            self._title_label.pack(anchor="w", padx=16, pady=(14, 4))

            # Linha divisória
            sep = ctk.CTkFrame(
                self,
                height=1,
                fg_color=COLORS["bg_border"],
            )
            sep.pack(fill="x", padx=12, pady=(0, 8))


class StatCard(ctk.CTkFrame):
    """
    Card de estatística com valor grande e label descritivo.
    Usado no Dashboard.
    """

    def __init__(
        self,
        parent,
        label: str,
        value: str = "0",
        icon: str = "",
        color: str = COLORS["accent_blue"],
        **kwargs
    ):
        kwargs.setdefault("fg_color", COLORS["bg_secondary"])
        kwargs.setdefault("corner_radius", 12)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", COLORS["bg_border"])
        super().__init__(parent, **kwargs)

        self.configure(width=160, height=100)

        # Ícone + Label
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=14, pady=(12, 0))

        if icon:
            ctk.CTkLabel(
                header_frame, text=icon,
                font=("Segoe UI Emoji", 14),
                text_color=color,
            ).pack(side="left", padx=(0, 4))

        ctk.CTkLabel(
            header_frame, text=label,
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(side="left")

        # Valor
        self._value_label = ctk.CTkLabel(
            self, text=value,
            font=FONT_STAT,
            text_color=color,
        )
        self._value_label.pack(anchor="w", padx=14, pady=(2, 12))

    def set_value(self, value: str):
        """Atualiza o valor exibido no card."""
        self._value_label.configure(text=str(value))


class StatusBadge(ctk.CTkLabel):
    """
    Badge colorido para exibir status de conta/job.
    """
    STATUS_COLORS = {
        "online":  (COLORS["accent_green"], "● Online"),
        "offline": (COLORS["text_secondary"], "○ Offline"),
        "banned":  (COLORS["accent_red"], "✖ Banido"),
        "error":   (COLORS["accent_yellow"], "⚠ Erro"),
        "running": (COLORS["accent_blue"], "▶ Rodando"),
        "paused":  (COLORS["accent_yellow"], "⏸ Pausado"),
        "completed": (COLORS["accent_green"], "✔ Concluído"),
        "idle":    (COLORS["text_muted"], "— Aguardando"),
    }

    def __init__(self, parent, status: str = "offline", **kwargs):
        color, text = self.STATUS_COLORS.get(
            status, (COLORS["text_secondary"], status)
        )
        kwargs.setdefault("font", FONT_SMALL)
        kwargs.setdefault("fg_color", COLORS["bg_tertiary"])
        kwargs.setdefault("corner_radius", 6)
        kwargs.setdefault("padx", 8)
        kwargs.setdefault("pady", 3)
        super().__init__(parent, text=text, text_color=color, **kwargs)
        self._current_status = status

    def set_status(self, status: str):
        """Atualiza o status exibido."""
        if status == self._current_status:
            return
        color, text = self.STATUS_COLORS.get(
            status, (COLORS["text_secondary"], status)
        )
        self.configure(text=text, text_color=color)
        self._current_status = status


class Tooltip:
    """Tooltip simples que aparece ao passar o mouse sobre um widget."""

    def __init__(self, widget: tk.Widget, text: str, delay: int = 600):
        self.widget = widget
        self.text = text
        self.delay = delay
        self._tip_window: Optional[tk.Toplevel] = None
        self._job_id: Optional[str] = None

        # Alguns widgets CTk (ex: CTkSegmentedButton) não implementam .bind()
        try:
            widget.bind("<Enter>", self._schedule_show)
            widget.bind("<Leave>", self._hide)
            widget.bind("<ButtonPress>", self._hide)
        except NotImplementedError:
            pass  # Widget não suporta eventos de mouse — tooltip ignorado

    def _schedule_show(self, event=None):
        self._job_id = self.widget.after(self.delay, self._show)

    def _show(self, event=None):
        if self._tip_window:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4

        self._tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        tw.configure(bg=COLORS["bg_tertiary"])

        label = tk.Label(
            tw, text=self.text,
            background=COLORS["bg_tertiary"],
            foreground=COLORS["text_primary"],
            font=("Inter", 10),
            relief="flat",
            padx=8, pady=4,
            wraplength=280,
        )
        label.pack()

    def _hide(self, event=None):
        if self._job_id:
            self.widget.after_cancel(self._job_id)
            self._job_id = None
        if self._tip_window:
            self._tip_window.destroy()
            self._tip_window = None


class LogPanel(ctk.CTkFrame):
    """
    Painel de log em tempo real com cores por nível.
    Suporta múltiplos níveis: INFO, SUCCESS, WARNING, ERROR.
    """

    LOG_COLORS = {
        "INFO":    COLORS["text_primary"],
        "SUCCESS": COLORS["accent_green"],
        "WARNING": COLORS["accent_yellow"],
        "ERROR":   COLORS["accent_red"],
        "DEBUG":   COLORS["text_secondary"],
    }

    def __init__(self, parent, max_lines: int = 2000, **kwargs):
        kwargs.setdefault("fg_color", COLORS["bg_secondary"])
        kwargs.setdefault("corner_radius", 12)
        super().__init__(parent, **kwargs)

        self.max_lines = max_lines
        self._line_count = 0

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(10, 4))

        ctk.CTkLabel(
            header, text="📋 Log em Tempo Real",
            font=FONT_SUBTITLE,
            text_color=COLORS["text_primary"],
        ).pack(side="left")

        # Botão limpar
        ctk.CTkButton(
            header, text="🗑 Limpar",
            width=80, height=26,
            font=FONT_SMALL,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["bg_hover"],
            command=self.clear,
        ).pack(side="right")

        # Área de texto
        self._text = ctk.CTkTextbox(
            self,
            font=FONT_MONO,
            fg_color=COLORS["bg_primary"],
            text_color=COLORS["text_primary"],
            corner_radius=8,
            wrap="word",
            state="disabled",
        )
        self._text.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Configura tags de cor
        self._text._textbox.configure(
            background=COLORS["bg_primary"],
            selectbackground=COLORS["accent_blue"],
        )
        for level, color in self.LOG_COLORS.items():
            self._text._textbox.tag_configure(level, foreground=color)

    def append(self, message: str, level: str = "INFO"):
        """Adiciona uma linha de log com a cor apropriada."""
        import datetime
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        full_msg = f"[{timestamp}] {message}\n"

        self._text.configure(state="normal")

        # Limita o número de linhas
        if self._line_count >= self.max_lines:
            # Remove as primeiras 100 linhas
            self._text._textbox.delete("1.0", "101.0")
            self._line_count -= 100

        # Insere com tag de cor
        self._text._textbox.insert("end", full_msg, level)
        self._line_count += 1
        self._text.configure(state="disabled")

        # Auto-scroll para o fim
        self._text._textbox.see("end")

    def clear(self):
        """Limpa o log."""
        self._text.configure(state="normal")
        self._text.delete("0.0", "end")
        self._text.configure(state="disabled")
        self._line_count = 0


class LabeledInput(ctk.CTkFrame):
    """Input com label acima e tooltip opcional."""

    def __init__(
        self,
        parent,
        label: str,
        placeholder: str = "",
        tooltip: str = None,
        password: bool = False,
        **kwargs
    ):
        super().__init__(parent, fg_color="transparent")

        ctk.CTkLabel(
            self, text=label,
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
            anchor="w",
        ).pack(anchor="w", pady=(0, 2))

        self.entry = ctk.CTkEntry(
            self,
            placeholder_text=placeholder,
            show="•" if password else "",
            fg_color=COLORS["bg_tertiary"],
            border_color=COLORS["bg_border"],
            border_width=1,
            height=36,
            font=FONT_BODY,
            **kwargs
        )
        self.entry.pack(fill="x")

        if tooltip:
            Tooltip(self.entry, tooltip)

    def get(self) -> str:
        return self.entry.get()

    def set(self, value: str):
        self.entry.delete(0, "end")
        self.entry.insert(0, str(value))

    def clear(self):
        self.entry.delete(0, "end")


class PrimaryButton(ctk.CTkButton):
    """Botão primário com visual accent azul."""

    def __init__(self, parent, text: str, command=None, **kwargs):
        kwargs.setdefault("height", 40)
        kwargs.setdefault("font", ("Inter", 13, "bold"))
        kwargs.setdefault("fg_color", COLORS["accent_blue"])
        kwargs.setdefault("hover_color", COLORS["accent_blue_hover"])
        kwargs.setdefault("corner_radius", 8)
        kwargs.setdefault("text_color", "white")
        super().__init__(parent, text=text, command=command, **kwargs)


class DangerButton(ctk.CTkButton):
    """Botão de ação destrutiva/stop em vermelho."""

    def __init__(self, parent, text: str, command=None, **kwargs):
        kwargs.setdefault("height", 40)
        kwargs.setdefault("font", ("Inter", 13, "bold"))
        kwargs.setdefault("fg_color", COLORS["accent_red"])
        kwargs.setdefault("hover_color", "#C0392B")
        kwargs.setdefault("corner_radius", 8)
        kwargs.setdefault("text_color", "white")
        super().__init__(parent, text=text, command=command, **kwargs)


class SectionDivider(ctk.CTkFrame):
    """Linha divisória horizontal com label opcional."""

    def __init__(self, parent, text: str = None, **kwargs):
        super().__init__(parent, fg_color="transparent", height=24, **kwargs)
        self.pack_propagate(False)

        if text:
            line1 = ctk.CTkFrame(self, height=1, fg_color=COLORS["bg_border"])
            line1.pack(side="left", fill="x", expand=True, pady=12)

            ctk.CTkLabel(
                self, text=f"  {text}  ",
                font=FONT_SMALL,
                text_color=COLORS["text_muted"],
            ).pack(side="left")

            line2 = ctk.CTkFrame(self, height=1, fg_color=COLORS["bg_border"])
            line2.pack(side="left", fill="x", expand=True, pady=12)
        else:
            ctk.CTkFrame(
                self, height=1, fg_color=COLORS["bg_border"]
            ).pack(fill="x", pady=12)
