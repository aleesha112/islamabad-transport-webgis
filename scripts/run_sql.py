"""Run a .sql file on the database.   Usage:  python scripts/run_sql.py database/01_schema.sql
Uses DATABASE_URL if it is set (Neon), otherwise the DB_* settings in .env."""
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env", override=True)

if len(sys.argv) != 2:
    raise SystemExit("Usage: python scripts/run_sql.py <file.sql>")

url = os.getenv("DATABASE_URL")
if url:
    conn = psycopg.connect(url, autocommit=True)
else:
    conn = psycopg.connect(host=os.getenv("DB_HOST", "localhost"), port=os.getenv("DB_PORT", "5432"),
                           dbname=os.getenv("DB_NAME", "islamabad_transport"),
                           user=os.getenv("DB_USER", "postgres"),
                           password=os.getenv("DB_PASSWORD", ""), autocommit=True)
with conn:
    conn.execute(Path(sys.argv[1]).read_text(encoding="utf-8"))
print("Done:", sys.argv[1])
