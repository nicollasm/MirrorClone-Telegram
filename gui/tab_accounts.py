"""
MirrorClone Telegram - Aba Gerenciar Contas
============================================
Interface para adicionar, autenticar e gerenciar
múltiplas contas Telegram com suporte completo a:
- Login em múltiplas etapas (tel → SMS → 2FA)
- Configuração de proxy SOCKS5 / MTProxy por conta
- Status em tempo real de cada conta
- Remoção segura de contas
"""

import asyncio
import threading
from typing import Optional, List, Dict

import customtkinter as ctk

from gui.components import (
    GlassCard, StatusBadge, LabeledInput, PrimaryButton, DangerButton,
    Tooltip, COLORS, FONT_TITLE, FONT_SUBTITLE, FONT_BODY, FONT_SMALL
)


class AddAccountDialog(ctk.CTkToplevel):
    """
    Janela modal para adicionar uma nova conta Telegram.
    Fluxo: telefone → código SMS → (senha 2FA se necessário).
    """

    def __init__(self, parent, app, **kwargs):
        super().__init__(parent, **kwargs)
        self.app = app
        self.title("Adicionar Conta Telegram")
        self.geometry("480x640")
        self.resizable(False, False)
        self.configure(fg_color=COLORS["bg_primary"])

        # Torna modal
        self.transient(parent)
        self.grab_set()

        self._phone_hash: Optional[str] = None
        self._code_future: Optional[asyncio.Future] = None
        self._2fa_future: Optional[asyncio.Future] = None

        self._build_ui()
        self._current_step = "phone"  # phone | code | 2fa

    def _build_ui(self):
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=24, pady=(20, 0))

        ctk.CTkLabel(
            header,
            text="➕ Adicionar Conta",
            font=("Inter", 18, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(anchor="w")

        ctk.CTkLabel(
            header,
            text="Faça login com sua conta Telegram em até 3 etapas",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", pady=(2, 0))

        # Indicador de etapas
        steps_frame = ctk.CTkFrame(self, fg_color="transparent")
        steps_frame.pack(fill="x", padx=24, pady=16)

        self._step_labels = []
        steps = ["① Telefone", "② Código SMS", "③ Senha 2FA"]
        for i, step in enumerate(steps):
            lbl = ctk.CTkLabel(
                steps_frame, text=step,
                font=FONT_SMALL,
                text_color=COLORS["accent_blue"] if i == 0 else COLORS["text_muted"],
            )
            lbl.pack(side="left", padx=(0, 16))
            self._step_labels.append(lbl)

        # Card principal
        card = GlassCard(self)
        card.pack(fill="both", expand=True, padx=24, pady=(0, 16))

        content = ctk.CTkFrame(card, fg_color="transparent")
        content.pack(fill="both", expand=True, padx=16, pady=16)

        # Campos de API
        api_frame = ctk.CTkFrame(content, fg_color=COLORS["bg_tertiary"], corner_radius=8)
        api_frame.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            api_frame, text="🔑 Credenciais da API Telegram",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(anchor="w", padx=12, pady=(8, 4))

        row1 = ctk.CTkFrame(api_frame, fg_color="transparent")
        row1.pack(fill="x", padx=12, pady=(0, 4))

        self._api_id_input = LabeledInput(
            row1, "API ID",
            placeholder="12345678",
            tooltip="Obtido em my.telegram.org/apps",
            width=140,
        )
        self._api_id_input.pack(side="left", padx=(0, 10))

        self._api_hash_input = LabeledInput(
            row1, "API Hash",
            placeholder="abcdef1234567890...",
            tooltip="Obtido em my.telegram.org/apps",
        )
        self._api_hash_input.pack(side="left", fill="x", expand=True)

        # Preenche com config global se disponível
        from core.db import get_db
        db = get_db()
        saved_id = db.get_setting("api_id", "")
        saved_hash = db.get_setting("api_hash", "")
        if saved_id:
            self._api_id_input.set(saved_id)
        if saved_hash:
            self._api_hash_input.set(saved_hash)

        # Campos de telefone
        self._phone_input = LabeledInput(
            content, "📱 Número de Telefone",
            placeholder="+5511999999999",
            tooltip="Com código do país. Ex: +5511999999999",
        )
        self._phone_input.pack(fill="x", pady=(0, 10))

        # Proxy (opcional)
        proxy_frame = ctk.CTkFrame(content, fg_color=COLORS["bg_tertiary"], corner_radius=8)
        proxy_frame.pack(fill="x", pady=(0, 14))

        proxy_header = ctk.CTkFrame(proxy_frame, fg_color="transparent")
        proxy_header.pack(fill="x", padx=12, pady=(8, 0))

        ctk.CTkLabel(
            proxy_header, text="🌐 Proxy (Opcional)",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
        ).pack(side="left")

        self._proxy_toggle = ctk.CTkSwitch(
            proxy_header, text="",
            width=36, height=18,
            command=self._toggle_proxy,
        )
        self._proxy_toggle.pack(side="right")

        self._proxy_fields = ctk.CTkFrame(proxy_frame, fg_color="transparent")
        # Campos ocultos por padrão

        proxy_row = ctk.CTkFrame(self._proxy_fields, fg_color="transparent")
        proxy_row.pack(fill="x", padx=12, pady=(4, 0))

        self._proxy_type = ctk.CTkSegmentedButton(
            proxy_row,
            values=["socks5", "mtproxy"],
            font=FONT_SMALL,
        )
        self._proxy_type.set("socks5")
        self._proxy_type.pack(side="left", padx=(0, 10))

        proxy_inputs = ctk.CTkFrame(self._proxy_fields, fg_color="transparent")
        proxy_inputs.pack(fill="x", padx=12, pady=(4, 8))

        self._proxy_host = LabeledInput(proxy_inputs, "Host", placeholder="proxy.example.com")
        self._proxy_host.pack(side="left", padx=(0, 8), fill="x", expand=True)

        self._proxy_port = LabeledInput(proxy_inputs, "Porta", placeholder="1080", width=80)
        self._proxy_port.pack(side="left", padx=(0, 8))

        self._proxy_pass = LabeledInput(proxy_inputs, "Senha/Secret", placeholder="opcional", password=True, width=120)
        self._proxy_pass.pack(side="left")

        # Campos de código e 2FA (ocultos inicialmente)
        self._code_frame = ctk.CTkFrame(content, fg_color="transparent")
        self._code_input = LabeledInput(
            self._code_frame, "📨 Código SMS recebido",
            placeholder="12345",
            tooltip="O código de 5 dígitos que chegou no seu Telegram",
        )
        self._code_input.pack(fill="x")

        self._2fa_frame = ctk.CTkFrame(content, fg_color="transparent")
        self._2fa_input = LabeledInput(
            self._2fa_frame, "🔐 Senha de Verificação em Dois Fatores",
            placeholder="Sua senha 2FA",
            tooltip="A senha que você configurou na verificação em dois passos",
            password=True,
        )
        self._2fa_input.pack(fill="x")

        # Mensagem de status
        self._status_label = ctk.CTkLabel(
            content, text="",
            font=FONT_SMALL,
            text_color=COLORS["accent_blue"],
            wraplength=400,
        )
        self._status_label.pack(pady=(0, 8))

        # Botão de ação
        self._action_btn = PrimaryButton(
            content, text="📱 Enviar Código SMS",
            command=self._on_action_click,
        )
        self._action_btn.pack(fill="x")
        Tooltip(self._action_btn, "Clique para receber o código de verificação no Telegram")

    def _toggle_proxy(self):
        """Mostra/oculta campos de proxy."""
        if self._proxy_toggle.get():
            self._proxy_fields.pack(fill="x")
        else:
            self._proxy_fields.pack_forget()

    def _set_step(self, step: str):
        """Avança para a etapa indicada e atualiza a UI."""
        self._current_step = step
        # Atualiza indicadores de etapas
        step_map = {"phone": 0, "code": 1, "2fa": 2}
        active = step_map.get(step, 0)
        for i, lbl in enumerate(self._step_labels):
            lbl.configure(
                text_color=COLORS["accent_blue"] if i <= active else COLORS["text_muted"]
            )

    def _set_status(self, msg: str, color: str = COLORS["accent_blue"]):
        """Atualiza a mensagem de status."""
        self._status_label.configure(text=msg, text_color=color)
        self.update()

    def _on_action_click(self):
        """Ação principal — muda dependendo da etapa atual."""
        if self._current_step == "phone":
            self._do_send_code()
        elif self._current_step == "code":
            self._do_verify_code()
        elif self._current_step == "2fa":
            self._do_verify_2fa()

    def _do_send_code(self):
        """Envia o código SMS para o número informado."""
        phone = self._phone_input.get().strip()
        api_id_str = self._api_id_input.get().strip()
        api_hash = self._api_hash_input.get().strip()

        if not phone:
            self._set_status("⚠ Informe o número de telefone.", COLORS["accent_yellow"])
            return
        if not api_id_str or not api_hash:
            self._set_status("⚠ Informe o API ID e API Hash.", COLORS["accent_yellow"])
            return

        try:
            api_id = int(api_id_str)
        except ValueError:
            self._set_status("⚠ API ID deve ser numérico.", COLORS["accent_red"])
            return

        # Proxy config
        proxy_config = None
        if self._proxy_toggle.get():
            try:
                proxy_config = {
                    "type": self._proxy_type.get(),
                    "host": self._proxy_host.get().strip(),
                    "port": int(self._proxy_port.get().strip() or "0"),
                    "pass": self._proxy_pass.get().strip(),
                }
            except ValueError:
                pass

        self._action_btn.configure(state="disabled")
        self._set_status("📡 Conectando ao Telegram...", COLORS["accent_blue"])

        # Salva configurações globais de API
        from core.db import get_db
        db = get_db()
        db.set_setting("api_id", str(api_id))
        db.set_setting("api_hash", api_hash)

        # Executa no event loop da aplicação
        self.app.run_async(
            self._async_send_code(phone, api_id, api_hash, proxy_config)
        )

    async def _async_send_code(self, phone, api_id, api_hash, proxy_config):
        """Corrotina que cria a sessão e envia o código SMS."""
        from core.account_manager import AccountSession, get_db
        from config.settings import SESSIONS_DIR

        phone_clean = phone.strip().replace(" ", "")
        if not phone_clean.startswith("+"):
            phone_clean = "+" + phone_clean

        session_name = f"acc_{phone_clean.replace('+', '').replace('-', '')}"

        # Guarda dados temporários para uso nas próximas etapas
        self._temp_phone = phone_clean
        self._temp_api_id = api_id
        self._temp_api_hash = api_hash
        self._temp_proxy = proxy_config
        self._temp_session_name = session_name

        # Cria sessão temporária
        temp_account = {
            "id": -1,
            "phone": phone_clean,
            "session_name": session_name,
            "api_id": api_id,
            "api_hash": api_hash,
            "proxy_type": proxy_config.get("type") if proxy_config else None,
            "proxy_host": proxy_config.get("host") if proxy_config else None,
            "proxy_port": proxy_config.get("port") if proxy_config else None,
            "proxy_user": None,
            "proxy_pass": proxy_config.get("pass") if proxy_config else None,
            "proxy_secret": None,
        }

        from core.account_manager import AccountSession
        self._temp_session = AccountSession(temp_account)

        try:
            phone_hash = await self._temp_session.send_code()
            self._temp_phone_hash = phone_hash

            # Atualiza UI na thread principal
            self.after(0, lambda: self._on_code_sent())

        except Exception as e:
            error_msg = str(e)
            self.after(0, lambda: self._set_status(
                f"❌ Erro: {error_msg}", COLORS["accent_red"]
            ))
            self.after(0, lambda: self._action_btn.configure(state="normal"))

    def _on_code_sent(self):
        """Chamado após o código SMS ser enviado com sucesso."""
        self._set_step("code")
        self._phone_input.entry.configure(state="disabled")
        self._code_frame.pack(fill="x", pady=(0, 10))
        self._action_btn.configure(
            text="✅ Verificar Código",
            state="normal",
        )
        self._set_status(
            f"✅ Código enviado para {self._temp_phone}! Verifique seu Telegram.",
            COLORS["accent_green"]
        )

    def _do_verify_code(self):
        """Verifica o código SMS inserido."""
        code = self._code_input.get().strip()
        if not code or not code.isdigit():
            self._set_status("⚠ Informe o código numérico recebido.", COLORS["accent_yellow"])
            return

        self._action_btn.configure(state="disabled")
        self._set_status("🔐 Verificando código...", COLORS["accent_blue"])
        self.app.run_async(self._async_verify_code(code))

    async def _async_verify_code(self, code: str):
        """Corrotina que verifica o código SMS."""
        from telethon.errors import SessionPasswordNeededError

        try:
            await self._temp_session.verify_code(
                code, self._temp_phone_hash
            )
            # Login sem 2FA — concluído!
            await self._finalize_login()

        except SessionPasswordNeededError:
            # Precisa de 2FA
            self.after(0, lambda: self._on_need_2fa())

        except Exception as e:
            error_msg = str(e)
            self.after(0, lambda: self._set_status(
                f"❌ Erro: {error_msg}", COLORS["accent_red"]
            ))
            self.after(0, lambda: self._action_btn.configure(state="normal"))

    def _on_need_2fa(self):
        """Usuário precisa informar senha 2FA."""
        self._set_step("2fa")
        self._2fa_frame.pack(fill="x", pady=(0, 10))
        self._action_btn.configure(
            text="🔐 Confirmar Senha 2FA",
            state="normal",
        )
        self._set_status(
            "🔐 Sua conta tem verificação em dois passos. Informe a senha.",
            COLORS["accent_yellow"]
        )

    def _do_verify_2fa(self):
        """Verifica a senha 2FA."""
        password = self._2fa_input.get()
        if not password:
            self._set_status("⚠ Informe a senha 2FA.", COLORS["accent_yellow"])
            return

        self._action_btn.configure(state="disabled")
        self._set_status("🔐 Verificando 2FA...", COLORS["accent_blue"])
        self.app.run_async(self._async_verify_2fa(password))

    async def _async_verify_2fa(self, password: str):
        """Corrotina que verifica a senha 2FA."""
        try:
            await self._temp_session.verify_2fa(password)
            await self._finalize_login()
        except Exception as e:
            error_msg = str(e)
            self.after(0, lambda: self._set_status(
                f"❌ Senha 2FA incorreta: {error_msg}", COLORS["accent_red"]
            ))
            self.after(0, lambda: self._action_btn.configure(state="normal"))

    async def _finalize_login(self):
        """Salva a conta no banco após login bem-sucedido."""
        from core.db import get_db
        db = get_db()

        proxy = self._temp_proxy or {}
        account_id = db.add_account(
            phone=self._temp_phone,
            session_name=self._temp_session_name,
            api_id=self._temp_api_id,
            api_hash=self._temp_api_hash,
            proxy_type=proxy.get("type"),
            proxy_host=proxy.get("host"),
            proxy_port=proxy.get("port"),
            proxy_pass=proxy.get("pass"),
        )
        db.update_account_status(account_id, "online")

        # Registra sessão no AccountManager
        from core.account_manager import get_account_manager
        manager = get_account_manager()
        self._temp_session.account_id = account_id
        manager._sessions[account_id] = self._temp_session

        self.after(0, lambda: self._on_login_complete())

    def _on_login_complete(self):
        """Fecha o diálogo e notifica o painel de contas."""
        self._set_status("✅ Conta adicionada com sucesso!", COLORS["accent_green"])
        self.app.on_account_added()
        self.after(1500, self.destroy)


class AccountsTab(ctk.CTkFrame):
    """
    Aba de gerenciamento de contas Telegram.
    Lista todas as contas cadastradas com seus status e opções.
    """

    def __init__(self, parent, app, **kwargs):
        kwargs.setdefault("fg_color", COLORS["bg_primary"])
        super().__init__(parent, **kwargs)
        self.app = app
        self._account_rows: Dict[int, Dict] = {}
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 10))

        ctk.CTkLabel(
            header,
            text="👤 Gerenciar Contas",
            font=("Inter", 20, "bold"),
            text_color=COLORS["text_primary"],
        ).pack(side="left")

        PrimaryButton(
            header, text="➕ Adicionar Conta",
            command=self._open_add_dialog,
            width=160,
        ).pack(side="right")

        # Dica
        tip_card = ctk.CTkFrame(
            self,
            fg_color=COLORS["bg_secondary"],
            corner_radius=8,
            border_width=1,
            border_color="#2F81F750",
        )
        tip_card.pack(fill="x", padx=20, pady=(0, 10))

        ctk.CTkLabel(
            tip_card,
            text="💡 Adicione múltiplas contas para paralelizar a clonagem e reduzir o risco de ban. "
                 "Cada conta usa sua própria sessão independente e pode ter proxy diferente.",
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
            wraplength=900,
        ).pack(padx=14, pady=10)

        # Lista de contas (scrollável)
        self._scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=COLORS["bg_primary"],
            scrollbar_button_color=COLORS["bg_tertiary"],
        )
        self._scroll.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        # Placeholder se vazio
        self._empty_label = ctk.CTkLabel(
            self._scroll,
            text="🔍 Nenhuma conta cadastrada.\nClique em 'Adicionar Conta' para começar.",
            font=FONT_BODY,
            text_color=COLORS["text_muted"],
        )

    def _open_add_dialog(self):
        """Abre a janela modal de adição de conta."""
        dialog = AddAccountDialog(self, self.app)
        dialog.focus()

    def refresh(self):
        """Atualiza a lista de contas exibidas."""
        from core.db import get_db
        accounts = get_db().get_accounts()

        # Limpa widgets existentes
        for widget in self._scroll.winfo_children():
            widget.destroy()
        self._account_rows.clear()

        if not accounts:
            self._empty_label = ctk.CTkLabel(
                self._scroll,
                text="🔍 Nenhuma conta cadastrada.\nClique em 'Adicionar Conta' para começar.",
                font=FONT_BODY,
                text_color=COLORS["text_muted"],
            )
            self._empty_label.pack(pady=40)
            return

        # Cabeçalho da tabela
        hdr = ctk.CTkFrame(self._scroll, fg_color=COLORS["bg_tertiary"], corner_radius=8)
        hdr.pack(fill="x", pady=(0, 4))

        for col, width in [("ID", 40), ("Telefone", 150), ("Status", 100),
                            ("Proxy", 100), ("Última Atividade", 160), ("Ações", 120)]:
            ctk.CTkLabel(
                hdr, text=col,
                font=("Inter", 11, "bold"),
                text_color=COLORS["text_secondary"],
                width=width,
            ).pack(side="left", padx=8, pady=6)

        for account in accounts:
            self._add_account_row(account)

    def _add_account_row(self, account: Dict):
        """Adiciona uma linha de conta na lista."""
        row = ctk.CTkFrame(
            self._scroll,
            fg_color=COLORS["bg_secondary"],
            corner_radius=8,
            border_width=1,
            border_color=COLORS["bg_border"],
        )
        row.pack(fill="x", pady=3)

        acc_id = account["id"]

        # ID
        ctk.CTkLabel(
            row, text=str(acc_id),
            font=FONT_SMALL,
            text_color=COLORS["text_muted"],
            width=40,
        ).pack(side="left", padx=8, pady=10)

        # Telefone
        ctk.CTkLabel(
            row, text=account["phone"],
            font=FONT_BODY,
            text_color=COLORS["text_primary"],
            width=150,
        ).pack(side="left", padx=4)

        # Status badge
        badge = StatusBadge(row, status=account["status"])
        badge.pack(side="left", padx=4)

        # Proxy
        proxy_info = account.get("proxy_type") or "Nenhum"
        if proxy_info != "Nenhum" and account.get("proxy_host"):
            proxy_info = f"{proxy_info}:{account['proxy_host']}"

        ctk.CTkLabel(
            row, text=proxy_info[:20],
            font=FONT_SMALL,
            text_color=COLORS["text_secondary"],
            width=100,
        ).pack(side="left", padx=4)

        # Última atividade
        last = account.get("last_used_at") or "Nunca"
        if len(str(last)) > 19:
            last = str(last)[:19]
        ctk.CTkLabel(
            row, text=last,
            font=FONT_SMALL,
            text_color=COLORS["text_muted"],
            width=160,
        ).pack(side="left", padx=4)

        # Botões de ação
        actions = ctk.CTkFrame(row, fg_color="transparent")
        actions.pack(side="right", padx=10)

        # Botão verificar
        verify_btn = ctk.CTkButton(
            actions, text="✓",
            width=32, height=28,
            font=FONT_SMALL,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["accent_green"],
            command=lambda aid=acc_id: self._verify_account(aid),
        )
        verify_btn.pack(side="left", padx=(0, 4))
        Tooltip(verify_btn, "Verificar se a sessão ainda é válida")

        # Botão remover
        remove_btn = ctk.CTkButton(
            actions, text="🗑",
            width=32, height=28,
            font=FONT_SMALL,
            fg_color=COLORS["bg_tertiary"],
            hover_color=COLORS["accent_red"],
            command=lambda aid=acc_id: self._remove_account(aid),
        )
        remove_btn.pack(side="left")
        Tooltip(remove_btn, "Remover esta conta (não apaga a sessão Telegram)")

        # Armazena referências
        self._account_rows[acc_id] = {
            "row": row, "badge": badge,
        }

    def _verify_account(self, account_id: int):
        """Verifica se a sessão da conta ainda é válida."""
        async def _do_verify():
            from core.account_manager import get_account_manager
            manager = get_account_manager()
            valid = await manager.check_session_validity(account_id)
            status = "online" if valid else "error"
            from core.db import get_db
            get_db().update_account_status(account_id, status)
            self.after(0, self.refresh)
            self.after(0, self.app.refresh_all_dropdowns)

        self.app.run_async(_do_verify())

    def _remove_account(self, account_id: int):
        """Remove uma conta com confirmação."""
        from tkinter import messagebox
        if messagebox.askyesno(
            "Confirmar Remoção",
            "Remover esta conta? O arquivo de sessão não será apagado.",
        ):
            from core.db import get_db
            get_db().delete_account(account_id)
            self.refresh()
            self.app.refresh_all_dropdowns()
