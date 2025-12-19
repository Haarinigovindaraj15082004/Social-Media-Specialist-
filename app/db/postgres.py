# app/db/postgres.py
from __future__ import annotations
import os
from typing import Optional
from dotenv import load_dotenv, dotenv_values

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Always load .env from project root (where run.py is executed)
load_dotenv()

def _get_database_url() -> Optional[str]:
    # 1) Direct URL
    url = os.getenv("DATABASE_URL")
    if url:
        return url

    # 2) Build from parts if provided
    host = os.getenv("PG_HOST")
    port = os.getenv("PG_PORT", "5432")
    db   = os.getenv("PG_DB")
    user = os.getenv("PG_USER")
    pwd  = os.getenv("PG_PASSWORD") or os.getenv("PG_PASS")

    if all([host, db, user, pwd]):
        return f"postgresql+psycopg://{user}:{pwd}@{host}:{port}/{db}"

    return None

DATABASE_URL = _get_database_url()

if not DATABASE_URL:
    # Helpful diagnostics
    vals = dotenv_values()  # reads from .env for debug only
    raise RuntimeError(
        "DATABASE_URL is not set and PG_* parts are incomplete.\n"
        "Expected either:\n"
        "  DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/soshie\n"
        "or all parts: PG_HOST, PG_DB, PG_USER, PG_PASSWORD (optional PG_PORT).\n\n"
        f"Current working directory: {os.getcwd()}\n"
        f"Found in .env: {', '.join(sorted(vals.keys()))}\n"
        "Make sure your .env is at the project root (same level as run.py) and named exactly '.env'."
    )

engine = create_engine(DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()
