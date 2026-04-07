"""
MirrorClone - Script de Diagnóstico do Banco de Dados
======================================================
Execute: python debug_db.py
Mostra o estado atual do banco e testa criação de jobs.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

print("=" * 60)
print("  MirrorClone - Diagnóstico do Banco de Dados")
print("=" * 60)

try:
    from core.db import get_db
    db = get_db()
    print(f"\n✅ Banco conectado: {db.db_path}")
except Exception as e:
    print(f"\n❌ Erro ao conectar banco: {e}")
    sys.exit(1)

# ── Lista contas ──────────────────────────────────────────────
print("\n[CONTAS]")
accounts = db.get_accounts()
if accounts:
    for a in accounts:
        print(f"  #{a['id']} | {a['phone']} | status={a['status']}")
else:
    print("  (nenhuma conta cadastrada)")

# ── Lista jobs ────────────────────────────────────────────────
print("\n[JOBS]")
jobs = db.get_jobs()
if jobs:
    for j in jobs:
        print(f"  #{j['id']} | {j.get('name')} | {j['source_channel']} → {j['dest_channel']} | mode={j['mode']} | status={j['status']}")
else:
    print("  (nenhum job cadastrado)")

# ── Testa criação de job ──────────────────────────────────────
print("\n[TESTE - Criando job de diagnóstico]")
try:
    job_id = db.create_job(
        source_channel="@test_source_diag",
        dest_channel="@test_dest_diag",
        mode="history",
        name="[DIAGNÓSTICO] Job de Teste",
        batch_size=500,
        delay_base=1.2,
        delay_random=0.8,
        batch_pause_min=30,
        batch_pause_max=90,
        max_per_hour=200,
        max_parallel=3,
    )
    print(f"  ✅ Job de teste criado com ID #{job_id}")

    # Verifica se aparece na listagem
    jobs_after = db.get_jobs()
    found = any(j["id"] == job_id for j in jobs_after)
    print(f"  ✅ Job aparece na listagem: {found}")

    # Remove o job de teste
    db.delete_job(job_id)
    print(f"  ✅ Job de teste removido")

except Exception as e:
    import traceback
    print(f"  ❌ Erro ao criar job de teste: {e}")
    traceback.print_exc()

# ── Verifica estrutura da tabela ──────────────────────────────
print("\n[ESTRUTURA DA TABELA clone_jobs]")
cursor = db.conn.cursor()
cursor.execute("PRAGMA table_info(clone_jobs)")
cols = cursor.fetchall()
for col in cols:
    print(f"  col[{col['cid']}] {col['name']} ({col['type']}) default={col['dflt_value']}")

print("\n" + "=" * 60)
print("  Diagnóstico concluído!")
print("=" * 60)
