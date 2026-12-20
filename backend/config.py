import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL

BASE = Path(__file__).resolve().parent.parent

# Local: read the database settings from the .env file in the project root.
# Online (Render): the settings come from environment variables instead.
load_dotenv(BASE / ".env", override=True)


def database_uri():
    """Use DATABASE_URL if it is set (Neon / Render), else the DB_* settings."""
    url = os.getenv("DATABASE_URL")
    if url:
        url = url.replace("postgres://", "postgresql://", 1)
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    # URL.create() escapes special characters in the password safely
    return URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "islamabad_transport"),
    )


class Config:
    SQLALCHEMY_DATABASE_URI = database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}   # Neon sleeps when idle
    FRONTEND_DIR = str(BASE / "frontend")
