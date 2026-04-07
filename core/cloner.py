"""
MirrorClone Telegram - Motor de Clonagem Principal
===================================================
Implementa toda a lógica de clonagem:
- Histórico: varre mensagens existentes do canal origem
- Live: monitora novas mensagens em tempo real
- Suporte completo a álbuns/grupos de mídia
- Resume inteligente via last_message_id
- Anti-ban integrado
- Callbacks para atualização da GUI em tempo real
"""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Optional, List, Dict, Callable, Any

from telethon import TelegramClient, events
from telethon.tl.types import (
    Message,
    InputChannel,
    PeerChannel,
    Channel,
    Chat,
    User,
)
from telethon.errors import (
    ChannelPrivateError,
    UsernameNotOccupiedError,
    ChatAdminRequiredError,
)

from core.db import get_db
from core.account_manager import AccountSession, get_account_manager
from utils.filters import is_eligible_media, get_caption, get_media_type, group_messages_by_album
from utils.anti_ban import AntiBanManager

logger = logging.getLogger(__name__)


# ================================================================
# Callbacks da GUI (tipos)
# ================================================================
LogCallback = Callable[[str, str], None]           # (message, level)
ProgressCallback = Callable[[Dict[str, Any]], None]  # stats dict
StopEvent = asyncio.Event


class ClonerStats:
    """Mantém as estatísticas em tempo real de uma clonagem."""

    def __init__(self):
        self.total_found: int = 0       # Mensagens com mídia encontradas
        self.total_sent: int = 0        # Mídias enviadas com sucesso
        self.total_skipped: int = 0     # Ignoradas (texto puro ou erro)
        self.total_albums: int = 0      # Álbuns enviados
        self.error_count: int = 0       # Erros não fatais
        self.start_time: float = time.monotonic()
        self.last_message_id: int = 0

    @property
    def elapsed_seconds(self) -> float:
        return time.monotonic() - self.start_time

    @property
    def speed(self) -> float:
        """Mídias por hora."""
        elapsed_hours = self.elapsed_seconds / 3600
        if elapsed_hours < 0.001:
            return 0.0
        return self.total_sent / elapsed_hours

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_found": self.total_found,
            "total_sent": self.total_sent,
            "total_skipped": self.total_skipped,
            "total_albums": self.total_albums,
            "error_count": self.error_count,
            "elapsed_seconds": self.elapsed_seconds,
            "speed": self.speed,
            "last_message_id": self.last_message_id,
        }


