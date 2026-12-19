
"""Passive BLE discovery using BlueZ D-Bus."""

import argparse

from gi.repository import Gio, GLib

from bluetooth_sniffer.models import (
    BluetoothTransport,
    DeviceObservation,
)
from bluetooth_sniffer.storage import Database, DeviceRepository
from bluetooth_sniffer.storage.tracker_integration import (
    create_persistent_tracker_callback,
)
from bluetooth_sniffer.tracker import DeviceTracker, TrackedDevice

BLUEZ_SERVICE = "org.bluez"
OBJECT_MANAGER = "org.freedesktop.DBus.ObjectManager"
PROPERTIES_INTERFACE = "org.freedesktop.DBus.Properties"
ADAPTER_INTERFACE = "org.bluez.Adapter1"
DEVICE_INTERFACE = "org.bluez.Device1"

ADAPTER_PATH = "/org/bluez/hci0"
DEVICE_PREFIX = ADAPTER_PATH + "/dev_"

RELEVANT_PROPERTIES = {
    "Name",
    "Alias",
    "RSSI",
    "TxPower",
    "ManufacturerData",
    "ServiceData",
    "UUIDs",
    "AddressType",
    "Connectable",
}


def unpack(value):
    """Unpack a D-Bus Variant when necessary."""
    return value.unpack() if hasattr(value, "unpack") else value


def get_managed_objects(bus):
    """Return all objects currently managed by BlueZ."""
    reply = bus.call_sync(
        BLUEZ_SERVICE,
        "/",
        OBJECT_MANAGER,
        "GetManagedObjects",
        None,
        GLib.VariantType.new("(a{oa{sa{sv}}})"),
        Gio.DBusCallFlags.NONE,
        5000,
        None,
    )
    return reply.unpack()[0]


def get_device_address(path):
    """Extract a Bluetooth address from a BlueZ object path."""
    return path.rsplit("/", 1)[-1].removeprefix("dev_").replace("_", ":")


def format_data(value):
    """Format byte arrays and dictionaries containing byte arrays."""
    value = unpack(value)

    if isinstance(value, dict):
        return {
            str(key): format_data(item)
            for key, item in value.items()
        }

    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex(" ").upper()

    if isinstance(value, (list, tuple)):
        if all(isinstance(item, int) for item in value):
            return bytes(value).hex(" ").upper()
        return [format_data(item) for item in value]

    return value


def normalize_device_observation(path, properties):
    """Convert BlueZ device properties into a domain observation."""
    address = unpack(properties.get("Address")) or get_device_address(path)

    name = (
        unpack(properties.get("Name"))
        or unpack(properties.get("Alias"))
    )

    manufacturer_data = unpack(properties.get("ManufacturerData")) or {}
    service_data = unpack(properties.get("ServiceData")) or {}
    uuids = unpack(properties.get("UUIDs")) or ()

    return DeviceObservation(
        address=address,
        name=name,
        address_type=unpack(properties.get("AddressType")),
        rssi=unpack(properties.get("RSSI")),
        tx_power=unpack(properties.get("TxPower")),
        manufacturer_data={
            int(company_id): format_data(data)
            for company_id, data in manufacturer_data.items()
        },
        service_data={
            str(uuid): format_data(data)
            for uuid, data in service_data.items()
        },
        uuids=tuple(uuids),
        connectable=unpack(properties.get("Connectable")),
        transport=BluetoothTransport.BLE,
    )


def print_observation(observation, event):
    """Display a normalized observation in the terminal."""
    timestamp = observation.observed_at.strftime("%H:%M:%S")

    print(f"\n[{event}] {timestamp}")
    print(f"  Address:      {observation.address}")
    print(f"  Name:         {observation.name or 'Unknown'}")
    print(f"  Address type: {observation.address_type or 'Unknown'}")
    print(
        "  RSSI:         "
        f"{observation.rssi if observation.rssi is not None else 'Not currently reported'}"
    )

    if observation.rssi is not None:
        print("  RSSI unit:    dBm")

    if observation.tx_power is not None:
        print(f"  TX Power:     {observation.tx_power} dBm")

    if observation.manufacturer_data:
        print("  Manufacturer data:")
        for company_id, data in observation.manufacturer_data.items():
            print(f"    0x{company_id:04X}: {data}")

    if observation.service_data:
        print("  Service data:")
        for uuid, data in observation.service_data.items():
            print(f"    {uuid}: {data}")

    if observation.uuids:
        print(f"  Service UUIDs: {', '.join(observation.uuids)}")

    if observation.connectable is not None:
        print(f"  Connectable:  {observation.connectable}")


def print_tracked_device(
    tracked_device: TrackedDevice,
    event: str,
) -> None:
    """Display an observation together with its tracking information."""

    print_observation(
        tracked_device.latest_observation,
        event,
    )

    print(
        f"  Tracked observations: "
        f"{tracked_device.observation_count}"
    )


def emit_observation(path, properties, event, state):
    """Normalize a device and pass it to the configured observer."""
    observation = normalize_device_observation(path, properties)
    state["on_observation"](observation, event)


