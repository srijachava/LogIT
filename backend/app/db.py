from .telemetry import TimedCursor
from contextlib import contextmanager
from pathlib import Path
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from .config import DATABASE_URL

pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=12, open=False, kwargs={"row_factory": dict_row, "cursor_factory": TimedCursor})

def initialize():
    pool.open(wait=True)
    with pool.connection() as conn:
        conn.execute(Path(__file__).with_name("schema.sql").read_text())
        available = conn.execute("SELECT 1 FROM pg_available_extensions WHERE name='vector'").fetchone()
        if available:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            conn.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS embedding vector")
            conn.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS embedding_model TEXT")
            configured = conn.execute("SELECT atttypmod FROM pg_attribute WHERE attrelid='documents'::regclass AND attname='embedding'").fetchone()
            if configured["atttypmod"] != -1:
                conn.execute("ALTER TABLE documents ALTER COLUMN embedding TYPE vector")

@contextmanager
def database():
    with pool.connection() as conn:
        yield conn

def change(conn, org, kind):
    conn.execute("INSERT INTO changes(organization_id,kind) VALUES (%s,%s)", (org,kind))

def event(conn, incident, actor, kind, detail):
    conn.execute("INSERT INTO incident_events(incident_id,actor_id,kind,detail) VALUES (%s,%s,%s,%s)", (incident,actor,kind,detail))
