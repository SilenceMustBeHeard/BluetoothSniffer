"""Passive BLE discovery using BlueZ D-Bus."""

import argparse

from gi.repository import Gio, GLib

from bluetooth_sniffer.models import BluetoothTransport
from bluetooth_sniffer.scanner.bluez_discovery import (
    ADAPTER_INTERFACE,
    BLUEZ_SERVICE,
    DEFAULT_ADAPTER_PATH,
    DEVICE_INTERFACE,
    OBJECT_MANAGER,
    PROPERTIES_INTERFACE,
    get_managed_objects,
    on_interfaces_added,
    on_properties_changed,
    unpack,
)
from bluetooth_sniffer.scanner.bluez_discovery import (
    format_data as _format_data,
)
from bluetooth_sniffer.scanner.bluez_discovery import (
    get_device_address as _get_device_address,
)
from bluetooth_sniffer.scanner.bluez_discovery import (
    normalize_device_observation as normalize_bluez_observation,
)
from bluetooth_sniffer.storage import Database, DeviceRepository
from bluetooth_sniffer.storage.tracker_integration import (
    create_persistent_tracker_callback,
)
from bluetooth_sniffer.tracker import DeviceTracker, TrackedDevice

format_data = _format_data
get_device_address = _get_device_address

ADAPTER_PATH = DEFAULT_ADAPTER_PATH
DEVICE_PREFIX = ADAPTER_PATH + "/dev_"


def normalize_device_observation(path, properties):
    """Normalize a BlueZ device as a BLE observation."""
    return normalize_bluez_observation(
        path,
        properties,
        BluetoothTransport.BLE,
    )


def print_observation(observation, event):
    """Print a normalized device observation."""
    print(f"\n[{event}]")
    print(f"Address:      {observation.address}")
    print(f"Name:         {observation.name or 'Unknown'}")
    print(f"Address type: {observation.address_type or 'Unknown'}")
    print(f"RSSI:         {observation.rssi}")
    print(f"TX Power:     {observation.tx_power}")
    print(f"Connectable:  {observation.connectable}")
    print(f"Transport:    {observation.transport.value}")
    print(f"UUIDs:        {observation.uuids}")
    print(f"Manufacturer: {dict(observation.manufacturer_data)}")
    print(f"Service data: {dict(observation.service_data)}")


def print_tracked_device(tracked_device: TrackedDevice, event: str):
    """Print the latest observation and tracking statistics."""
    print_observation(tracked_device.latest_observation, event)

    print(
        f"First seen:   {tracked_device.first_seen.isoformat()}"
    )
    print(
        f"Last seen:    {tracked_device.last_seen.isoformat()}"
    )
    print(
        f"Observations: {tracked_device.observation_count}"
    )


def main():
    """Run passive BLE discovery and persist observations."""
    parser = argparse.ArgumentParser(
        description="Passive BLE discovery using BlueZ D-Bus."
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=30,
        help="Discovery duration in seconds (default: 30).",
    )
    parser.add_argument(
        "--database",
        default="data/bluetooth_sniffer.db",
        help="SQLite database path.",
    )

    args = parser.parse_args()

    if args.duration <= 0:
        parser.error("--duration must be greater than zero.")

    database = Database(args.database)
    repository = DeviceRepository(database)
    tracker = DeviceTracker()

    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        managed_objects = get_managed_objects(bus)

        adapter = managed_objects.get(ADAPTER_PATH)

        if adapter is None:
            raise RuntimeError(
                f"Bluetooth adapter not found: {ADAPTER_PATH}"
            )

        adapter_properties = adapter.get(ADAPTER_INTERFACE, {})

        if not unpack(adapter_properties.get("Powered", False)):
            raise RuntimeError(
                f"Bluetooth adapter is not powered: {ADAPTER_PATH}"
            )

        if unpack(adapter_properties.get("Discovering", False)):
            raise RuntimeError(
                f"Bluetooth adapter is already discovering: {ADAPTER_PATH}"
            )

        device_cache = {}

        for path, interfaces in managed_objects.items():
            if not path.startswith(DEVICE_PREFIX):
                continue

            properties = interfaces.get(DEVICE_INTERFACE)

            if properties is not None:
                device_cache[path] = dict(properties)

        restored_devices = repository.get_all()

        for tracked_device in restored_devices:
            tracker.restore(tracked_device)

        print(f"Adapter:   {ADAPTER_PATH}")
        print(f"Duration:  {args.duration} seconds")
        print(f"Database:  {args.database}")
        print(f"Restored:  {len(restored_devices)} tracked devices")
        print("Transport: BLE")
        print("\nStarting passive BLE discovery...")

        state = {
            "devices": device_cache,
            "device_prefix": DEVICE_PREFIX,
            "transport": BluetoothTransport.BLE,
            "on_observation": create_persistent_tracker_callback(
                tracker,
                repository,
                print_tracked_device,
            ),
        }

        subscriptions = []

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
                "Transport": GLib.Variant("s", "le"),
                "DuplicateData": GLib.Variant("b", True),
            },
        )

        bus.call_sync(
            BLUEZ_SERVICE,
            ADAPTER_PATH,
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
            ADAPTER_PATH,
            ADAPTER_INTERFACE,
            "StartDiscovery",
            None,
            None,
            Gio.DBusCallFlags.NONE,
            5000,
            None,
        )

        print("\nDiscovery started.")

        loop = GLib.MainLoop()

        GLib.timeout_add_seconds(
            args.duration,
            lambda: (loop.quit(), False)[1],
        )

        try:
            loop.run()
        finally:
            print("\nStopping BLE discovery...")

            try:
                bus.call_sync(
                    BLUEZ_SERVICE,
                    ADAPTER_PATH,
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
        print(f"Tracked devices: {len(tracker.devices)}")

    except GLib.Error as error:
        print(f"\nBlueZ D-Bus error: {error}")
        raise SystemExit(1) from error

    except RuntimeError as error:
        print(f"\nError: {error}")
        raise SystemExit(1) from error

    finally:
        database.close()


if __name__ == "__main__":
    main()
