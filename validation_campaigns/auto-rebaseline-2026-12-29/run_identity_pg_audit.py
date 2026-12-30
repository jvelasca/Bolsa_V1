"""Ejecuta la suite A-01 de identidad PostgreSQL sobre una base aislada efímera.

Crea `bolsa_v1_audit_rebase_<runid>` (familia permitida por `_audit_pg_isolation.py`),
coincide con la nomenclatura exigida por AUTO_AUDIT_PG_DATABASE_URL, ejecuta solo
`apps/api-python/tests/test_auto_identity_audit_pg.py` con AUTO_AUDIT_PG_REQUIRED=1
y elimina la base en finally. No imprime credenciales.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path.cwd()
CAMPAIGN = ROOT / "validation_campaigns" / "auto-rebaseline-2026-12-29"
LOGS = CAMPAIGN / "logs"
ARTIFACTS = CAMPAIGN / "artifacts"
LOGS.mkdir(parents=True, exist_ok=True)
ARTIFACTS.mkdir(parents=True, exist_ok=True)


def _source_url() -> str:
    raw = re.search(r"^DATABASE_URL=(.+)$", (ROOT / ".env").read_text(encoding="utf-8"), re.M)
    if not raw:
        raise RuntimeError("DATABASE_URL no encontrado en .env")
    url = raw.group(1).strip()
    url = re.sub(r"^postgresql\+psycopg://", "postgresql://", url)
    return url.split("?", 1)[0]


source = _source_url()
prefix, _ = source.rsplit("/", 1)
admin_url = f"{prefix}/postgres"
run_id = uuid.uuid4().hex[:10]
db_name = f"bolsa_v1_audit_rebase_{run_id}"
test_url = f"{prefix}/{db_name}"


def _psycopg_connect(url: str):
    import psycopg

    return psycopg.connect(url, autocommit=True, connect_timeout=10)


def create_db() -> None:
    with _psycopg_connect(admin_url) as conn:
        conn.execute(f'CREATE DATABASE "{db_name}"')


def drop_db() -> None:
    with _psycopg_connect(admin_url) as conn:
        conn.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = %s AND pid <> pg_backend_pid()",
            (db_name,),
        )
        conn.execute(f'DROP DATABASE IF EXISTS "{db_name}"')


meta = {
    "campaignId": "auto-rebaseline-2026-12-29",
    "command": "python validation_campaigns/auto-rebaseline-2026-12-29/run_identity_pg_audit.py",
    "suite": "apps/api-python/tests/test_auto_identity_audit_pg.py",
    "isolatedDatabaseName": db_name,
    "databaseFamily": "bolsa_v1_audit*",
    "envRequired": "AUTO_AUDIT_PG_REQUIRED=1",
    "startedAtUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
    "droppedDatabase": False,
}
started = time.perf_counter()
exit_code = 1
created = False
try:
    create_db()
    created = True
    env = dict(os.environ)
    env.pop("DATABASE_URL", None)
    env.pop("BOLSA_TEST_DB_ISOLATED", None)
    env["AUTO_AUDIT_PG_DATABASE_URL"] = test_url
    env["AUTO_AUDIT_PG_REQUIRED"] = "1"
    env["BOLSA_TEST_DB_ISOLATED"] = "1"
    infra = str(ROOT / "packages" / "py" / "infrastructure" / "src")
    env["PYTHONPATH"] = infra + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    proc = subprocess.run(
        [
            "python",
            "-m",
            "pytest",
            "apps/api-python/tests/test_auto_identity_audit_pg.py",
            "-q",
            "-rs",
            "-p",
            "no:cacheprovider",
        ],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=900,
        check=False,
    )
    exit_code = proc.returncode
    (LOGS / "identity-pg-audit.out.log").write_text(proc.stdout, encoding="utf-8")
    (LOGS / "identity-pg-audit.err.log").write_text(proc.stderr, encoding="utf-8")
finally:
    if created:
        try:
            drop_db()
            meta["droppedDatabase"] = True
        except Exception as exc:  # noqa: BLE001
            meta["dropError"] = str(exc)
            exit_code = exit_code or 1
    meta["endedAtUtc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    meta["durationSeconds"] = round(time.perf_counter() - started, 2)
    meta["exitCode"] = exit_code
    (ARTIFACTS / "identity-pg-audit-meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

print(json.dumps({k: meta[k] for k in ("exitCode", "droppedDatabase", "durationSeconds")}))
sys.exit(exit_code)
