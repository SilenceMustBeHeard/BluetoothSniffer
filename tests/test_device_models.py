
"""Tests for Bluetooth device domain models."""

from datetime import datetime

import pytest

from bluetooth_sniffer.models import (
    BluetoothTransport,
    DeviceObservation,
)


def test_device_observation_creation() -> None:
    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        name="Test Device",
        address_type="random",
        rssi=-72,
        tx_power=-4,
        uuids=("180D", "180F"),
        connectable=True,
    )

    assert observation.address == "AA:BB:CC:DD:EE:FF"
    assert observation.name == "Test Device"
    assert observation.address_type == "random"
    assert observation.rssi == -72
    assert observation.tx_power == -4
    assert observation.uuids == ("180D", "180F")
    assert observation.connectable is True
    assert observation.transport is BluetoothTransport.UNKNOWN


def test_observation_timestamp_is_timezone_aware() -> None:
    observation = DeviceObservation(address="AA:BB:CC:DD:EE:FF")

    assert observation.observed_at.tzinfo is not None
    assert observation.observed_at.utcoffset() is not None


def test_observation_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        DeviceObservation(
            address="AA:BB:CC:DD:EE:FF",
            observed_at=datetime(2026, 12, 1, 12, 0, 0),
        )


def test_observation_data_is_immutable() -> None:
    manufacturer_data = {0x004C: "010203"}
    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        manufacturer_data=manufacturer_data,
    )

    manufacturer_data[0x004C] = "changed"

    assert observation.manufacturer_data[0x004C] == "010203"

    with pytest.raises(TypeError):
        observation.manufacturer_data[0x004C] = "changed"


def test_service_data_is_preserved() -> None:
    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        service_data={"180D": "01 02 03"},
    )

    assert observation.service_data["180D"] == "01 02 03"


def test_uuids_are_normalized_to_tuple() -> None:
    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        uuids=["180D", "180F"],
    )

    assert observation.uuids == ("180D", "180F")
    assert isinstance(observation.uuids, tuple)


def test_manufacturer_data_is_immutable() -> None:
    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        manufacturer_data={0x004C: "01 02 03"},
    )

    with pytest.raises(TypeError):
        observation.manufacturer_data[0x004C] = "04 05 06"


@pytest.mark.parametrize(
    ("transport", "expected"),
    [
        (BluetoothTransport.BLE, BluetoothTransport.BLE),
        (BluetoothTransport.CLASSIC, BluetoothTransport.CLASSIC),
        (BluetoothTransport.UNKNOWN, BluetoothTransport.UNKNOWN),
    ],
)
def test_observation_accepts_bluetooth_transport(
    transport: BluetoothTransport,
    expected: BluetoothTransport,
) -> None:
    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        transport=transport,
    )

    assert observation.transport is expected


@pytest.mark.parametrize(
    ("transport", "expected"),
    [
        ("le", BluetoothTransport.BLE),
        ("bredr", BluetoothTransport.CLASSIC),
        ("unknown", BluetoothTransport.UNKNOWN),
    ],
)
def test_observation_normalizes_transport_string(
    transport: str,
    expected: BluetoothTransport,
) -> None:
    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        transport=transport,
    )

    assert observation.transport is expected


def test_observation_rejects_invalid_transport() -> None:
    with pytest.raises(ValueError):
        DeviceObservation(
            address="AA:BB:CC:DD:EE:FF",
            transport="invalid",
        )
