"""
MirrorClone Telegram - Banco de Dados Principal
================================================
Gerencia todo o armazenamento local via SQLite3:
- Contas/sessões Telegram
- Progresso de clonagem (resume inteligente)
- Configurações de jobs
- Logs históricos de clonagem
"""

import sqlite3
import json
import logging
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
        self._initialize()

    def _initialize(self):
        """Inicializa o banco e cria as tabelas necessárias."""
        self.conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,  # Necessário para uso com threads/asyncio
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
        )
        self.conn.row_factory = sqlite3.Row  # Retorna dicionários
        self.conn.execute("PRAGMA journal_mode=WAL")  # Melhor performance concorrente
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._create_tables()
        self._migrate()
        logger.info(f"Banco de dados iniciado: {self.db_path}")

    def _create_tables(self):
        """Cria todas as tabelas do sistema."""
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

        # Insere versão inicial se não existir
        cursor.execute("""
            INSERT OR IGNORE INTO db_meta (key, value) VALUES ('version', '1')
        """)

        # ----------------------------------------------------------
        # Tabela: contas Telegram
        # ----------------------------------------------------------
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                phone         TEXT    UNIQUE NOT NULL,
                session_name  TEXT    UNIQUE NOT NULL,
                api_id        INTEGER NOT NULL,
                api_hash      TEXT    NOT NULL,
                status        TEXT    DEFAULT 'offline',  -- online, offline, banned, error
                proxy_type    TEXT,                       -- socks5, mtproxy, none
                proxy_host    TEXT,
                proxy_port    INTEGER,
                proxy_user    TEXT,
                proxy_pass    TEXT,
                proxy_secret  TEXT,                       -- Para MTProxy
                created_at    TEXT    DEFAULT (datetime('now')),
                last_used_at  TEXT,
                notes         TEXT
            )
        """)

        # ----------------------------------------------------------
        # Tabela: jobs de clonagem
        # ----------------------------------------------------------
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clone_jobs (
                id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                name               TEXT,
                source_channel     TEXT    NOT NULL,
                dest_channel       TEXT    NOT NULL,
                mode               TEXT    DEFAULT 'history', -- history, live, both
                batch_size         INTEGER DEFAULT 500,
                delay_base         REAL    DEFAULT 1.2,
                delay_random       REAL    DEFAULT 0.8,
                batch_pause_min    INTEGER DEFAULT 30,
                batch_pause_max    INTEGER DEFAULT 90,
                max_parallel       INTEGER DEFAULT 3,
                max_per_hour       INTEGER DEFAULT 200,
                filter_date_from   TEXT,
                filter_date_to     TEXT,
                status             TEXT    DEFAULT 'idle', -- idle, running, paused, completed, error
                last_message_id    INTEGER DEFAULT 0,
                total_sent         INTEGER DEFAULT 0,
                total_found        INTEGER DEFAULT 0,
                total_skipped      INTEGER DEFAULT 0,
                error_count        INTEGER DEFAULT 0,
                created_at         TEXT    DEFAULT (datetime('now')),
                started_at         TEXT,
                completed_at       TEXT,
                extra_config       TEXT    -- JSON com configurações extras
            )
        """)

        # ----------------------------------------------------------
        # Tabela: logs de execução
        # ----------------------------------------------------------
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clone_logs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id      INTEGER REFERENCES clone_jobs(id),
                level       TEXT    DEFAULT 'INFO', -- INFO, WARNING, ERROR, SUCCESS
                message     TEXT    NOT NULL,
                created_at  TEXT    DEFAULT (datetime('now'))
            )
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

        # Insere configurações padrão
        defaults = [
            ("theme", "dark"),
            ("api_id", ""),
            ("api_hash", ""),
        ]
        cursor.executemany(
            "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
            defaults
        )

        self.conn.commit()
        logger.debug("Tabelas criadas/verificadas com sucesso.")

    def _migrate(self):
        """Executa migrações de banco de dados quando necessário."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT value FROM db_meta WHERE key='version'")
        row = cursor.fetchone()
        current_version = int(row["value"]) if row else 0

        if current_version < DB_VERSION:
            logger.info(f"Migrando banco de v{current_version} para v{DB_VERSION}...")
            # Futuras migrações aqui
            cursor.execute(
                "UPDATE db_meta SET value=? WHERE key='version'",
                (str(DB_VERSION),)
            )
            self.conn.commit()

    def close(self):
        """Fecha a conexão com o banco."""
        if self.conn:
            self.conn.close()
            logger.info("Conexão com banco de dados fechada.")

    # ==============================================================
    # OPERAÇÕES DE CONTAS
    # ==============================================================

    def add_account(
        self, phone: str, session_name: str, api_id: int, api_hash: str,
        proxy_type: str = None, proxy_host: str = None, proxy_port: int = None,
        proxy_user: str = None, proxy_pass: str = None, proxy_secret: str = None,
        notes: str = None
    ) -> int:
        """Adiciona uma nova conta ao banco. Retorna o ID gerado."""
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
        self.conn.execute(
            "UPDATE accounts SET status=?, last_used_at=datetime('now') WHERE id=?",
            (status, account_id)
        )
        self.conn.commit()

    def delete_account(self, account_id: int):
        """Remove uma conta do banco."""
        self.conn.execute("DELETE FROM accounts WHERE id=?", (account_id,))
        self.conn.commit()

    # ==============================================================
    # OPERAÇÕES DE JOBS
    # ==============================================================

    def create_job(
        self, source_channel: str, dest_channel: str,
        mode: str = "history", name: str = None, **kwargs
    ) -> int:
        """Cria um novo job de clonagem. Retorna o ID gerado."""
        cursor = self.conn.cursor()
        extra_config = json.dumps(kwargs.pop("extra_config", {}))
        name = name or f"{source_channel} → {dest_channel}"

        cursor.execute("""
            INSERT INTO clone_jobs
                (name, source_channel, dest_channel, mode,
                 batch_size, delay_base, delay_random,
                 batch_pause_min, batch_pause_max, max_parallel,
                 max_per_hour, filter_date_from, filter_date_to, extra_config)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            name, source_channel, dest_channel, mode,
            kwargs.get("batch_size", 500),
            kwargs.get("delay_base", 1.2),
            kwargs.get("delay_random", 0.8),
            kwargs.get("batch_pause_min", 30),
            kwargs.get("batch_pause_max", 90),
            kwargs.get("max_parallel", 3),
            kwargs.get("max_per_hour", 200),
            kwargs.get("filter_date_from"),
            kwargs.get("filter_date_to"),
            extra_config,
        ))
        self.conn.commit()
        return cursor.lastrowid

    def get_jobs(self) -> List[Dict]:
        """Retorna todos os jobs."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM clone_jobs ORDER BY created_at DESC")
        return [dict(row) for row in cursor.fetchall()]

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
        self.conn.execute(sql, values)
        self.conn.commit()

    def update_job_progress(
        self, job_id: int, last_message_id: int,
        total_sent: int, total_found: int,
        total_skipped: int = 0, error_count: int = 0
    ):
        """Atualiza o progresso de um job (chamado frequentemente)."""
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
        """Remove um job e seus logs."""
        self.conn.execute("DELETE FROM clone_logs WHERE job_id=?", (job_id,))
        self.conn.execute("DELETE FROM clone_jobs WHERE id=?", (job_id,))
        self.conn.commit()

    # ==============================================================
    # OPERAÇÕES DE LOG
    # ==============================================================

    def add_log(self, job_id: int, message: str, level: str = "INFO"):
        """Adiciona uma entrada de log para um job."""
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


# Instância global (singleton) do banco
_db_instance: Optional[Database] = None


def get_db() -> Database:
    """Retorna a instância global do banco de dados."""
    global _db_instance
    if _db_instance is None:
        _db_instance = Database()
    return _db_instance
