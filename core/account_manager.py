"""
MirrorClone Telegram - Gerenciador de Contas
============================================
Responsável por criar, autenticar e gerenciar múltiplas
sessões Telethon de forma segura, com suporte completo a
2FA, proxies SOCKS5/MTProxy e rotação de contas.
"""

import asyncio
import logging
from pathlib import Path
from typing import Optional, List, Dict, Callable, Awaitable

from telethon import TelegramClient
from telethon.errors import (
    SessionPasswordNeededError,
    PhoneCodeInvalidError,
    PhoneCodeExpiredError,
    PasswordHashInvalidError,
    FloodWaitError,
    AuthKeyUnregisteredError,
    UserDeactivatedBanError,
)
from telethon.network.connection.tcpabridged import ConnectionTcpAbridged
from telethon.network.connection.tcpmtproxy import ConnectionTcpMTProxyRandomizedIntermediate

from config.settings import SESSIONS_DIR
from core.db import get_db

logger = logging.getLogger(__name__)

# Tipo para callbacks de progresso de login
LoginCallback = Callable[[str, str], Awaitable[str]]


def _build_proxy(account: Dict) -> Optional[tuple]:
    """
    Constrói a tupla de proxy para o Telethon baseado nos dados da conta.
    Suporta SOCKS5 e MTProxy.
    """
    proxy_type = account.get("proxy_type")
    if not proxy_type or proxy_type == "none":
        return None

    if proxy_type == "socks5":
        import socks
        return (
            socks.SOCKS5,
            account["proxy_host"],
            int(account["proxy_port"]),
            True,  # rdns
            account.get("proxy_user"),
            account.get("proxy_pass"),
        )
    elif proxy_type == "mtproxy":
        # MTProxy usa ConnectionTcpMTProxyRandomizedIntermediate
        # e o parâmetro connection_retries
        return {
            "proxy": (
                account["proxy_host"],
                int(account["proxy_port"]),
                account.get("proxy_secret", ""),
            ),
            "connection": ConnectionTcpMTProxyRandomizedIntermediate,
        }
    return None


