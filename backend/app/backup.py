"""Create a PostgreSQL archive, then restore into a disposable database."""
import os
import secrets
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from . import config


def backup():
    directory = Path(os.getenv("BACKUP_DIR") or Path(__file__).resolve().parents[2]/".local/backups")
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"incidentiq-{stamp}-{secrets.token_hex(3)}.dump"
    settings = conninfo_to_dict(config.DATABASE_URL)
    env = {**os.environ, **{"PG"+key.upper():value for key,value in settings.items()}}
    env["PGDATABASE"] = settings["dbname"]
    binaries = Path(os.getenv("PG_BIN") or "/opt/homebrew/opt/postgresql@17/bin")
    scratch = "incidentiq_recovery_"+secrets.token_hex(8)
    with path.open("xb") as dest:
        os.fchmod(dest.fileno(),0o600)
        subprocess.run([str(binaries/"pg_dump"),"--format=custom","--no-owner"],env=env,stdout=dest,check=True)
    with psycopg.connect(config.DATABASE_URL,autocommit=True) as source:
        source.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(scratch)))
        try:
            subprocess.run([str(binaries/"pg_restore"),"--exit-on-error","--no-owner","--no-acl",
                            "--dbname",scratch,str(path)],env=env,check=True)
            with psycopg.connect(config.DATABASE_URL,dbname=scratch) as restored:
                restored.execute("SELECT count(*) FROM incidents JOIN services ON incidents.service_id=services.id").fetchone()
                if not restored.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
                    raise RuntimeError("Restored database has no administrator.")
        finally:
            source.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(scratch)))
    return str(path)


if __name__=="__main__":
    print("Restore verified",backup())
