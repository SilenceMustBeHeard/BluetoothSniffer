
"""Shared passive Bluetooth discovery engine for BlueZ."""

from collections.abc import Callable

from gi.repository import Gio, GLib

from bluetooth_sniffer.models import BluetoothTransport
from bluetooth_sniffer.scanner.bluez_discovery import (
    ADAPTER_INTERFACE,
    BLUEZ_SERVICE,
    DEVICE_INTERFACE,
    OBJECT_MANAGER,
    PROPERTIES_INTERFACE,
    get_managed_objects,
    on_interfaces_added,
    on_properties_changed,
    unpack,
)
from bluetooth_sniffer.storage import DeviceRepository
from bluetooth_sniffer.storage.tracker_integration import (
    create_persistent_tracker_callback,
)
from bluetooth_sniffer.tracker import DeviceTracker, TrackedDevice


def run_discovery(
    adapter_path: str,
    transport: BluetoothTransport,
    duration: int,
    repository: DeviceRepository,
    tracker: DeviceTracker,
    on_tracked_device: Callable[[TrackedDevice, str], None],
) -> None:
    """Run passive discovery for the selected Bluetooth transport."""

    if duration <= 0:
        raise ValueError("Discovery duration must be greater than zero.")

    device_prefix = adapter_path + "/dev_"

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    managed_objects = get_managed_objects(bus)

    adapter = managed_objects.get(adapter_path)

    if adapter is None:
        raise RuntimeError(
            f"Bluetooth adapter not found: {adapter_path}"
        )

    adapter_properties = adapter.get(ADAPTER_INTERFACE, {})

    if not unpack(adapter_properties.get("Powered", False)):
        raise RuntimeError(
            f"Bluetooth adapter is not powered: {adapter_path}"
        )

    if unpack(adapter_properties.get("Discovering", False)):
        raise RuntimeError(
            f"Bluetooth adapter is already discovering: {adapter_path}"
        )

    device_cache = {}

    for path, interfaces in managed_objects.items():
        if not path.startswith(device_prefix):
            continue

        properties = interfaces.get(DEVICE_INTERFACE)

        if properties is not None:
            device_cache[path] = dict(properties)

    restored_devices = repository.get_all()

    for tracked_device in restored_devices:
        tracker.restore(tracked_device)

    print(f"Adapter:   {adapter_path}")
    print(f"Duration:  {duration} seconds")
    print(f"Restored:  {len(restored_devices)} tracked devices")
    print(f"Transport: {transport.value}")

    state = {
        "devices": device_cache,
        "device_prefix": device_prefix,
        "transport": transport,
        "on_observation": create_persistent_tracker_callback(
            tracker,
            repository,
            on_tracked_device,
        ),
    }

    subscriptions = []
    discovery_started = False

    try:
        subscriptions.append(
            bus.signal_subscribe(
                BLUEZ_SERVICE,
                OBJECT_MANAGER,
                "InterfacesAdded",
                None,
                None,
                Gio.DBusSignalFlags.NONE,
                on_interfaces_added,
                state,
            )
        )

        subscriptions.append(
            bus.signal_subscribe(
                BLUEZ_SERVICE,
                PROPERTIES_INTERFACE,
                "PropertiesChanged",
                None,
                None,
                Gio.DBusSignalFlags.NONE,
                on_properties_changed,
                state,
            )
        )

        discovery_filter = GLib.Variant(
            "a{sv}",
            {
                "Transport": GLib.Variant("s", transport.value),
                "DuplicateData": GLib.Variant("b", True),
            },
        )

        bus.call_sync(
            BLUEZ_SERVICE,
            adapter_path,
            ADAPTER_INTERFACE,
            "SetDiscoveryFilter",
            GLib.Variant("(a{sv})", (discovery_filter,)),
            None,
            Gio.DBusCallFlags.NONE,
            5000,
            None,
        )

        bus.call_sync(
            BLUEZ_SERVICE,
            adapter_path,
            ADAPTER_INTERFACE,
            "StartDiscovery",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            5000,
            None,
        )

        discovery_started = True

        print("\nDiscovery started.")

        loop = GLib.MainLoop()

        GLib.timeout_add_seconds(
            duration,
            lambda: (loop.quit(), False)[1],
        )

        loop.run()

    finally:
        try:
            if discovery_started:
                print("\nStopping discovery...")

                bus.call_sync(
                    BLUEZ_SERVICE,
                    adapter_path,
                    ADAPTER_INTERFACE,
                    "StopDiscovery",
                    None,
                    None,
                    Gio.DBusCallFlags.NONE,
                    5000,
                    None,
                )
        finally:
            for subscription in subscriptions:
                bus.signal_unsubscribe(subscription)

    print("\nDiscovery completed.")
    print(f"Tracked devices: {tracker.device_count}")
