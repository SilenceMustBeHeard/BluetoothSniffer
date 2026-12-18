
"""Tests for the SQLite device repository."""

from datetime import UTC, datetime

import pytest

from bluetooth_sniffer.models import (
    BluetoothTransport,
    DeviceObservation,
)
from bluetooth_sniffer.storage import Database, DeviceRepository
from bluetooth_sniffer.tracker import DeviceTracker


@pytest.fixture
def repository(tmp_path):
    database = Database(tmp_path / "test.db")
    repo = DeviceRepository(database)

    yield repo

    database.close()


def create_observation(
    address: str = "AA:BB:CC:DD:EE:FF",
    rssi: int = -70,
    transport: BluetoothTransport = BluetoothTransport.UNKNOWN,
) -> DeviceObservation:
    return DeviceObservation(
        address=address,
        observed_at=datetime.now(UTC),
        name="Test Device",
        address_type="public",
        rssi=rssi,
        tx_power=4,
        manufacturer_data={76: "02 15 AA BB"},
        service_data={"180F": "64"},
        uuids=("180F", "180A"),
        connectable=True,
        transport=transport,
    )


def test_repository_saves_and_retrieves_device(repository) -> None:
    tracker = DeviceTracker()
    tracked = tracker.update(create_observation())

    repository.save(tracked)

    restored = repository.get("AA:BB:CC:DD:EE:FF")

    assert restored is not None
    assert restored.address == tracked.address
    assert restored.observation_count == 1
    assert restored.latest_observation.name == "Test Device"
    assert restored.latest_observation.rssi == -70


def test_repository_returns_none_for_unknown_device(repository) -> None:
    assert repository.get("11:22:33:44:55:66") is None


def test_repository_updates_existing_device(repository) -> None:
    tracker = DeviceTracker()

    first = tracker.update(create_observation(rssi=-70))
    repository.save(first)

    second = tracker.update(create_observation(rssi=-85))
    repository.save(second)

    restored = repository.get("AA:BB:CC:DD:EE:FF")

    assert restored is not None
    assert restored.observation_count == 2
    assert restored.latest_observation.rssi == -85


def test_repository_preserves_json_data(repository) -> None:
    tracker = DeviceTracker()
    tracked = tracker.update(create_observation())

    repository.save(tracked)

    restored = repository.get("AA:BB:CC:DD:EE:FF")

    assert restored is not None
    observation = restored.latest_observation

    assert dict(observation.manufacturer_data) == {
        76: "02 15 AA BB"
    }
    assert dict(observation.service_data) == {"180F": "64"}
    assert observation.uuids == ("180F", "180A")


def test_repository_preserves_optional_values(repository) -> None:
    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        observed_at=datetime.now(UTC),
        connectable=False,
    )

    tracker = DeviceTracker()
    repository.save(tracker.update(observation))

    restored = repository.get("AA:BB:CC:DD:EE:FF")

    assert restored is not None
    assert restored.latest_observation.connectable is False
    assert restored.latest_observation.rssi is None


def test_repository_saves_observation_history(repository) -> None:
    tracker = DeviceTracker()

    first = tracker.update(create_observation(rssi=-70))
    repository.save(first)

    second = tracker.update(create_observation(rssi=-85))
    repository.save(second)

    history = repository.get_observations(
        "AA:BB:CC:DD:EE:FF"
    )

    assert len(history) == 2
    assert history[0].rssi == -70
    assert history[1].rssi == -85


def test_repository_observation_limit(repository) -> None:
    tracker = DeviceTracker()

    for rssi in (-70, -75, -80):
        repository.save(
            tracker.update(create_observation(rssi=rssi))
        )

    history = repository.get_observations(
        "AA:BB:CC:DD:EE:FF",
        limit=2,
    )

    assert len(history) == 2
    assert [item.rssi for item in history] == [-75, -80]


def test_repository_rejects_invalid_limit(repository) -> None:
    with pytest.raises(ValueError):
        repository.get_observations(
            "AA:BB:CC:DD:EE:FF",
            limit=0,
        )


def test_repository_get_all(repository) -> None:
    tracker = DeviceTracker()

    first = tracker.update(create_observation())
    second = tracker.update(
        create_observation("11:22:33:44:55:66")
    )

    repository.save(first)
    repository.save(second)

    devices = repository.get_all()

    assert len(devices) == 2
    assert {
        device.address for device in devices
    } == {
        "AA:BB:CC:DD:EE:FF",
        "11:22:33:44:55:66",
    }


def test_repository_accepts_explicit_observation(repository) -> None:
    tracker = DeviceTracker()

    first = tracker.update(create_observation(rssi=-70))
    repository.save(first)

    second = tracker.update(create_observation(rssi=-85))
    repository.save(second)

    explicit_observation = create_observation(rssi=-95)
    repository.save(second, explicit_observation)

    history = repository.get_observations(
        "AA:BB:CC:DD:EE:FF"
    )

    assert len(history) == 3
    assert [item.rssi for item in history] == [-70, -85, -95]


def test_repository_restores_data_after_reopening_database(
    tmp_path,
) -> None:
    database_path = tmp_path / "persistent.db"

    database = Database(database_path)
    repository = DeviceRepository(database)
    tracker = DeviceTracker()

    first = tracker.update(create_observation(rssi=-70))
    repository.save(first)

    second = tracker.update(create_observation(rssi=-85))
    repository.save(second)

    database.close()

    reopened_database = Database(database_path)
    reopened_repository = DeviceRepository(reopened_database)

    restored = reopened_repository.get("AA:BB:CC:DD:EE:FF")
    history = reopened_repository.get_observations(
        "AA:BB:CC:DD:EE:FF"
    )

    assert restored is not None
    assert restored.address == "AA:BB:CC:DD:EE:FF"
    assert restored.observation_count == 2
    assert restored.latest_observation.rssi == -85

    assert len(history) == 2
    assert [item.rssi for item in history] == [-70, -85]

    reopened_database.close()


@pytest.mark.parametrize(
    "transport",
    [
        BluetoothTransport.BLE,
        BluetoothTransport.CLASSIC,
        BluetoothTransport.UNKNOWN,
    ],
)
def test_repository_preserves_transport(
    repository,
    transport: BluetoothTransport,
) -> None:
    tracker = DeviceTracker()
    tracked = tracker.update(
        create_observation(transport=transport)
    )

    repository.save(tracked)

    restored = repository.get("AA:BB:CC:DD:EE:FF")

    assert restored is not None
    assert restored.latest_observation.transport is transport

    history = repository.get_observations(
        "AA:BB:CC:DD:EE:FF"
    )

    assert history[0].transport is transport


def test_repository_preserves_different_transports_in_history(
    repository,
) -> None:
    tracker = DeviceTracker()

    ble = tracker.update(
        create_observation(
            rssi=-70,
            transport=BluetoothTransport.BLE,
        )
    )
    repository.save(ble)

    classic = tracker.update(
        create_observation(
            rssi=-65,
            transport=BluetoothTransport.CLASSIC,
        )
    )
    repository.save(classic)

    history = repository.get_observations(
        "AA:BB:CC:DD:EE:FF"
    )

    assert len(history) == 2
    assert history[0].transport is BluetoothTransport.BLE
    assert history[1].transport is BluetoothTransport.CLASSIC


def test_repository_rejects_observation_with_different_address(
    repository,
) -> None:
    tracker = DeviceTracker()
    tracked = tracker.update(create_observation())

    mismatched_observation = create_observation(
        address="11:22:33:44:55:66",
    )

    with pytest.raises(ValueError, match="address"):
        repository.save(tracked, mismatched_observation)