class AccountSession:
    """
    Representa uma única conta/sessão Telegram autenticada.
    Encapsula o TelegramClient com metadata da conta.
    """

    def __init__(self, account: Dict):
        self.account_id: int = account["id"]
        self.phone: str = account["phone"]
        self.session_name: str = account["session_name"]
        self.api_id: int = account["api_id"]
        self.api_hash: str = account["api_hash"]
        self.proxy_config: Optional[dict] = _build_proxy(account)
        self.client: Optional[TelegramClient] = None
        self.is_connected: bool = False
        self._lock = asyncio.Lock()  # Lock para operações concorrentes

    def _create_client(self) -> TelegramClient:
        """Cria e configura o cliente Telethon."""
        session_path = str(SESSIONS_DIR / self.session_name)

        # Configuração base do cliente
        kwargs = {
            "session": session_path,
            "api_id": self.api_id,
            "api_hash": self.api_hash,
            "device_model": "MirrorClone Desktop",
            "system_version": "Windows 11",
            "app_version": "2.0.0",
            "lang_code": "pt-BR",
            "system_lang_code": "pt-BR",
            "connection_retries": 5,
            "retry_delay": 2,
            "request_retries": 5,
        }

        # Aplica proxy se configurado
        if self.proxy_config:
            if isinstance(self.proxy_config, dict):
                # MTProxy retorna dict com configurações especiais
                kwargs.update(self.proxy_config)
            else:
                kwargs["proxy"] = self.proxy_config

        return TelegramClient(**kwargs)

    async def connect(self) -> bool:
        """
        Conecta ao Telegram. Retorna True se conectado com sucesso.
        Se a sessão já existir (arquivo .session), autentica automaticamente.
        """
        async with self._lock:
            if self.is_connected and self.client and self.client.is_connected():
                return True

            try:
                self.client = self._create_client()
                await self.client.connect()

                if await self.client.is_user_authorized():
                    self.is_connected = True
                    get_db().update_account_status(self.account_id, "online")
                    logger.info(f"[{self.phone}] Conectado com sessão existente.")
                    return True
                else:
                    logger.warning(f"[{self.phone}] Sessão não autorizada.")
                    return False

            except (AuthKeyUnregisteredError, UserDeactivatedBanError) as e:
                logger.error(f"[{self.phone}] Conta banida ou removida: {e}")
                get_db().update_account_status(self.account_id, "banned")
                return False
            except Exception as e:
                logger.error(f"[{self.phone}] Erro ao conectar: {e}")
                get_db().update_account_status(self.account_id, "error")
                return False

    async def disconnect(self):
        """Desconecta o cliente Telegram de forma segura."""
        if self.client:
            try:
                await self.client.disconnect()
            except Exception:
                pass
            finally:
                self.is_connected = False
                get_db().update_account_status(self.account_id, "offline")
                logger.info(f"[{self.phone}] Desconectado.")

    async def send_code(self) -> Optional[str]:
        """
        Envia o código SMS para o número da conta.
        Retorna o phone_code_hash necessário para verificação.
        """
        if not self.client:
            self.client = self._create_client()
            await self.client.connect()

        try:
            result = await self.client.send_code_request(self.phone)
            logger.info(f"[{self.phone}] Código SMS enviado.")
            return result.phone_code_hash
        except FloodWaitError as e:
            logger.error(f"[{self.phone}] FloodWait ao enviar código: {e.seconds}s")
            raise
        except Exception as e:
            logger.error(f"[{self.phone}] Erro ao enviar código: {e}")
            raise

    async def verify_code(
        self, code: str, phone_code_hash: str, password: str = None
    ) -> bool:
        """
        Verifica o código SMS e, se necessário, a senha 2FA.
        Retorna True se autenticado com sucesso.
        """
        try:
            await self.client.sign_in(
                phone=self.phone,
                code=code,
                phone_code_hash=phone_code_hash
            )
            self.is_connected = True
            get_db().update_account_status(self.account_id, "online")
            logger.info(f"[{self.phone}] Login realizado com sucesso.")
            return True

        except SessionPasswordNeededError:
            # Conta tem 2FA habilitado — solicitar senha
            if not password:
                raise  # Propaga para a GUI solicitar a senha
            return await self.verify_2fa(password)

        except PhoneCodeInvalidError:
            logger.error(f"[{self.phone}] Código inválido.")
            raise
        except PhoneCodeExpiredError:
            logger.error(f"[{self.phone}] Código expirado.")
            raise

    async def verify_2fa(self, password: str) -> bool:
        """
        Autentica com senha de verificação em dois fatores (2FA).
        Retorna True se autenticado com sucesso.
        """
        try:
            await self.client.sign_in(password=password)
            self.is_connected = True
            get_db().update_account_status(self.account_id, "online")
            logger.info(f"[{self.phone}] 2FA verificado com sucesso.")
            return True
        except PasswordHashInvalidError:
            logger.error(f"[{self.phone}] Senha 2FA incorreta.")
            raise
        except Exception as e:
            logger.error(f"[{self.phone}] Erro no 2FA: {e}")
            raise

    async def get_me(self) -> Optional[Dict]:
        """Retorna informações básicas da conta autenticada."""
        if not self.client:
            return None
        try:
            me = await self.client.get_me()
            return {
                "id": me.id,
                "first_name": me.first_name or "",
                "last_name": me.last_name or "",
                "username": me.username or "",
                "phone": me.phone or self.phone,
            }
        except Exception as e:
            logger.error(f"[{self.phone}] Erro ao obter dados da conta: {e}")
            return None


