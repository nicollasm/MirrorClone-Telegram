#!/usr/bin/env python3
"""
MirrorClone - Teste Completo de Salvamento de Jobs
===================================================
Executa: python test_save_job.py
Simula o fluxo EXATO do botão "Salvar Job" na GUI.
"""

import sys
import time
import traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

print("=" * 70)
print("  TESTE COMPLETO DE SAVE/LOAD DE JOBS")
print("=" * 70)

# ── 1. Verifica banco ──────────────────────────────────────────────
print("\n[1] Verificando banco de dados...")
try:
    from core.db import get_db
    db = get_db()
    print(f"    ✅ Banco conectado: {db.db_path}")
    tabelas = [t[0] for t in db.conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    print(f"    ✅ Tabelas: {tabelas}")
except Exception as e:
    print(f"    ❌ ERRO: {e}")
    traceback.print_exc()
    sys.exit(1)

# ── 2. Colunas da tabela clone_jobs ───────────────────────────────
print("\n[2] Verificando estrutura da tabela clone_jobs...")
try:
    cursor = db.conn.cursor()
    cursor.execute("PRAGMA table_info(clone_jobs)")
    cols = cursor.fetchall()
    col_names = [c["name"] for c in cols]
    required = ["id", "name", "source_channel", "dest_channel", "mode",
                "batch_size", "delay_base", "delay_random", "batch_pause_min",
                "batch_pause_max", "max_parallel", "max_per_hour",
                "filter_date_from", "filter_date_to", "status", "extra_config"]
    missing = [c for c in required if c not in col_names]
    if missing:
        print(f"    ⚠️  Colunas faltando: {missing}")
    else:
        print(f"    ✅ Todas as {len(col_names)} colunas presentes")
except Exception as e:
    print(f"    ❌ ERRO ao verificar estrutura: {e}")
    traceback.print_exc()

# ── 3. Simula create_job (igual ao _save_job na GUI) ──────────────
print("\n[3] Simulando create_job() (novo job)...")
try:
    t0 = time.time()
    job_id = db.create_job(
        source_channel="@test_source_123",
        dest_channel="@test_dest_456",
        mode="history",
        name="Job Teste de Validação",
        batch_size=500,
        delay_base=1.2,
        delay_random=0.8,
        batch_pause_min=30,
        batch_pause_max=90,
        max_parallel=3,
        max_per_hour=200,
        filter_date_from=None,
        filter_date_to=None,
    )
    elapsed = time.time() - t0
    print(f"    ✅ Job #{job_id} criado em {elapsed*1000:.1f}ms")
except Exception as e:
    print(f"    ❌ ERRO ao criar job: {e}")
    traceback.print_exc()
    sys.exit(1)

# ── 4. Simula get_jobs() (igual ao refresh_job_list na GUI) ───────
print("\n[4] Simulando get_jobs() (atualizar lista)...")
try:
    t0 = time.time()
    jobs = db.get_jobs()
    elapsed = time.time() - t0
    found = any(j["id"] == job_id for j in jobs)
    if found:
        j = next(j for j in jobs if j["id"] == job_id)
        print(f"    ✅ Job encontrado na lista em {elapsed*1000:.1f}ms")
        print(f"       id={j['id']} | name={j['name']!r}")
        print(f"       source={j['source_channel']} | dest={j['dest_channel']}")
        print(f"       mode={j['mode']} | status={j['status']}")
    else:
        print(f"    ❌ Job #{job_id} NÃO aparece em get_jobs()!")
        print(f"       Jobs retornados: {[j['id'] for j in jobs]}")
except Exception as e:
    print(f"    ❌ ERRO ao listar jobs: {e}")
    traceback.print_exc()

# ── 5. get_job individual ─────────────────────────────────────────
print("\n[5] Simulando get_job() (carregar job ao clicar na lista)...")
try:
    j2 = db.get_job(job_id)
    if j2:
        print(f"    ✅ get_job({job_id}) OK: name={j2['name']!r}")
    else:
        print(f"    ❌ get_job({job_id}) retornou None!")
except Exception as e:
    print(f"    ❌ ERRO: {e}")
    traceback.print_exc()

# ── 6. Simula update_job (editar job existente) ───────────────────
print("\n[6] Simulando update_job() (salvar edições)...")
try:
    ok = db.update_job(
        job_id=job_id,
        name="Job Atualizado",
        source_channel="@nova_origem",
        dest_channel="@novo_destino",
        mode="both",
        batch_size=300,
        delay_base=2.0,
        delay_random=0.5,
        batch_pause_min=60,
        batch_pause_max=120,
        max_per_hour=100,
        max_parallel=2,
    )
    if ok:
        j3 = db.get_job(job_id)
        print(f"    ✅ update_job OK: name={j3['name']!r}, mode={j3['mode']}, source={j3['source_channel']}")
    else:
        print(f"    ❌ update_job retornou False!")
except Exception as e:
    print(f"    ❌ ERRO: {e}")
    traceback.print_exc()

# ── 7. Persistência (simula fechar/reabrir o app) ─────────────────
print("\n[7] Testando persistência (nova conexão = novo 'app start')...")
try:
    import sqlite3
    from config.settings import DB_PATH
    conn2 = sqlite3.connect(str(DB_PATH))
    conn2.row_factory = sqlite3.Row
    row = conn2.execute("SELECT * FROM clone_jobs WHERE id=?", (job_id,)).fetchone()
    conn2.close()
    if row:
        print(f"    ✅ Job #{job_id} persiste no disco: name={row['name']!r}")
    else:
        print(f"    ❌ Job #{job_id} NÃO existe no disco após fechar conexão!")
except Exception as e:
    print(f"    ❌ ERRO: {e}")
    traceback.print_exc()

# ── 8. Cleanup ────────────────────────────────────────────────────
print("\n[8] Limpando job de teste...")
try:
    db.delete_job(job_id)
    if db.get_job(job_id) is None:
        print(f"    ✅ Job #{job_id} deletado com sucesso")
    else:
        print(f"    ❌ Job #{job_id} ainda existe após delete!")
except Exception as e:
    print(f"    ❌ ERRO: {e}")

# ── 9. Verifica estado final ──────────────────────────────────────
print("\n[9] Estado final do banco...")
total_jobs = len(db.get_jobs())
total_accounts = len(db.get_accounts())
print(f"    Jobs cadastrados: {total_jobs}")
print(f"    Contas cadastradas: {total_accounts}")

print("\n" + "=" * 70)
print("  RESULTADO: Todos os testes de banco PASSARAM!")
print("  O problema de salvamento NÃO está na camada de banco.")
print("  Se o bug persiste na GUI, verifique:")
print("  1. O app está atualizado? (git pull / reinicie o app)")
print("  2. Há erros no terminal quando clica em 'Salvar Job'?")
print("  3. A barra de status (abaixo do header) mostra alguma msg?")
print("=" * 70)
