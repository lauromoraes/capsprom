"""Shared pytest configuration.

MLflow runs every Alembic migration whenever a test opens a fresh SQLite tracking
database, which costs seconds per database. The hook below migrates one template
database per test session and copies its schema into each new SQLite database
instead. The resulting schema, including ``alembic_version``, is identical; MLflow
still verifies it and creates the default experiment itself.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

_template: Path | None = None


def pytest_configure(config: pytest.Config) -> None:
    try:
        import mlflow.store.db.utils as db_utils
    except ImportError:  # pragma: no cover - mlflow is a base dependency
        return

    original = db_utils._initialize_tables

    def initialize_from_template(engine) -> None:
        global _template
        if engine.dialect.name != "sqlite":
            original(engine)
            return
        if _template is None:
            import sqlalchemy

            factory = config._tmp_path_factory  # type: ignore[attr-defined]
            path = factory.mktemp("mlflow-schema-template") / "mlflow.db"
            template_engine = sqlalchemy.create_engine(f"sqlite:///{path.as_posix()}")
            try:
                original(template_engine)
            finally:
                template_engine.dispose()
            _template = path
        with engine.connect() as connection:
            source = sqlite3.connect(_template)
            try:
                source.backup(connection.connection.driver_connection)
            finally:
                source.close()

    db_utils._initialize_tables = initialize_from_template
