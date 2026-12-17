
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


def test_database_creates_transport_column(tmp_path) -> None:
    database = Database(tmp_path / "test.db")
    connection = database.connect()

    columns = {
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(observations)"
        )
    }

    assert "transport" in columns

    database.close()


def test_database_migrates_existing_observations(tmp_path) -> None:
    database_path = tmp_path / "legacy.db"

    legacy_connection = sqlite3.connect(database_path)

    legacy_connection.executescript(
        """
        CREATE TABLE devices (
            address TEXT PRIMARY KEY,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL,
            observation_count INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_address TEXT NOT NULL,
            observed_at TEXT NOT NULL,
            name TEXT,
            address_type TEXT,
            rssi INTEGER,
            tx_power INTEGER,
            manufacturer_data TEXT NOT NULL DEFAULT '{}',
            service_data TEXT NOT NULL DEFAULT '{}',
            uuids TEXT NOT NULL DEFAULT '[]',
            connectable INTEGER,
            FOREIGN KEY (device_address)
                REFERENCES devices(address)
                ON DELETE CASCADE
        );

        INSERT INTO devices (
            address,
            first_seen,
            last_seen,
            observation_count
        )
        VALUES (
            'AA:BB:CC:DD:EE:FF',
            '2026-12-01T10:00:00+02:00',
            '2026-12-01T10:00:00+02:00',
            1
        );

        INSERT INTO observations (
            device_address,
            observed_at,
            name,
            rssi
        )
        VALUES (
            'AA:BB:CC:DD:EE:FF',
            '2026-12-01T10:00:00+02:00',
            'Legacy Device',
            -65
        );
        """
    )
    legacy_connection.commit()
    legacy_connection.close()

    database = Database(database_path)
    connection = database.connect()

    observation = connection.execute(
        """
        SELECT *
        FROM observations
        WHERE device_address = ?
        """,
        ("AA:BB:CC:DD:EE:FF",),
    ).fetchone()

    device = connection.execute(
        """
        SELECT *
        FROM devices
        WHERE address = ?
        """,
        ("AA:BB:CC:DD:EE:FF",),
    ).fetchone()

    assert observation is not None
    assert observation["transport"] == "unknown"
    assert observation["name"] == "Legacy Device"
    assert observation["rssi"] == -65

    assert device is not None
    assert device["observation_count"] == 1

    database.close()


def test_database_migration_is_idempotent(tmp_path) -> None:
    database_path = tmp_path / "test.db"

    first_database = Database(database_path)
    first_database.connect()
    first_database.close()

    second_database = Database(database_path)
    connection = second_database.connect()

    columns = [
        row["name"]
        for row in connection.execute(
            "PRAGMA table_info(observations)"
        )
    ]

    assert columns.count("transport") == 1

    second_database.close()


def test_database_new_observations_default_to_unknown() -> None:
    database = Database(":memory:")
    connection = database.connect()

    connection.execute(
        """
        INSERT INTO devices (
            address,
            first_seen,
            last_seen,
            observation_count
        )
        VALUES (?, ?, ?, ?)
        """,
        (
            "AA:BB:CC:DD:EE:FF",
            "2026-12-01T10:00:00+02:00",
            "2026-12-01T10:00:00+02:00",
            1,
        ),
    )

    connection.execute(
        """
        INSERT INTO observations (
            device_address,
            observed_at
        )
        VALUES (?, ?)
        """,
        (
            "AA:BB:CC:DD:EE:FF",
            "2026-12-01T10:00:00+02:00",
        ),
    )

    observation = connection.execute(
        "SELECT transport FROM observations"
    ).fetchone()

    assert observation["transport"] == "unknown"

    database.close()