def on_interfaces_added(
    connection,
    sender,
    object_path,
    interface_name,
    signal_name,
    parameters,
    user_data,
):
    """Handle newly discovered BlueZ device objects."""
    path, interfaces = parameters.unpack()

    if not path.startswith(DEVICE_PREFIX):
        return

    properties = interfaces.get(DEVICE_INTERFACE)
    if properties is None:
        return

    device_cache = user_data["devices"]
    device_cache[path] = dict(properties)

    emit_observation(
        path,
        device_cache[path],
        "DEVICE DISCOVERED",
        user_data,
    )


def on_properties_changed(
    connection,
    sender,
    object_path,
    interface_name,
    signal_name,
    parameters,
    user_data,
):
    """Merge changed properties and emit an updated observation."""
    if not object_path.startswith(DEVICE_PREFIX):
        return

    changed_interface, changed, invalidated = parameters.unpack()

    if changed_interface != DEVICE_INTERFACE:
        return

    if not (
        RELEVANT_PROPERTIES.intersection(changed)
        or RELEVANT_PROPERTIES.intersection(invalidated)
    ):
        return

    device_cache = user_data["devices"]
    properties = device_cache.setdefault(object_path, {})

    properties.update(changed)

    for property_name in invalidated:
        properties.pop(property_name, None)

    emit_observation(
        object_path,
        properties,
        "DEVICE UPDATED",
        user_data,
    )


def main():
    parser = argparse.ArgumentParser(
        description="Passive BLE discovery through BlueZ."
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=15,
        help="Scan duration in seconds (default: 15).",
    )
    parser.add_argument(
        "--database",
        type=str,
        default="data/bluetooth_sniffer.db",
        help="SQLite database path.",
    )
    args = parser.parse_args()

    if args.duration < 1 or args.duration > 300:
        parser.error("Duration must be between 1 and 300 seconds.")

    database = Database(args.database)

    try:
        repository = DeviceRepository(database)

        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        objects = get_managed_objects(bus)

        adapter = objects.get(ADAPTER_PATH, {})
        adapter_properties = adapter.get(ADAPTER_INTERFACE)

        if adapter_properties is None:
            print("ERROR: Intel hci0 adapter not found.")
            return 1

        if unpack(adapter_properties.get("Powered")) is not True:
            print("ERROR: Bluetooth adapter is powered off.")
            return 1

        if unpack(adapter_properties.get("Discovering")) is True:
            print("ERROR: Adapter is already discovering.")
            print("Stop the other scan before running this test.")
            return 1

        device_cache = {
            path: dict(interfaces[DEVICE_INTERFACE])
            for path, interfaces in objects.items()
            if path.startswith(DEVICE_PREFIX)
            and DEVICE_INTERFACE in interfaces
        }

        tracker = DeviceTracker()

        # Restore previously tracked devices into memory.
        restored_devices = repository.get_all()

        for tracked_device in restored_devices:
            tracker.restore(tracked_device)

        state = {
            "devices": device_cache,
            "on_observation": create_persistent_tracker_callback(
                tracker,
                repository,
                print_tracked_device,
            ),
        }

        print("BluetoothSniffer - Passive BLE Scanner")
        print("=" * 46)
        print(f"Adapter: {ADAPTER_PATH}")
        print(f"Duration: {args.duration} seconds")
        print(f"Database: {args.database}")
        print(f"Previously stored devices: {len(restored_devices)}")
        print("Transport: BLE")
        print("Pairing / connections: disabled")
        print("\nStarting discovery...\n")

        loop = GLib.MainLoop()
        subscriptions = []
        started = False

        try:
            subscriptions.append(
                bus.signal_subscribe(
                    BLUEZ_SERVICE,
                    OBJECT_MANAGER,
                    "InterfacesAdded",
                    "/",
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
                    DEVICE_INTERFACE,
                    Gio.DBusSignalFlags.NONE,
                    on_properties_changed,
                    state,
                )
            )

            discovery_filter = {
                "Transport": GLib.Variant("s", "le"),
                "DuplicateData": GLib.Variant("b", True),
            }

            bus.call_sync(
                BLUEZ_SERVICE,
                ADAPTER_PATH,
                ADAPTER_INTERFACE,
                "SetDiscoveryFilter",
                GLib.Variant("(a{sv})", (discovery_filter,)),
                GLib.VariantType.new("()"),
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
                GLib.VariantType.new("()"),
                Gio.DBusCallFlags.NONE,
                5000,
                None,
            )
            started = True

            GLib.timeout_add_seconds(args.duration, loop.quit)
            loop.run()

        except KeyboardInterrupt:
            print("\nScan interrupted by user.")

        except GLib.Error as error:
            print(f"\nD-Bus error: {error}")
            return 1

        finally:
            if started:
                try:
                    bus.call_sync(
                        BLUEZ_SERVICE,
                        ADAPTER_PATH,
                        ADAPTER_INTERFACE,
                        "StopDiscovery",
                        None,
                        GLib.VariantType.new("()"),
                        Gio.DBusCallFlags.NONE,
                        5000,
                        None,
                    )
                    print("\nDiscovery stopped.")
                except GLib.Error as error:
                    print(
                        "\nWARNING: Could not stop discovery cleanly: "
                        f"{error}"
                    )


    except GLib.Error as error:
        print(f"\nD-Bus initialization error: {error}")
        return 1

    finally:
        database.close()


if __name__ == "__main__":
    raise SystemExit(main())