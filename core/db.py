"""
MirrorClone Telegram - Banco de Dados Principal
================================================
Gerencia todo o armazenamento local via SQLite3:
- Contas/sessões Telegram
- Progresso de clonagem (resume inteligente)
- Configurações de jobs (clone_jobs)
- Logs históricos de clonagem

CORREÇÕES APLICADAS (v2):
- Uso de threading.Lock() para acesso thread-safe ao SQLite
- Schema da tabela clone_jobs verificado e corrigido
- Funções de criação/leitura/atualização de jobs validadas
- Migrações de banco robustas
- Conexão única com check_same_thread=False e WAL mode
"""

import sqlite3
import json
import logging
import threading
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

from config.settings import DB_PATH, DB_VERSION

logger = logging.getLogger(__name__)


class Database:
    """Gerenciador principal do banco de dados SQLite."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.conn: Optional[sqlite3.Connection] = None
        # Lock para garantir thread-safety em operações escritas
        self._lock = threading.Lock()
        self._initialize()

    def _initialize(self):
        """Inicializa o banco e cria as tabelas necessárias."""
        # Garante que o diretório pai existe
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,  # Necessário para uso com threads/asyncio
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
        )
        self.conn.row_factory = sqlite3.Row  # Retorna linhas como dicionários
        self.conn.execute("PRAGMA journal_mode=WAL")   # Melhor performance concorrente
        self.conn.execute("PRAGMA foreign_keys=ON")    # Integridade referencial
        self.conn.execute("PRAGMA synchronous=NORMAL") # Balanço performance/segurança
        self._create_tables()
        self._migrate()
        self._ensure_clone_jobs_schema()
        logger.info(f"Banco de dados iniciado: {self.db_path}")

    def _create_tables(self):
        """Cria todas as tabelas do sistema se não existirem."""
        with self._lock:
            cursor = self.conn.cursor()

            # ----------------------------------------------------------
            # Tabela: versão do banco (para migrações futuras)
            # ----------------------------------------------------------
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS db_meta (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            cursor.execute("""
                INSERT OR IGNORE INTO db_meta (key, value) VALUES ('version', '1')
            """)

            # ----------------------------------------------------------
            # Tabela: contas Telegram (NÃO ALTERAR — funciona perfeitamente)
            # ----------------------------------------------------------
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone         TEXT    UNIQUE NOT NULL,
                    session_name  TEXT    UNIQUE NOT NULL,
                    api_id        INTEGER NOT NULL,
                    api_hash      TEXT    NOT NULL,
                    status        TEXT    DEFAULT 'offline',
                    proxy_type    TEXT,
                    proxy_host    TEXT,
                    proxy_port    INTEGER,
                    proxy_user    TEXT,
                    proxy_pass    TEXT,
                    proxy_secret  TEXT,
                    created_at    TEXT    DEFAULT (datetime('now')),
                    last_used_at  TEXT,
                    notes         TEXT
                )
            """)

            # ----------------------------------------------------------
            # Tabela: jobs de clonagem (CORRIGIDA - schema completo explícito)
            # ----------------------------------------------------------
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS clone_jobs (
                    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                    name               TEXT    NOT NULL DEFAULT '',
                    source_channel     TEXT    NOT NULL,
                    dest_channel       TEXT    NOT NULL,
                    mode               TEXT    NOT NULL DEFAULT 'history',
                    batch_size         INTEGER NOT NULL DEFAULT 500,
                    delay_base         REAL    NOT NULL DEFAULT 1.2,
                    delay_random       REAL    NOT NULL DEFAULT 0.8,
                    batch_pause_min    INTEGER NOT NULL DEFAULT 30,
                    batch_pause_max    INTEGER NOT NULL DEFAULT 90,
                    max_parallel       INTEGER NOT NULL DEFAULT 3,
                    max_per_hour       INTEGER NOT NULL DEFAULT 200,
                    filter_date_from   TEXT,
                    filter_date_to     TEXT,
                    status             TEXT    NOT NULL DEFAULT 'idle',
                    last_message_id    INTEGER NOT NULL DEFAULT 0,
                    total_sent         INTEGER NOT NULL DEFAULT 0,
                    total_found        INTEGER NOT NULL DEFAULT 0,
                    total_skipped      INTEGER NOT NULL DEFAULT 0,
                    error_count        INTEGER NOT NULL DEFAULT 0,
                    created_at         TEXT    DEFAULT (datetime('now')),
                    started_at         TEXT,
                    completed_at       TEXT,
                    extra_config       TEXT    DEFAULT '{}'
                )
            """)

            # ----------------------------------------------------------
            # Tabela: logs de execução por job
            # ----------------------------------------------------------
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS clone_logs (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id      INTEGER REFERENCES clone_jobs(id) ON DELETE CASCADE,
                    level       TEXT    NOT NULL DEFAULT 'INFO',
                    message     TEXT    NOT NULL,
                    created_at  TEXT    DEFAULT (datetime('now'))
                )
            """)

            # Índice para busca rápida de logs por job
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_clone_logs_job_id
                ON clone_logs(job_id)
            """)

            # ----------------------------------------------------------
            # Tabela: configurações globais da aplicação
            # ----------------------------------------------------------
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS app_settings (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)

            # Insere configurações padrão se não existirem
            defaults = [
                ("theme",        "dark"),
                ("api_id",       ""),
                ("api_hash",     ""),
                ("max_retries",  "5"),
                ("flood_extra",  "10"),
                ("stealth_mode", "0"),
                ("log_level",    "INFO"),
                ("max_log_lines","2000"),
            ]
            cursor.executemany(
                "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
                defaults
            )

            self.conn.commit()
            logger.debug("Tabelas criadas/verificadas com sucesso.")

    def _migrate(self):
        """Executa migrações de banco de dados quando necessário."""
        with self._lock:
            cursor = self.conn.cursor()
            cursor.execute("SELECT value FROM db_meta WHERE key='version'")
            row = cursor.fetchone()
            current_version = int(row["value"]) if row else 0

            if current_version < DB_VERSION:
                logger.info(f"Migrando banco de v{current_version} para v{DB_VERSION}...")

                # Migração v1 → v2: adiciona colunas faltantes em clone_jobs
                if current_version < 2:
                    self._safe_add_column(cursor, "clone_jobs", "extra_config", "TEXT DEFAULT '{}'")
                    self._safe_add_column(cursor, "clone_jobs", "batch_pause_min", "INTEGER NOT NULL DEFAULT 30")
                    self._safe_add_column(cursor, "clone_jobs", "batch_pause_max", "INTEGER NOT NULL DEFAULT 90")
                    self._safe_add_column(cursor, "clone_jobs", "max_parallel", "INTEGER NOT NULL DEFAULT 3")
                    self._safe_add_column(cursor, "clone_jobs", "max_per_hour", "INTEGER NOT NULL DEFAULT 200")
                    self._safe_add_column(cursor, "clone_jobs", "total_skipped", "INTEGER NOT NULL DEFAULT 0")
                    self._safe_add_column(cursor, "clone_jobs", "error_count", "INTEGER NOT NULL DEFAULT 0")
                    self._safe_add_column(cursor, "clone_logs", "level", "TEXT NOT NULL DEFAULT 'INFO'")
                    logger.info("Migração v1→v2 concluída.")

                cursor.execute(
                    "UPDATE db_meta SET value=? WHERE key='version'",
                    (str(DB_VERSION),)
                )
                self.conn.commit()

    def _safe_add_column(self, cursor, table: str, column: str, definition: str):
        """Adiciona uma coluna se ela não existir (migração segura)."""
        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            logger.debug(f"Coluna '{column}' adicionada à tabela '{table}'.")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e).lower():
                pass  # Coluna já existe — ok
            else:
                logger.warning(f"Erro ao adicionar coluna '{column}': {e}")

    def _ensure_clone_jobs_schema(self):
        """
        Garante (sempre, independentemente da versão) que a tabela clone_jobs
        possui todas as colunas mínimas exigidas pela GUI e pelo cloner.

        Isso corrige bases antigas/parciais onde o botão "Salvar Job" parecia
        não funcionar por falha de INSERT/UPDATE em colunas ausentes.
        """
        required_columns = {
            "name": "TEXT NOT NULL DEFAULT ''",
            "source_channel": "TEXT NOT NULL DEFAULT ''",
            "dest_channel": "TEXT NOT NULL DEFAULT ''",
            "mode": "TEXT NOT NULL DEFAULT 'history'",
            "batch_size": "INTEGER NOT NULL DEFAULT 500",
            "delay_base": "REAL NOT NULL DEFAULT 1.2",
            "delay_random": "REAL NOT NULL DEFAULT 0.8",
            "batch_pause_min": "INTEGER NOT NULL DEFAULT 30",
            "batch_pause_max": "INTEGER NOT NULL DEFAULT 90",
            "max_parallel": "INTEGER NOT NULL DEFAULT 3",
            "max_per_hour": "INTEGER NOT NULL DEFAULT 200",
            "filter_date_from": "TEXT",
            "filter_date_to": "TEXT",
            "status": "TEXT NOT NULL DEFAULT 'idle'",
            "last_message_id": "INTEGER NOT NULL DEFAULT 0",
            "total_sent": "INTEGER NOT NULL DEFAULT 0",
            "total_found": "INTEGER NOT NULL DEFAULT 0",
            "total_skipped": "INTEGER NOT NULL DEFAULT 0",
            "error_count": "INTEGER NOT NULL DEFAULT 0",
            "created_at": "TEXT",
            "started_at": "TEXT",
            "completed_at": "TEXT",
            "extra_config": "TEXT DEFAULT '{}'",
        }

        with self._lock:
            cursor = self.conn.cursor()
            cursor.execute("PRAGMA table_info(clone_jobs)")
            existing = {row["name"] for row in cursor.fetchall()}

            missing = [col for col in required_columns.keys() if col not in existing]
            if not missing:
                return

            logger.warning(
                "Schema de clone_jobs incompleto detectado. "
                f"Aplicando auto-reparo em colunas: {missing}"
            )
            for col in missing:
                self._safe_add_column(cursor, "clone_jobs", col, required_columns[col])
            self.conn.commit()
            logger.info("Auto-reparo de schema clone_jobs concluído com sucesso.")

    def close(self):
        """Fecha a conexão com o banco."""
        if self.conn:
            self.conn.close()
            logger.info("Conexão com banco de dados fechada.")

    # ==============================================================
    # OPERAÇÕES DE CONTAS (NÃO ALTERAR — funciona perfeitamente)
    # ==============================================================

    def add_account(
        self, phone: str, session_name: str, api_id: int, api_hash: str,
        proxy_type: str = None, proxy_host: str = None, proxy_port: int = None,
        proxy_user: str = None, proxy_pass: str = None, proxy_secret: str = None,
        notes: str = None
    ) -> int:
        """Adiciona uma nova conta ao banco. Retorna o ID gerado."""
        with self._lock:
            cursor = self.conn.cursor()
            cursor.execute("""
                INSERT INTO accounts
                    (phone, session_name, api_id, api_hash, proxy_type,
                     proxy_host, proxy_port, proxy_user, proxy_pass, proxy_secret, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                phone, session_name, api_id, api_hash, proxy_type,
                proxy_host, proxy_port, proxy_user, proxy_pass, proxy_secret, notes
            ))
            self.conn.commit()
            return cursor.lastrowid

    def get_accounts(self) -> List[Dict]:
        """Retorna todas as contas cadastradas."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM accounts ORDER BY id ASC")
        return [dict(row) for row in cursor.fetchall()]

    def get_account(self, account_id: int) -> Optional[Dict]:
        """Retorna uma conta pelo ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM accounts WHERE id=?", (account_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def update_account_status(self, account_id: int, status: str):
        """Atualiza o status de uma conta (online/offline/banned/error)."""
        with self._lock:
            self.conn.execute(
                "UPDATE accounts SET status=?, last_used_at=datetime('now') WHERE id=?",
                (status, account_id)
            )
            self.conn.commit()

    def delete_account(self, account_id: int):
        """Remove uma conta do banco."""
        with self._lock:
            self.conn.execute("DELETE FROM accounts WHERE id=?", (account_id,))
            self.conn.commit()

    # ==============================================================
    # OPERAÇÕES DE JOBS (CORRIGIDAS E VALIDADAS)
    # ==============================================================

    def create_job(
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
        extra_config: dict = None,
    ) -> int:
        """
        Cria um novo job de clonagem com parâmetros explícitos.
        Retorna o ID gerado.

        Todos os parâmetros têm valores padrão seguros.
        A função é totalmente thread-safe via _lock.
        """
        if not name:
            name = f"{source_channel} → {dest_channel}"

        extra = json.dumps(extra_config or {})

        with self._lock:
            cursor = self.conn.cursor()
            cursor.execute("""
                INSERT INTO clone_jobs (
                    name, source_channel, dest_channel, mode,
                    batch_size, delay_base, delay_random,
                    batch_pause_min, batch_pause_max,
                    max_parallel, max_per_hour,
                    filter_date_from, filter_date_to,
                    extra_config, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'idle')
            """, (
                name, source_channel, dest_channel, mode,
                batch_size, delay_base, delay_random,
                batch_pause_min, batch_pause_max,
                max_parallel, max_per_hour,
                filter_date_from, filter_date_to,
                extra,
            ))
            self.conn.commit()
            new_id = cursor.lastrowid
            logger.info(f"Job #{new_id} criado: {name!r} | {source_channel} → {dest_channel}")
            return new_id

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
        extra_config: dict = None,
        job_id: Optional[int] = None,
    ) -> int:
        """
        API unificada para salvar jobs.

        - Se job_id for informado e existir no banco, atualiza.
        - Caso contrário, cria um novo job e retorna o novo ID.

        Mantém retrocompatibilidade com a estrutura que já estava funcionando
        nas interfaces existentes (create/update separados).
        """
        if job_id:
            # Atualização de job existente
            updated = self.update_job(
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
            )
            if updated:
                logger.info(f"Job #{job_id} atualizado via save_job().")
                return int(job_id)

            # Se não encontrou para atualizar, cai no create (estado limpo)
            logger.warning(
                f"save_job(): job_id #{job_id} não encontrado. "
                f"Criando novo job."
            )

        # Criação de novo job
        return self.create_job(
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
            extra_config=extra_config,
        )

    def update_job(
        self,
        job_id: int,
        name: str,
        source_channel: str,
        dest_channel: str,
        mode: str,
        batch_size: int,
        delay_base: float,
        delay_random: float,
        batch_pause_min: int,
        batch_pause_max: int,
        max_per_hour: int,
        max_parallel: int,
        filter_date_from: str = None,
        filter_date_to: str = None,
    ) -> bool:
        """
        Atualiza todos os campos editáveis de um job existente.
        Retorna True se a atualização foi bem-sucedida.
        """
        with self._lock:
            cursor = self.conn.cursor()
            cursor.execute("""
                UPDATE clone_jobs SET
                    name              = ?,
                    source_channel    = ?,
                    dest_channel      = ?,
                    mode              = ?,
                    batch_size        = ?,
                    delay_base        = ?,
                    delay_random      = ?,
                    batch_pause_min   = ?,
                    batch_pause_max   = ?,
                    max_per_hour      = ?,
                    max_parallel      = ?,
                    filter_date_from  = ?,
                    filter_date_to    = ?
                WHERE id = ?
            """, (
                name, source_channel, dest_channel, mode,
                batch_size, delay_base, delay_random,
                batch_pause_min, batch_pause_max,
                max_per_hour, max_parallel,
                filter_date_from, filter_date_to,
                job_id,
            ))
            self.conn.commit()
            affected = cursor.rowcount
            if affected > 0:
                logger.info(f"Job #{job_id} atualizado: {name!r}")
                return True
            else:
                logger.warning(f"Job #{job_id} não encontrado para atualização.")
                return False

    def get_jobs(self) -> List[Dict]:
        """Retorna todos os jobs em ordem decrescente de criação."""
        cursor = self.conn.cursor()
        try:
            cursor.execute("SELECT * FROM clone_jobs ORDER BY created_at DESC")
        except sqlite3.OperationalError:
            # Compatibilidade com bancos legados sem coluna created_at.
            cursor.execute("SELECT * FROM clone_jobs ORDER BY id DESC")
        rows = cursor.fetchall()
        jobs = [dict(row) for row in rows]

        # Hardening: garante chaves mínimas para a GUI mesmo em bases antigas.
        for job in jobs:
            if "status" not in job or not job.get("status"):
                job["status"] = "idle"
            if "mode" not in job or not job.get("mode"):
                job["mode"] = "history"
            if "name" not in job or job.get("name") is None:
                src = job.get("source_channel", "") or ""
                dst = job.get("dest_channel", "") or ""
                job["name"] = f"{src} → {dst}".strip(" →")

        return jobs

    # Alias de compatibilidade solicitado pelo fluxo da GUI antiga.
    # Mantém nome mais semântico para camadas de apresentação.
    def load_jobs(self) -> List[Dict]:
        """Alias para get_jobs()."""
        return self.get_jobs()

    def get_job(self, job_id: int) -> Optional[Dict]:
        """Retorna um job pelo ID."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM clone_jobs WHERE id=?", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

    def update_job_status(self, job_id: int, status: str, **kwargs):
        """Atualiza o status de um job e campos adicionais."""
        fields = ["status=?"]
        values = [status]

        for key, val in kwargs.items():
            fields.append(f"{key}=?")
            values.append(val)

        if status == "running" and "started_at" not in kwargs:
            fields.append("started_at=datetime('now')")
        elif status in ("completed", "error") and "completed_at" not in kwargs:
            fields.append("completed_at=datetime('now')")

        values.append(job_id)
        sql = f"UPDATE clone_jobs SET {', '.join(fields)} WHERE id=?"

        with self._lock:
            self.conn.execute(sql, values)
            self.conn.commit()

    def update_job_progress(
        self, job_id: int, last_message_id: int,
        total_sent: int, total_found: int,
        total_skipped: int = 0, error_count: int = 0
    ):
        """Atualiza o progresso de um job (chamado frequentemente durante clonagem)."""
        with self._lock:
            self.conn.execute("""
                UPDATE clone_jobs
                SET last_message_id=?, total_sent=?, total_found=?,
                    total_skipped=?, error_count=?
                WHERE id=?
            """, (
                last_message_id, total_sent, total_found,
                total_skipped, error_count, job_id
            ))
            self.conn.commit()

    def delete_job(self, job_id: int):
        """Remove um job e todos seus logs (via CASCADE)."""
        with self._lock:
            self.conn.execute("DELETE FROM clone_logs WHERE job_id=?", (job_id,))
            self.conn.execute("DELETE FROM clone_jobs WHERE id=?", (job_id,))
            self.conn.commit()
            logger.info(f"Job #{job_id} removido.")

    # Alias explícito para clareza no fluxo de UI
    def remove_job(self, job_id: int):
        """Alias para delete_job()."""
        return self.delete_job(job_id)

    # ==============================================================
    # OPERAÇÕES DE LOG
    # ==============================================================

    def add_log(self, job_id: int, message: str, level: str = "INFO"):
        """Adiciona uma entrada de log para um job."""
        with self._lock:
            self.conn.execute(
                "INSERT INTO clone_logs (job_id, level, message) VALUES (?, ?, ?)",
                (job_id, level, message)
            )
            self.conn.commit()

    def get_logs(
        self, job_id: int, limit: int = 500, level: str = None
    ) -> List[Dict]:
        """Retorna logs de um job, opcionalmente filtrados por nível."""
        cursor = self.conn.cursor()
        if level:
            cursor.execute(
                "SELECT * FROM clone_logs WHERE job_id=? AND level=? "
                "ORDER BY created_at DESC LIMIT ?",
                (job_id, level, limit)
            )
        else:
            cursor.execute(
                "SELECT * FROM clone_logs WHERE job_id=? "
                "ORDER BY created_at DESC LIMIT ?",
                (job_id, limit)
            )
        return [dict(row) for row in cursor.fetchall()]

    # ==============================================================
    # CONFIGURAÇÕES GLOBAIS
    # ==============================================================

    def get_setting(self, key: str, default: Any = None) -> Any:
        """Retorna uma configuração global."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT value FROM app_settings WHERE key=?", (key,))
        row = cursor.fetchone()
        if row:
            return row["value"]
        return default

    def set_setting(self, key: str, value: Any):
        """Salva uma configuração global."""
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)",
                (key, str(value))
            )
            self.conn.commit()

    def get_all_settings(self) -> Dict[str, str]:
        """Retorna todas as configurações globais."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT key, value FROM app_settings")
        return {row["key"]: row["value"] for row in cursor.fetchall()}


# ================================================================
# Instância global (singleton) do banco
# ================================================================
_db_instance: Optional[Database] = None
_db_lock = threading.Lock()


def get_db() -> Database:
    """
    Retorna a instância global do banco de dados (singleton thread-safe).
    Cria a instância na primeira chamada.
    """
    global _db_instance
    if _db_instance is None:
        with _db_lock:
            if _db_instance is None:  # Double-check locking
                _db_instance = Database()
    return _db_instance
