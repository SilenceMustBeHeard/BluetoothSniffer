
"""Tests for the shared BlueZ discovery engine."""

from unittest.mock import Mock

import pytest

from bluetooth_sniffer.models import BluetoothTransport
from bluetooth_sniffer.scanner import discovery_engine
from bluetooth_sniffer.scanner.bluez_discovery import ADAPTER_INTERFACE
from bluetooth_sniffer.tracker import DeviceTracker


class FakeRepository:
    """Minimal repository implementation for discovery tests."""

    def get_all(self):
        return []


def run_engine(monkeypatch, managed_objects):
    """Run the engine with a mocked system bus and BlueZ objects."""

    bus = Mock()

    monkeypatch.setattr(
        discovery_engine.Gio,
        "bus_get_sync",
        lambda *_args: bus,
    )
    monkeypatch.setattr(
        discovery_engine,
        "get_managed_objects",
        lambda _bus: managed_objects,
    )

    discovery_engine.run_discovery(
        adapter_path="/org/bluez/hci0",
        transport=BluetoothTransport.BLE,
        duration=1,
        repository=FakeRepository(),
        tracker=DeviceTracker(),
        on_tracked_device=lambda _device, _event: None,
    )

    return bus


@pytest.mark.parametrize("duration", [0, -1])
def test_discovery_rejects_invalid_duration(duration):
    """Discovery must reject zero and negative durations."""

    with pytest.raises(ValueError, match="greater than zero"):
        discovery_engine.run_discovery(
            adapter_path="/org/bluez/hci0",
            transport=BluetoothTransport.BLE,
            duration=duration,
            repository=FakeRepository(),
            tracker=DeviceTracker(),
            on_tracked_device=lambda _device, _event: None,
        )


def test_discovery_rejects_missing_adapter(monkeypatch):
    """Discovery must fail when the requested adapter does not exist."""

    monkeypatch.setattr(
        discovery_engine.Gio,
        "bus_get_sync",
        lambda *_args: Mock(),
    )
    monkeypatch.setattr(
        discovery_engine,
        "get_managed_objects",
        lambda _bus: {},
    )

    with pytest.raises(RuntimeError, match="adapter not found"):
        discovery_engine.run_discovery(
            adapter_path="/org/bluez/hci0",
            transport=BluetoothTransport.BLE,
            duration=1,
            repository=FakeRepository(),
            tracker=DeviceTracker(),
            on_tracked_device=lambda _device, _event: None,
        )


def test_discovery_rejects_unpowered_adapter(monkeypatch):
    """Discovery must not start when the adapter is powered off."""

    managed_objects = {
        "/org/bluez/hci0": {
            ADAPTER_INTERFACE: {
                "Powered": False,
                "Discovering": False,
            },
        },
    }

    monkeypatch.setattr(
        discovery_engine.Gio,
        "bus_get_sync",
        lambda *_args: Mock(),
    )
    monkeypatch.setattr(
        discovery_engine,
        "get_managed_objects",
        lambda _bus: managed_objects,
    )

    with pytest.raises(RuntimeError, match="not powered"):
        discovery_engine.run_discovery(
            adapter_path="/org/bluez/hci0",
            transport=BluetoothTransport.BLE,
            duration=1,
            repository=FakeRepository(),
            tracker=DeviceTracker(),
            on_tracked_device=lambda _device, _event: None,
        )


def test_discovery_rejects_adapter_already_discovering(monkeypatch):
    """Discovery must not start a second scan on a busy adapter."""

    managed_objects = {
        "/org/bluez/hci0": {
            ADAPTER_INTERFACE: {
                "Powered": True,
                "Discovering": True,
            },
        },
    }

    monkeypatch.setattr(
        discovery_engine.Gio,
        "bus_get_sync",
        lambda *_args: Mock(),
    )
    monkeypatch.setattr(
        discovery_engine,
        "get_managed_objects",
        lambda _bus: managed_objects,
    )

    with pytest.raises(RuntimeError, match="already discovering"):
        discovery_engine.run_discovery(
            adapter_path="/org/bluez/hci0",
            transport=BluetoothTransport.BLE,
            duration=1,
            repository=FakeRepository(),
            tracker=DeviceTracker(),
            on_tracked_device=lambda _device, _event: None,
        )
