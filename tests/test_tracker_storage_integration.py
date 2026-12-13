
"""Tests for tracker and SQLite storage integration."""

from datetime import UTC, datetime, timedelta

import pytest

from bluetooth_sniffer.models import DeviceObservation
from bluetooth_sniffer.storage import Database, DeviceRepository
from bluetooth_sniffer.storage.tracker_integration import (
    create_persistent_tracker_callback,
)
from bluetooth_sniffer.tracker import DeviceTracker


@pytest.fixture
def storage(tmp_path):
    database = Database(tmp_path / "integration.db")
    repository = DeviceRepository(database)

    yield database, repository

    database.close()


def create_observation(
    address: str = "AA:BB:CC:DD:EE:FF",
    rssi: int = -70,
    observed_at: datetime | None = None,
) -> DeviceObservation:
    return DeviceObservation(
        address=address,
        observed_at=(
            observed_at
            or datetime.now(UTC)
        ),
        name="Integration Test Device",
        address_type="public",
        rssi=rssi,
        manufacturer_data={76: "02 15 AA BB"},
        uuids=("180F",),
    )


def test_callback_persists_each_observation(storage) -> None:
    _, repository = storage
    tracker = DeviceTracker()
    received = []

    callback = create_persistent_tracker_callback(
        tracker,
        repository,
        lambda device, event: received.append((device, event)),
    )

    first = create_observation(rssi=-70)
    second = create_observation(
        rssi=-85,
        observed_at=first.observed_at + timedelta(seconds=1),
    )

    callback(first, "DEVICE DISCOVERED")
    callback(second, "DEVICE UPDATED")

    restored = repository.get("AA:BB:CC:DD:EE:FF")
    history = repository.get_observations("AA:BB:CC:DD:EE:FF")

    assert restored is not None
    assert restored.observation_count == 2
    assert restored.latest_observation.rssi == -85

    assert len(history) == 2
    assert [item.rssi for item in history] == [-70, -85]


def test_callback_forwards_tracked_device_and_event(storage) -> None:
    _, repository = storage
    tracker = DeviceTracker()
    received = []

    callback = create_persistent_tracker_callback(
        tracker,
        repository,
        lambda device, event: received.append((device, event)),
    )

    callback(
        create_observation(),
        "DEVICE DISCOVERED",
    )

    assert len(received) == 1
    assert received[0][0].address == "AA:BB:CC:DD:EE:FF"
    assert received[0][1] == "DEVICE DISCOVERED"


def test_callback_keeps_devices_separate(storage) -> None:
    _, repository = storage
    tracker = DeviceTracker()

    callback = create_persistent_tracker_callback(
        tracker,
        repository,
        lambda device, event: None,
    )

    callback(
        create_observation(),
        "DEVICE DISCOVERED",
    )
    callback(
        create_observation(
            address="11:22:33:44:55:66",
            rssi=-90,
        ),
        "DEVICE DISCOVERED",
    )

    devices = repository.get_all()

    assert len(devices) == 2
    assert {
        device.address for device in devices
    } == {
        "AA:BB:CC:DD:EE:FF",
        "11:22:33:44:55:66",
    }


def test_callback_persists_data_after_reopening_database(
    tmp_path,
) -> None:
    database_path = tmp_path / "persistent-integration.db"

    database = Database(database_path)
    repository = DeviceRepository(database)
    tracker = DeviceTracker()

    callback = create_persistent_tracker_callback(
        tracker,
        repository,
        lambda device, event: None,
    )

    callback(
        create_observation(rssi=-72),
        "DEVICE DISCOVERED",
    )

    database.close()

    reopened_database = Database(database_path)
    reopened_repository = DeviceRepository(reopened_database)

    restored = reopened_repository.get("AA:BB:CC:DD:EE:FF")
    history = reopened_repository.get_observations(
        "AA:BB:CC:DD:EE:FF"
    )

    assert restored is not None
    assert restored.latest_observation.rssi == -72
    assert len(history) == 1

    reopened_database.close()