class CloneJob:
    """
    Representa e executa um job de clonagem.
    
    Instancia um AntiBanManager, conecta a sessão e executa
    a clonagem em modo histórico e/ou live.
    """

    def __init__(
        self,
        job_id: int,
        session: AccountSession,
        log_callback: Optional[LogCallback] = None,
        progress_callback: Optional[ProgressCallback] = None,
        stop_event: Optional[StopEvent] = None,
    ):
        self.job_id = job_id
        self.session = session
        self.client: TelegramClient = session.client
        self.log_cb = log_callback or (lambda m, l: None)
        self.progress_cb = progress_callback or (lambda d: None)
        self.stop_event = stop_event or asyncio.Event()
        self.stats = ClonerStats()
        self.db = get_db()

        # Carrega configurações do job
        self._job_config: Dict = {}
        self._anti_ban: Optional[AntiBanManager] = None

    def _log(self, msg: str, level: str = "INFO"):
        """Emite um log e salva no banco."""
        logger.log(
            {"INFO": logging.INFO, "WARNING": logging.WARNING,
             "ERROR": logging.ERROR, "SUCCESS": logging.INFO}.get(level, logging.INFO),
            f"[Job {self.job_id}] {msg}"
        )
        self.log_cb(msg, level)
        self.db.add_log(self.job_id, msg, level)

    def _update_progress(self):
        """Emite callback de progresso para a GUI e salva no banco."""
        stats = self.stats.to_dict()
        stats["risk_score"] = self._anti_ban.risk_score if self._anti_ban else 0
        self.progress_cb(stats)

        # Salva progresso persistente no banco
        self.db.update_job_progress(
            job_id=self.job_id,
            last_message_id=self.stats.last_message_id,
            total_sent=self.stats.total_sent,
            total_found=self.stats.total_found,
            total_skipped=self.stats.total_skipped,
            error_count=self.stats.error_count,
        )

    async def _resolve_channel(self, identifier: str):
        """
        Resolve o canal/grupo pelo username (@canal) ou ID numérico.
        Retorna a entidade Telegram.
        """
        try:
            # Tenta como ID numérico
            if identifier.lstrip("-").isdigit():
                channel_id = int(identifier)
                return await self.client.get_entity(channel_id)
            else:
                # Remove @ se presente
                username = identifier.lstrip("@").strip()
                return await self.client.get_entity(username)
        except ChannelPrivateError:
            raise ValueError(
                f"Canal '{identifier}' é privado ou você não é membro."
            )
        except UsernameNotOccupiedError:
            raise ValueError(
                f"Canal '{identifier}' não encontrado."
            )
        except Exception as e:
            raise ValueError(
                f"Erro ao resolver canal '{identifier}': {e}"
            )

    async def _send_album(
        self,
        dest_entity,
        messages: List[Message],
    ) -> bool:
        """
        Envia um grupo de mensagens como álbum para o destino.
        Usa send_file com lista de arquivos e caption do primeiro item.
        """
        # Filtra apenas mensagens com mídia elegível dentro do álbum
        eligible = [m for m in messages if is_eligible_media(m)]
        if not eligible:
            return False

        # Extrai caption do primeiro item que tiver
        caption = None
        for msg in eligible:
            caption = get_caption(msg)
            if caption:
                break

        # Coleta as medias
        medias = [msg.media for msg in eligible]

        async def _send():
            if len(medias) == 1:
                return await self.client.send_file(
                    dest_entity,
                    file=medias[0],
                    caption=caption,
                    silent=True,
                )
            else:
                return await self.client.send_file(
                    dest_entity,
                    file=medias,
                    caption=caption,
                    silent=True,
                )

        result = await self._anti_ban.safe_execute(_send)
        if result is not None:
            self.stats.total_sent += len(eligible)
            self.stats.total_albums += 1
            self.stats.last_message_id = eligible[-1].id
            return True

        self.stats.error_count += 1
        return False

    async def _send_single(
        self,
        dest_entity,
        message: Message,
    ) -> bool:
        """
        Envia uma única mensagem de mídia para o destino.
        Sem "Forwarded from" — usa send_file diretamente.
        """
        caption = get_caption(message)

        async def _send():
            return await self.client.send_file(
                dest_entity,
                file=message.media,
                caption=caption,
                silent=True,
            )

        result = await self._anti_ban.safe_execute(_send)
        if result is not None:
            self.stats.total_sent += 1
            self.stats.last_message_id = message.id
            return True

        self.stats.error_count += 1
        return False

    async def run(self):
        """
        Executa o job de clonagem completo.
        Gerencia histórico e/ou live dependendo do modo configurado.
        """
        # Carrega configuração do job
        self._job_config = self.db.get_job(self.job_id)
        if not self._job_config:
            raise ValueError(f"Job {self.job_id} não encontrado no banco.")

        config = self._job_config

        # Inicializa anti-ban com as configurações do job
        self._anti_ban = AntiBanManager(
            delay_base=float(config.get("delay_base", 1.2)),
            delay_random=float(config.get("delay_random", 0.8)),
            batch_size=int(config.get("batch_size", 500)),
            batch_pause_min=int(config.get("batch_pause_min", 30)),
            batch_pause_max=int(config.get("batch_pause_max", 90)),
            max_per_hour=int(config.get("max_per_hour", 200)),
            log_callback=self.log_cb,
        )

        source_id = config["source_channel"]
        dest_id = config["dest_channel"]
        mode = config.get("mode", "history")

        # Resume: carrega last_message_id salvo
        last_id = int(config.get("last_message_id", 0))
        if last_id > 0:
            self._log(
                f"▶️ Retomando clonagem a partir da mensagem ID {last_id}...",
                "INFO"
            )
        self.stats.last_message_id = last_id

        try:
            # Resolve entidades dos canais
            self._log(f"🔎 Resolvendo canal origem: {source_id}...", "INFO")
            source_entity = await self._resolve_channel(source_id)
            self._log(
                f"✅ Origem: {getattr(source_entity, 'title', source_id)}", "SUCCESS"
            )

            self._log(f"🔎 Resolvendo canal destino: {dest_id}...", "INFO")
            dest_entity = await self._resolve_channel(dest_id)
            self._log(
                f"✅ Destino: {getattr(dest_entity, 'title', dest_id)}", "SUCCESS"
            )

            # Atualiza status do job
            self.db.update_job_status(self.job_id, "running")

            # Executa modo histórico
            if mode in ("history", "both"):
                await self._clone_history(source_entity, dest_entity, last_id)

            # Executa modo live
            if mode in ("live", "both") and not self.stop_event.is_set():
                await self._clone_live(source_entity, dest_entity)

            # Finaliza
            if not self.stop_event.is_set():
                self.db.update_job_status(self.job_id, "completed")
                self._log(
                    f"🎉 Clonagem concluída! "
                    f"Total enviado: {self.stats.total_sent} | "
                    f"Álbuns: {self.stats.total_albums} | "
                    f"Erros: {self.stats.error_count}",
                    "SUCCESS"
                )
            else:
                self.db.update_job_status(self.job_id, "paused")
                self._log("⏸️ Clonagem pausada pelo usuário.", "WARNING")

        except Exception as e:
            self.db.update_job_status(self.job_id, "error")
            self._log(f"💥 Erro fatal no job: {e}", "ERROR")
            logger.exception(f"Erro fatal no job {self.job_id}")
            raise

    async def _clone_history(
        self, source_entity, dest_entity, resume_from_id: int = 0
    ):
        """
        Clona o histórico de mensagens do canal origem.
        
        Estratégia:
        1. Itera mensagens em ordem cronológica (reverse=True, min_id=resume_from_id)
        2. Agrupa por grouped_id (álbuns)
        3. Filtra apenas mídias elegíveis
        4. Envia com delays anti-ban
        """
        self._log("📜 Iniciando clonagem do histórico...", "INFO")

        # Coleta batch de mensagens para processar
        batch: List[Message] = []
        total_fetched = 0

        # iter_messages com reverse=True retorna do mais antigo para o mais novo
        # min_id=resume_from_id permite resumir de onde parou
        async for message in self.client.iter_messages(
            source_entity,
            limit=None,          # Sem limite — pega tudo
            reverse=True,        # Ordem cronológica (antigo → novo)
            min_id=resume_from_id,
            wait_time=1,         # Anti-flood interno do Telethon
        ):
            if self.stop_event.is_set():
                self._log("⏸️ Parada solicitada durante varredura.", "WARNING")
                break

            total_fetched += 1

            # Aplica filtro de data se configurado
            if not await self._passes_date_filter(message):
                continue

            # Apenas mídias elegíveis
            if not is_eligible_media(message):
                self.stats.total_skipped += 1
                continue

            self.stats.total_found += 1
            batch.append(message)

            # Processa quando o batch está cheio ou chegamos no fim
            if len(batch) >= 50:  # Mini-batch para agrupar álbuns
                await self._process_batch(dest_entity, batch)
                batch.clear()
                self._update_progress()

                # Log de progresso a cada envio
                self._log(
                    f"📊 Progresso: {self.stats.total_sent} enviados | "
                    f"{self.stats.total_skipped} ignorados | "
                    f"Velocidade: {self.stats.speed:.0f}/hora",
                    "INFO"
                )

        # Processa remaining batch
        if batch and not self.stop_event.is_set():
            await self._process_batch(dest_entity, batch)
            self._update_progress()

        self._log(
            f"✅ Histórico concluído: {total_fetched} verificadas, "
            f"{self.stats.total_sent} enviadas.",
            "SUCCESS"
        )

    async def _process_batch(
        self, dest_entity, messages: List[Message]
    ):
        """
        Processa um mini-batch de mensagens, agrupando álbuns.
        """
        groups = group_messages_by_album(messages)

        for group in groups:
            if self.stop_event.is_set():
                break

            if len(group) > 1:
                # Álbum
                media_types = [get_media_type(m) for m in group]
                self._log(
                    f"📁 Álbum ({len(group)} itens: {', '.join(media_types)}) "
                    f"— IDs {group[0].id}..{group[-1].id}",
                    "INFO"
                )
                success = await self._send_album(dest_entity, group)
                if success:
                    await self._anti_ban.smart_delay()
            else:
                # Mensagem individual
                msg = group[0]
                media_type = get_media_type(msg)
                self._log(
                    f"📤 Enviando {media_type} (ID {msg.id})...", "INFO"
                )
                success = await self._send_single(dest_entity, msg)
                if success:
                    self._log(
                        f"✅ Enviado: {media_type} (ID {msg.id})", "SUCCESS"
                    )
                    await self._anti_ban.smart_delay()
                else:
                    self.stats.total_skipped += 1

    async def _clone_live(self, source_entity, dest_entity):
        """
        Monitora novas mensagens em tempo real usando event handler.
        Fica ativo até stop_event ser acionado.
        """
        self._log(
            "📡 Modo LIVE ativado — monitorando novas mensagens...", "INFO"
        )

        source_id = source_entity.id

        # Buffer para montar álbuns em live (agrupados por grouped_id)
        album_buffer: Dict[int, List[Message]] = {}
        album_timers: Dict[int, asyncio.Task] = {}

        async def handle_album_timeout(grouped_id: int):
            """Aguarda 2s para verificar se todas as msgs do álbum chegaram."""
            await asyncio.sleep(2.0)
            if grouped_id in album_buffer:
                msgs = album_buffer.pop(grouped_id)
                if grouped_id in album_timers:
                    del album_timers[grouped_id]
                await self._process_batch(dest_entity, msgs)
                self._update_progress()

        @self.client.on(events.NewMessage(chats=source_entity))
        async def on_new_message(event: events.NewMessage.Event):
            if self.stop_event.is_set():
                return

            message: Message = event.message

            if not is_eligible_media(message):
                return

            self.stats.total_found += 1

            if message.grouped_id:
                # Parte de um álbum — acumula e espera
                gid = message.grouped_id
                if gid not in album_buffer:
                    album_buffer[gid] = []
                album_buffer[gid].append(message)

                # Cancela timer anterior e recria (debounce)
                if gid in album_timers:
                    album_timers[gid].cancel()
                album_timers[gid] = asyncio.create_task(
                    handle_album_timeout(gid)
                )
            else:
                # Mensagem individual
                media_type = get_media_type(message)
                self._log(
                    f"🔴 LIVE: Nova {media_type} (ID {message.id})", "INFO"
                )
                success = await self._send_single(dest_entity, message)
                if success:
                    await self._anti_ban.smart_delay()
                    self._update_progress()

        # Aguarda até stop_event ser acionado
        try:
            while not self.stop_event.is_set():
                await asyncio.sleep(1)
        finally:
            self.client.remove_event_handler(on_new_message)
            self._log("📡 Modo LIVE encerrado.", "INFO")

    async def _passes_date_filter(self, message: Message) -> bool:
        """
        Verifica se a mensagem passa pelo filtro de datas configurado.
        Retorna True se nenhum filtro configurado.
        """
        config = self._job_config
        date_from = config.get("filter_date_from")
        date_to = config.get("filter_date_to")

        if not date_from and not date_to:
            return True

        msg_date = message.date
        if msg_date is None:
            return True

        # Normaliza para timezone aware
        if msg_date.tzinfo is None:
            msg_date = msg_date.replace(tzinfo=timezone.utc)

        if date_from:
            try:
                from_dt = datetime.fromisoformat(date_from).replace(
                    tzinfo=timezone.utc
                )
                if msg_date < from_dt:
                    return False
            except ValueError:
                pass

        if date_to:
            try:
                to_dt = datetime.fromisoformat(date_to).replace(
                    tzinfo=timezone.utc
                )
                if msg_date > to_dt:
                    return False
            except ValueError:
                pass

        return True