class AccountManager:
    """
    Gerencia todas as sessões de contas cadastradas.
    Responsável pela rotação de contas e controle de paralelismo.
    """

    def __init__(self):
        self.db = get_db()
        # Cache de sessões ativas: {account_id: AccountSession}
        self._sessions: Dict[int, AccountSession] = {}
        self._lock = asyncio.Lock()

    def load_accounts(self) -> List[Dict]:
        """Carrega todas as contas do banco."""
        return self.db.get_accounts()

    async def get_session(self, account_id: int) -> Optional[AccountSession]:
        """
        Retorna uma sessão ativa para a conta.
        Cria e conecta se não existir no cache.
        """
        async with self._lock:
            if account_id in self._sessions:
                session = self._sessions[account_id]
                if session.is_connected:
                    return session

            account = self.db.get_account(account_id)
            if not account:
                logger.error(f"Conta ID {account_id} não encontrada.")
                return None

            session = AccountSession(account)
            connected = await session.connect()
            if connected:
                self._sessions[account_id] = session
                return session
            return None

    async def create_and_login(
        self,
        phone: str,
        api_id: int,
        api_hash: str,
        code_callback: Callable[[], Awaitable[str]],
        password_callback: Callable[[], Awaitable[str]],
        proxy_config: Dict = None,
    ) -> Optional[int]:
        """
        Fluxo completo de criação e login de uma nova conta.
        Usa callbacks assíncronos para obter código e senha da GUI.
        
        Retorna o ID da conta criada, ou None em caso de erro.
        """
        # Sanitiza número de telefone
        phone_clean = phone.strip().replace(" ", "")
        if not phone_clean.startswith("+"):
            phone_clean = "+" + phone_clean

        # Nome único da sessão baseado no telefone
        session_name = f"acc_{phone_clean.replace('+', '').replace('-', '')}"

        # Verifica se já existe
        existing = [a for a in self.db.get_accounts() if a["phone"] == phone_clean]
        if existing:
            logger.warning(f"Conta {phone_clean} já cadastrada.")
            return existing[0]["id"]

        # Salva conta no banco com status 'offline'
        proxy = proxy_config or {}
        account_id = self.db.add_account(
            phone=phone_clean,
            session_name=session_name,
            api_id=api_id,
            api_hash=api_hash,
            proxy_type=proxy.get("type"),
            proxy_host=proxy.get("host"),
            proxy_port=proxy.get("port"),
            proxy_user=proxy.get("user"),
            proxy_pass=proxy.get("pass"),
            proxy_secret=proxy.get("secret"),
        )

        account = self.db.get_account(account_id)
        session = AccountSession(account)

        try:
            # Etapa 1: Envia o código SMS
            if not session.client:
                session.client = session._create_client()
                await session.client.connect()

            phone_code_hash = await session.send_code()

            # Etapa 2: Obtém código via callback da GUI
            code = await code_callback()
            if not code:
                raise ValueError("Código não informado.")

            # Etapa 3: Tenta fazer login
            try:
                await session.verify_code(code, phone_code_hash)
            except SessionPasswordNeededError:
                # Etapa 4 (opcional): Solicita senha 2FA via callback
                password = await password_callback()
                if not password:
                    raise ValueError("Senha 2FA não informada.")
                await session.verify_2fa(password)

            # Login bem-sucedido
            self._sessions[account_id] = session
            logger.info(f"Nova conta adicionada e logada: {phone_clean}")
            return account_id

        except Exception as e:
            logger.error(f"Erro no login de {phone_clean}: {e}")
            # Remove conta do banco se o login falhou
            self.db.delete_account(account_id)
            # Remove arquivo de sessão se criado
            session_file = SESSIONS_DIR / f"{session_name}.session"
            if session_file.exists():
                session_file.unlink()
            raise

    async def get_available_sessions(
        self, max_count: int = 3
    ) -> List[AccountSession]:
        """
        Retorna até `max_count` sessões conectadas e prontas para uso.
        Usada para rotação de contas durante clonagem paralela.
        """
        accounts = self.db.get_accounts()
        online_accounts = [a for a in accounts if a["status"] == "online"]

        sessions = []
        for account in online_accounts[:max_count]:
            session = await self.get_session(account["id"])
            if session:
                sessions.append(session)

        return sessions

    async def disconnect_all(self):
        """Desconecta todas as sessões ativas."""
        async with self._lock:
            for session in self._sessions.values():
                await session.disconnect()
            self._sessions.clear()

    async def check_session_validity(self, account_id: int) -> bool:
        """Verifica se uma sessão ainda é válida junto ao Telegram."""
        session = await self.get_session(account_id)
        if not session:
            return False
        me = await session.get_me()
        return me is not None


# Instância global do gerenciador de contas
_manager_instance: Optional[AccountManager] = None


def get_account_manager() -> AccountManager:
    """Retorna a instância global do AccountManager."""
    global _manager_instance
    if _manager_instance is None:
        _manager_instance = AccountManager()
    return _manager_instance
