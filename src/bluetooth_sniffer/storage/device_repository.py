
"""SQLite repository for tracked Bluetooth devices."""

import json
import sqlite3
from datetime import datetime

from bluetooth_sniffer.models import (
    BluetoothTransport,
    DeviceObservation,
)
from bluetooth_sniffer.storage.database import Database
from bluetooth_sniffer.tracker import TrackedDevice


class DeviceRepository:
    """Persist and retrieve tracked Bluetooth devices."""

    def __init__(self, database: Database) -> None:
        self.database = database
        self.database.connect()

    @staticmethod
    def _normalize_address(address: str) -> str:
        """Normalize a Bluetooth address."""

        normalized = address.strip().upper()

        if not normalized:
            raise ValueError("Device address cannot be empty.")

        return normalized

    @staticmethod
    def _serialize_datetime(value: datetime) -> str:
        """Serialize a datetime using ISO 8601."""

        return value.isoformat()

    @staticmethod
    def _deserialize_observation(
        row: sqlite3.Row,
    ) -> DeviceObservation:
        """Convert a database row into a device observation."""

        manufacturer_data = {
            int(key): value
            for key, value in json.loads(
                row["manufacturer_data"]
            ).items()
        }

        return DeviceObservation(
            address=row["device_address"],
            observed_at=datetime.fromisoformat(row["observed_at"]),
            name=row["name"],
            address_type=row["address_type"],
            rssi=row["rssi"],
            tx_power=row["tx_power"],
            manufacturer_data=manufacturer_data,
            service_data=json.loads(row["service_data"]),
            uuids=tuple(json.loads(row["uuids"])),
            connectable=(
                None
                if row["connectable"] is None
                else bool(row["connectable"])
            ),
            transport=BluetoothTransport(row["transport"]),
        )

    def save(
        self,
        tracked_device: TrackedDevice,
        observation: DeviceObservation | None = None,
    ) -> None:
        """Save a tracked device and append an observation."""

        address = self._normalize_address(tracked_device.address)

        current_observation = (
            tracked_device.latest_observation
            if observation is None
            else observation
        )

        observation_address = self._normalize_address(
            current_observation.address
        )

        if address != observation_address:
            raise ValueError(
                "Observation address does not match tracked device address."
            )

        with self.database.connect() as connection:
            connection.execute(
                """
                INSERT INTO devices (
                    address,
                    first_seen,
                    last_seen,
                    observation_count
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT(address) DO UPDATE SET
                    first_seen = excluded.first_seen,
                    last_seen = excluded.last_seen,
                    observation_count = excluded.observation_count
                """,
                (
                    address,
                    self._serialize_datetime(tracked_device.first_seen),
                    self._serialize_datetime(tracked_device.last_seen),
                    tracked_device.observation_count,
                ),
            )

            connection.execute(
                """
                INSERT INTO observations (
                    device_address,
                    observed_at,
                    name,
                    address_type,
                    rssi,
                    tx_power,
                    manufacturer_data,
                    service_data,
                    uuids,
                    connectable,
                    transport
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    address,
                    self._serialize_datetime(
                        current_observation.observed_at
                    ),
                    current_observation.name,
                    current_observation.address_type,
                    current_observation.rssi,
                    current_observation.tx_power,
                    json.dumps(
                        dict(current_observation.manufacturer_data)
                    ),
                    json.dumps(dict(current_observation.service_data)),
                    json.dumps(list(current_observation.uuids)),
                    (
                        None
                        if current_observation.connectable is None
                        else int(current_observation.connectable)
                    ),
                    current_observation.transport.value,
                ),
            )

    def get(self, address: str) -> TrackedDevice | None:
        """Retrieve a tracked device by Bluetooth address."""

        normalized = self._normalize_address(address)
        connection = self.database.connect()

        device_row = connection.execute(
            """
            SELECT *
            FROM devices
            WHERE address = ?
            """,
            (normalized,),
        ).fetchone()

        if device_row is None:
            return None

        observation_row = connection.execute(
            """
            SELECT *
            FROM observations
            WHERE device_address = ?
            ORDER BY observed_at DESC, id DESC
            LIMIT 1
            """,
            (normalized,),
        ).fetchone()

        if observation_row is None:
            return None

        return TrackedDevice(
            address=device_row["address"],
            first_seen=datetime.fromisoformat(
                device_row["first_seen"]
            ),
            last_seen=datetime.fromisoformat(
                device_row["last_seen"]
            ),
            observation_count=device_row["observation_count"],
            latest_observation=self._deserialize_observation(
                observation_row
            ),
        )

    def get_all(self) -> tuple[TrackedDevice, ...]:
        """Retrieve all tracked devices."""

        connection = self.database.connect()

        rows = connection.execute(
            """
            SELECT address
            FROM devices
            ORDER BY last_seen DESC
            """
        ).fetchall()

        devices = (
            self.get(row["address"])
            for row in rows
        )

        return tuple(
            device
            for device in devices
            if device is not None
        )

    def get_observations(
        self,
        address: str,
        limit: int = 100,
    ) -> tuple[DeviceObservation, ...]:
        """Retrieve observation history in chronological order."""

        normalized = self._normalize_address(address)

        if limit < 1:
            raise ValueError("Observation limit must be positive.")

        rows = self.database.connect().execute(
            """
            SELECT *
            FROM observations
            WHERE device_address = ?
            ORDER BY observed_at DESC, id DESC
            LIMIT ?
            """,
            (normalized, limit),
        ).fetchall()

        observations = (
            self._deserialize_observation(row)
            for row in reversed(rows)
        )

        return tuple(observations)