class ClonerEngine:
    """
    Fachada principal do motor de clonagem.
    Gerencia múltiplos jobs em paralelo com rotação de contas.
    """

    def __init__(self):
        self.db = get_db()
        self.account_manager = get_account_manager()
        self._active_jobs: Dict[int, asyncio.Task] = {}
        self._stop_events: Dict[int, asyncio.Event] = {}
        self._log_callbacks: Dict[int, LogCallback] = {}
        self._progress_callbacks: Dict[int, ProgressCallback] = {}

    async def start_job(
        self,
        job_id: int,
        account_id: int,
        log_callback: Optional[LogCallback] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> bool:
        """
        Inicia um job de clonagem em background.
        Retorna True se iniciado com sucesso.
        """
        if job_id in self._active_jobs:
            logger.warning(f"Job {job_id} já está em execução.")
            return False

        # Obtém sessão da conta selecionada
        session = await self.account_manager.get_session(account_id)
        if not session:
            logger.error(f"Não foi possível obter sessão para conta {account_id}.")
            return False

        # Cria evento de parada para este job
        stop_event = asyncio.Event()
        self._stop_events[job_id] = stop_event

        if log_callback:
            self._log_callbacks[job_id] = log_callback
        if progress_callback:
            self._progress_callbacks[job_id] = progress_callback

        # Cria e executa o job em background
        clone_job = CloneJob(
            job_id=job_id,
            session=session,
            log_callback=log_callback,
            progress_callback=progress_callback,
            stop_event=stop_event,
        )

        task = asyncio.create_task(
            self._run_job_safely(job_id, clone_job)
        )
        self._active_jobs[job_id] = task
        return True

    async def _run_job_safely(self, job_id: int, clone_job: CloneJob):
        """Executa o job com tratamento de exceção final."""
        try:
            await clone_job.run()
        except Exception as e:
            logger.exception(f"Erro não tratado no job {job_id}: {e}")
        finally:
            self._active_jobs.pop(job_id, None)
            self._stop_events.pop(job_id, None)

    async def stop_job(self, job_id: int):
        """Para um job de clonagem em execução."""
        if job_id in self._stop_events:
            self._stop_events[job_id].set()
            logger.info(f"Job {job_id} marcado para parar.")

        if job_id in self._active_jobs:
            task = self._active_jobs[job_id]
            # Aguarda até 10s para encerrar graciosamente
            try:
                await asyncio.wait_for(task, timeout=10.0)
            except asyncio.TimeoutError:
                task.cancel()

    def is_job_running(self, job_id: int) -> bool:
        """Verifica se um job está em execução."""
        return job_id in self._active_jobs

    async def stop_all(self):
        """Para todos os jobs em andamento."""
        for job_id in list(self._active_jobs.keys()):
            await self.stop_job(job_id)


# Instância global do motor
_engine_instance: Optional[ClonerEngine] = None


def get_cloner_engine() -> ClonerEngine:
    """Retorna a instância global do ClonerEngine."""
    global _engine_instance
    if _engine_instance is None:
        _engine_instance = ClonerEngine()
    return _engine_instance
