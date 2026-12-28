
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
    loop = Mock()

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
    monkeypatch.setattr(
        discovery_engine.GLib,
        "MainLoop",
        lambda: loop,
    )
    monkeypatch.setattr(
        discovery_engine.GLib,
        "timeout_add_seconds",
        Mock(),
    )

    bus.signal_subscribe.side_effect = [101, 102]

    discovery_engine.run_discovery(
        adapter_path="/org/bluez/hci0",
        transport=BluetoothTransport.BLE,
        duration=1,
        repository=FakeRepository(),
        tracker=DeviceTracker(),
        on_tracked_device=lambda _device, _event: None,
    )

    return bus, loop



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


def valid_adapter_objects():
    """Return a minimal powered and idle BlueZ adapter."""

    return {
        "/org/bluez/hci0": {
            ADAPTER_INTERFACE: {
                "Powered": True,
                "Discovering": False,
            },
        },
    }


def test_discovery_starts_and_stops_successfully(monkeypatch):
    """Discovery must start, run its loop, stop, and unsubscribe."""

    bus, loop = run_engine(
        monkeypatch,
        valid_adapter_objects(),
    )

    methods = [
        call.args[3]
        for call in bus.call_sync.call_args_list
    ]

    assert methods == [
        "SetDiscoveryFilter",
        "StartDiscovery",
        "StopDiscovery",
    ]

    loop.run.assert_called_once()
    loop.quit.assert_not_called()

    assert bus.signal_subscribe.call_count == 2
    assert bus.signal_unsubscribe.call_args_list == [
        ((101,),),
        ((102,),),
    ]


def test_discovery_uses_selected_transport(monkeypatch):
    """The discovery filter must use the requested transport."""

    bus = Mock()
    loop = Mock()

    monkeypatch.setattr(
        discovery_engine.Gio,
        "bus_get_sync",
        lambda *_args: bus,
    )
    monkeypatch.setattr(
        discovery_engine,
        "get_managed_objects",
        lambda _bus: valid_adapter_objects(),
    )
    monkeypatch.setattr(
        discovery_engine.GLib,
        "MainLoop",
        lambda: loop,
    )
    monkeypatch.setattr(
        discovery_engine.GLib,
        "timeout_add_seconds",
        Mock(),
    )

    bus.signal_subscribe.side_effect = [101, 102]

    discovery_engine.run_discovery(
        adapter_path="/org/bluez/hci0",
        transport=BluetoothTransport.CLASSIC,
        duration=1,
        repository=FakeRepository(),
        tracker=DeviceTracker(),
        on_tracked_device=lambda _device, _event: None,
    )

    filter_call = bus.call_sync.call_args_list[0]
    variant = filter_call.args[4]

    filter_values = variant.unpack()[0]

    assert filter_values["Transport"] == "bredr"
    assert filter_values["DuplicateData"] is True



def test_discovery_unsubscribes_when_start_fails(monkeypatch):
    """Signal subscriptions must be cleaned up if StartDiscovery fails."""

    bus = Mock()

    monkeypatch.setattr(
        discovery_engine.Gio,
        "bus_get_sync",
        lambda *_args: bus,
    )
    monkeypatch.setattr(
        discovery_engine,
        "get_managed_objects",
        lambda _bus: valid_adapter_objects(),
    )

    bus.signal_subscribe.side_effect = [101, 102]

    def fail_start(*args, **_kwargs):
        if args[3] == "StartDiscovery":
            raise RuntimeError("StartDiscovery failed")

    bus.call_sync.side_effect = fail_start

    with pytest.raises(RuntimeError, match="StartDiscovery failed"):
        discovery_engine.run_discovery(
            adapter_path="/org/bluez/hci0",
            transport=BluetoothTransport.BLE,
            duration=1,
            repository=FakeRepository(),
            tracker=DeviceTracker(),
            on_tracked_device=lambda _device, _event: None,
        )

    methods = [
        call.args[3]
        for call in bus.call_sync.call_args_list
    ]

    assert methods == ["SetDiscoveryFilter", "StartDiscovery"]
    assert bus.signal_unsubscribe.call_args_list == [
        ((101,),),
        ((102,),),
    ]
