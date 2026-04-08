"""
MirrorClone Telegram - Sistema Anti-Ban
=========================================
Implementa todas as estratégias de proteção contra ban no Telegram:
- Delays aleatórios entre envios
- Pausas automáticas entre batches
- Tratamento de FloodWaitError com back-off exponencial
- Rate limiting configurável (mídias por hora)
- Contador de riscos com alertas
"""

import asyncio
import random
import time
import logging
from typing import Optional, Callable, Awaitable, Any

from telethon.errors import (
    FloodWaitError,
    FloodError,
    SlowModeWaitError,
    ChatWriteForbiddenError,
    UserBannedInChannelError,
    PeerFloodError,
)

from config.settings import (
    FLOOD_WAIT_EXTRA,
    ERROR_BACKOFF_MULTIPLIER,
    MAX_RETRIES,
)

logger = logging.getLogger(__name__)


class RateTracker:
    """
    Monitora a taxa de envio para respeitar o limite configurado.
    Usa uma janela deslizante de 1 hora.
    """

    def __init__(self, max_per_hour: int = 200):
        self.max_per_hour = max_per_hour
        self._timestamps: list = []  # Timestamps de cada envio

    def record_send(self):
        """Registra um envio."""
        now = time.monotonic()
        self._timestamps.append(now)
        # Remove timestamps com mais de 1 hora
        self._timestamps = [t for t in self._timestamps if now - t < 3600]

    def get_current_rate(self) -> int:
        """Retorna quantidade de envios na última hora."""
        now = time.monotonic()
        self._timestamps = [t for t in self._timestamps if now - t < 3600]
        return len(self._timestamps)

    def is_rate_limited(self) -> bool:
        """Retorna True se o limite por hora foi atingido."""
        if self.max_per_hour <= 0:
            return False
        return self.get_current_rate() >= self.max_per_hour

    async def wait_if_limited(self):
        """Aguarda se o rate limit foi atingido."""
        if self.is_rate_limited():
            wait_time = 60  # Espera 1 minuto e verifica novamente
            logger.warning(
                f"⚠️ Rate limit atingido ({self.max_per_hour}/hora). "
                f"Aguardando {wait_time}s..."
            )
            await asyncio.sleep(wait_time)


