
"""SQLite database connection and schema management."""

import sqlite3
from pathlib import Path
from types import TracebackType
from typing import Self

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    address TEXT PRIMARY KEY,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    observation_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS observations (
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

CREATE INDEX IF NOT EXISTS idx_observations_device_address
ON observations(device_address);

CREATE INDEX IF NOT EXISTS idx_observations_observed_at
ON observations(observed_at);
"""


class Database:
    """Manage a SQLite database connection and transactions."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.connection: sqlite3.Connection | None = None

    def connect(self) -> sqlite3.Connection:
        """Open the database connection and initialize its schema."""

        if self.connection is not None:
            return self.connection

        if str(self.database_path) != ":memory:":
            self.database_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

        connection = sqlite3.connect(
            self.database_path,
            timeout=10.0,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)

        self.connection = connection
        return connection

    def close(self) -> None:
        """Close the database connection."""

        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def __enter__(self) -> Self:
        """Open the connection when entering a context."""

        self.connect()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the connection when leaving a context."""

        self.close()

    def transaction(self) -> sqlite3.Connection:
        """Return the active connection for transactional operations."""

        connection = self.connect()
        connection.execute("BEGIN")
        return connection
