"""
MirrorClone Telegram - Gerenciador de Jobs
==========================================
Wrapper dedicado para operações de jobs (persistência e listagem),
mantendo uma API limpa para a GUI e mantendo total compatibilidade
com a estrutura de banco já existente em core.db.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from core.db import get_db


class JobManager:
    """Camada de serviço para jobs (CRUD) com nomes de API explícitos."""

    def __init__(self):
        self.db = get_db()

    # ---------- READ ----------
    def load_jobs(self) -> List[Dict]:
        """Carrega todos os jobs em ordem decrescente de criação."""
        return self.db.get_jobs()

    def load_job(self, job_id: int) -> Optional[Dict]:
        """Carrega um job pelo ID."""
        return self.db.get_job(job_id)

    # ---------- WRITE ----------
    def save_job(
        self,
        source_channel: str,
        dest_channel: str,
        mode: str = "history",
        name: str = None,
        batch_size: int = 500,
        delay_base: float = 1.2,
        delay_random: float = 0.8,
        batch_pause_min: int = 30,
        batch_pause_max: int = 90,
        max_parallel: int = 3,
        max_per_hour: int = 200,
        filter_date_from: str = None,
        filter_date_to: str = None,
        job_id: Optional[int] = None,
    ) -> int:
        """
        Salva/atualiza job.
        Retorna ID do job persistido.
        """
        if job_id:
            if self.db.update_job(
                job_id=job_id,
                name=name or f"{source_channel} → {dest_channel}",
                source_channel=source_channel,
                dest_channel=dest_channel,
                mode=mode,
                batch_size=batch_size,
                delay_base=delay_base,
                delay_random=delay_random,
                batch_pause_min=batch_pause_min,
                batch_pause_max=batch_pause_max,
                max_per_hour=max_per_hour,
                max_parallel=max_parallel,
                filter_date_from=filter_date_from,
                filter_date_to=filter_date_to,
            ):
                return job_id

        # Caso não exista ou não atualize, cria novo
        return self.db.create_job(
            source_channel=source_channel,
            dest_channel=dest_channel,
            mode=mode,
            name=name,
            batch_size=batch_size,
            delay_base=delay_base,
            delay_random=delay_random,
            batch_pause_min=batch_pause_min,
            batch_pause_max=batch_pause_max,
            max_parallel=max_parallel,
            max_per_hour=max_per_hour,
            filter_date_from=filter_date_from,
            filter_date_to=filter_date_to,
        )

    def delete_job(self, job_id: int):
        """Remove um job do histórico."""
        self.db.delete_job(job_id)


_job_manager: Optional[JobManager] = None


def get_job_manager() -> JobManager:
    """Retorna instância singleton do JobManager."""
    global _job_manager
    if _job_manager is None:
        _job_manager = JobManager()
    return _job_manager