class AntiBanManager:
    """
    Gerenciador central de estratégias anti-ban.
    
    Uso:
        anti_ban = AntiBanManager(delay_base=1.2, delay_random=0.8, ...)
        await anti_ban.smart_delay()
        
        result = await anti_ban.safe_execute(
            coroutine_func, *args, **kwargs
        )
    """

    def __init__(
        self,
        delay_base: float = 1.2,
        delay_random: float = 0.8,
        delay_min: float = 0.8,
        delay_max: float = 3.5,
        batch_size: int = 500,
        batch_pause_min: int = 30,
        batch_pause_max: int = 90,
        max_per_hour: int = 200,
        log_callback: Optional[Callable[[str, str], None]] = None,
    ):
        self.delay_base = delay_base
        self.delay_random = delay_random
        self.delay_min = delay_min
        self.delay_max = delay_max
        self.batch_size = batch_size
        self.batch_pause_min = batch_pause_min
        self.batch_pause_max = batch_pause_max
        self.rate_tracker = RateTracker(max_per_hour)
        self.log_callback = log_callback  # Callback para enviar logs à GUI

        # Contadores internos
        self._send_count = 0       # Total desde o início
        self._batch_count = 0      # Envios no batch atual
        self._error_streak = 0    # Sequência de erros consecutivos
        self._risk_score = 0      # Pontuação de risco (0-100)

    def _log(self, msg: str, level: str = "INFO"):
        """Emite log tanto no logger quanto no callback da GUI."""
        if level == "WARNING":
            logger.warning(msg)
        elif level == "ERROR":
            logger.error(msg)
        else:
            logger.info(msg)

        if self.log_callback:
            self.log_callback(msg, level)

    def calculate_delay(self) -> float:
        """
        Calcula o próximo delay com jitter aleatório.
        Fórmula: base ± random, clampeado entre min e max.
        """
        jitter = random.uniform(-self.delay_random, self.delay_random)
        delay = self.delay_base + jitter
        return max(self.delay_min, min(self.delay_max, delay))

    async def smart_delay(self):
        """
        Aplica delay inteligente entre envios:
        - Delay base com jitter
        - Pausa longa entre batches
        - Espera se rate limit atingido
        """
        # Verifica rate limit
        await self.rate_tracker.wait_if_limited()

        self._batch_count += 1
        self._send_count += 1
        self.rate_tracker.record_send()

        # Pausa entre batches
        if self._batch_count >= self.batch_size:
            pause = random.uniform(self.batch_pause_min, self.batch_pause_max)
            self._log(
                f"📦 Batch de {self.batch_size} concluído. "
                f"Pausa de {pause:.0f}s para proteção anti-ban...",
                "WARNING"
            )
            await asyncio.sleep(pause)
            self._batch_count = 0
            self._risk_score = max(0, self._risk_score - 10)  # Reduz risco após pausa
            return

        # Delay normal entre mensagens
        delay = self.calculate_delay()
        await asyncio.sleep(delay)

    async def safe_execute(
        self,
        coro_func: Callable[..., Awaitable[Any]],
        *args,
        max_retries: int = MAX_RETRIES,
        **kwargs
    ) -> Optional[Any]:
        """
        Executa uma corrotina com tratamento automático de erros e back-off.
        
        Trata automaticamente:
        - FloodWaitError: aguarda o tempo exigido pelo Telegram + extra
        - PeerFloodError: pausa longa e reduz velocidade
        - SlowModeWaitError: aguarda o tempo exigido
        - Outros erros: back-off exponencial com retry
        
        Retorna o resultado da corrotina ou None se falhar após retries.
        """
        attempt = 0

        while attempt < max_retries:
            try:
                result = await coro_func(*args, **kwargs)
                # Sucesso — reseta streak de erros
                self._error_streak = 0
                return result

            except FloodWaitError as e:
                wait_time = e.seconds + FLOOD_WAIT_EXTRA
                self._increase_risk(20, f"FloodWaitError: {e.seconds}s")
                self._log(
                    f"🚦 FloodWait! Telegram pediu {e.seconds}s de espera. "
                    f"Aguardando {wait_time}s...",
                    "WARNING"
                )
                await asyncio.sleep(wait_time)
                attempt += 1

            except (FloodError, PeerFloodError) as e:
                self._increase_risk(30, f"PeerFlood/Flood: {e}")
                wait_time = random.uniform(60, 120)
                self._log(
                    f"🔴 Flood detectado! Pausa de {wait_time:.0f}s. "
                    f"Risco de ban aumentado.",
                    "ERROR"
                )
                await asyncio.sleep(wait_time)
                attempt += 1

            except SlowModeWaitError as e:
                self._log(
                    f"🐢 SlowMode: aguardando {e.seconds}s...", "WARNING"
                )
                await asyncio.sleep(e.seconds + 2)
                attempt += 1

            except (ChatWriteForbiddenError, UserBannedInChannelError) as e:
                # Erro crítico — não tenta novamente
                self._log(
                    f"🚫 Sem permissão para enviar no destino: {e}", "ERROR"
                )
                self._increase_risk(50, str(e))
                return None

            except Exception as e:
                self._error_streak += 1
                backoff = (ERROR_BACKOFF_MULTIPLIER ** attempt) * 2
                backoff = min(backoff, 60)  # Máximo 60s de backoff
                self._log(
                    f"⚠️ Erro inesperado (tentativa {attempt+1}/{max_retries}): "
                    f"{type(e).__name__}: {e}. "
                    f"Back-off de {backoff:.1f}s...",
                    "WARNING"
                )
                await asyncio.sleep(backoff)
                attempt += 1

        self._log(
            f"❌ Falhou após {max_retries} tentativas. Pulando esta mídia.",
            "ERROR"
        )
        return None

    def _increase_risk(self, points: int, reason: str):
        """Aumenta o score de risco e emite alerta se necessário."""
        self._risk_score = min(100, self._risk_score + points)
        if self._risk_score >= 70:
            self._log(
                f"🔴 ALERTA DE RISCO! Score: {self._risk_score}/100 — {reason}. "
                f"Considere pausar a clonagem e mudar de conta.",
                "ERROR"
            )
        elif self._risk_score >= 40:
            self._log(
                f"🟡 Risco moderado (score {self._risk_score}/100) — {reason}.",
                "WARNING"
            )

    @property
    def risk_score(self) -> int:
        """Score de risco atual (0-100)."""
        return self._risk_score

    @property
    def total_sent(self) -> int:
        """Total de mídias enviadas."""
        return self._send_count

    def reset_batch_counter(self):
        """Reseta o contador do batch atual (usado ao mudar de job)."""
        self._batch_count = 0
