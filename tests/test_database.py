
"""Tests for SQLite database management."""

import sqlite3

import pytest

from bluetooth_sniffer.storage.database import Database


def test_database_creates_file(tmp_path) -> None:
    database_path = tmp_path / "test.db"

    database = Database(database_path)
    connection = database.connect()

    assert database_path.exists()
    assert isinstance(connection, sqlite3.Connection)

    database.close()


def test_database_creates_tables(tmp_path) -> None:
    database = Database(tmp_path / "test.db")
    connection = database.connect()

    tables = {
        row["name"]
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            """
        )
    }

    assert "devices" in tables
    assert "observations" in tables

    database.close()


def test_database_enables_foreign_keys(tmp_path) -> None:
    database = Database(tmp_path / "test.db")
    connection = database.connect()

    result = connection.execute(
        "PRAGMA foreign_keys"
    ).fetchone()

    assert result[0] == 1

    database.close()


def test_database_reuses_connection(tmp_path) -> None:
    database = Database(tmp_path / "test.db")

    first = database.connect()
    second = database.connect()

    assert first is second

    database.close()


def test_database_closes_connection(tmp_path) -> None:
    database = Database(tmp_path / "test.db")
    connection = database.connect()

    database.close()

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_database_context_manager(tmp_path) -> None:
    database = Database(tmp_path / "test.db")

    with database as active_database:
        assert active_database.connection is not None

    assert database.connection is None


def test_database_supports_in_memory_storage() -> None:
    database = Database(":memory:")
    connection = database.connect()

    result = connection.execute(
        "SELECT COUNT(*) FROM devices"
    ).fetchone()

    assert result[0] == 0

    database.close()
