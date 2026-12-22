"""Alembic round-trip on a disposable database (Sec 24.4)."""

import uuid
from pathlib import Path

import psycopg
import pytest
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url

from alembic import command
from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _admin_dsn(database: str) -> str:
    url = make_url(get_settings().database_url).set(
        drivername="postgresql", database=database
    )
    return url.render_as_string(hide_password=False)


def _database_exists(name: str) -> bool:
    with psycopg.connect(_admin_dsn("postgres"), autocommit=True) as conn:
        row = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
    return row is not None


@pytest.fixture
def temporary_database():
    name = f"socratic_agent_migration_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(_admin_dsn("postgres"), autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    try:
        yield name
    finally:
        with psycopg.connect(_admin_dsn("postgres"), autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _config(database: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", _admin_dsn(database))
    return cfg


def test_alembic_upgrade_check_downgrade_upgrade(temporary_database):
    database = temporary_database
    cfg = _config(database)

    command.upgrade(cfg, "head")
    command.check(cfg)

    engine = create_engine(_admin_dsn(database))
    try:
        tables = set(inspect(engine).get_table_names())
        assert {"users", "subjects", "learning_sessions", "messages", "alembic_version"} <= tables
        with engine.connect() as conn:
            unprotected = conn.exec_driver_sql(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity"
            ).scalars().all()
            assert not unprotected
            assert conn.exec_driver_sql("SELECT count(*) FROM subjects").scalar_one() == 6
    finally:
        engine.dispose()

    command.downgrade(cfg, "base")
    engine = create_engine(_admin_dsn(database))
    try:
        remaining = set(inspect(engine).get_table_names())
        # Alembic keeps its empty version table after downgrading to base.
        assert remaining == {"alembic_version"}
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")
    command.check(cfg)
    assert _database_exists(database)
