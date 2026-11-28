#!/usr/bin/env python3

"""Passive BLE discovery using BlueZ D-Bus."""

import argparse
from datetime import datetime

from gi.repository import Gio, GLib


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


def print_device(path, properties, event):
    address = unpack(properties.get("Address")) or get_device_address(path)
    name = unpack(properties.get("Name")) or unpack(properties.get("Alias"))
    rssi = unpack(properties.get("RSSI"))
    address_type = unpack(properties.get("AddressType"))
    tx_power = unpack(properties.get("TxPower"))

    timestamp = datetime.now().astimezone().strftime("%H:%M:%S")

    print(f"\n[{event}] {timestamp}")
    print(f"  Address:      {address}")
    print(f"  Name:         {name or 'Unknown'}")
    print(f"  Address type: {address_type or 'Unknown'}")
    print(f"  RSSI:         {rssi if rssi is not None else 'Not currently reported'}")

    if rssi is not None:
        print("  RSSI unit:    dBm")

    if tx_power is not None:
        print(f"  TX Power:     {tx_power} dBm")

    manufacturer_data = unpack(properties.get("ManufacturerData"))
    if manufacturer_data:
        print("  Manufacturer data:")
        for company_id, data in manufacturer_data.items():
            print(f"    0x{company_id:04X}: {format_data(data)}")

    service_data = unpack(properties.get("ServiceData"))
    if service_data:
        print("  Service data:")
        for uuid, data in service_data.items():
            print(f"    {uuid}: {format_data(data)}")

    uuids = unpack(properties.get("UUIDs"))
    if uuids:
        print(f"  Service UUIDs: {', '.join(uuids)}")


def on_interfaces_added(
    connection,
    sender,
    object_path,
    interface_name,
    signal_name,
    parameters,
    user_data,
):
    path, interfaces = parameters.unpack()

    if not path.startswith(DEVICE_PREFIX):
        return

    properties = interfaces.get(DEVICE_INTERFACE)
    if properties is None:
        return

    device_cache = user_data["devices"]
    device_cache[path] = dict(properties)

    print_device(path, device_cache[path], "DEVICE DISCOVERED")


def on_properties_changed(
    connection,
    sender,
    object_path,
    interface_name,
    signal_name,
    parameters,
    user_data,
):
    if not object_path.startswith(DEVICE_PREFIX):
        return

    changed_interface, changed, invalidated = parameters.unpack()

    if changed_interface != DEVICE_INTERFACE:
        return

    if not (RELEVANT_PROPERTIES.intersection(changed)
            or RELEVANT_PROPERTIES.intersection(invalidated)):
        return

    device_cache = user_data["devices"]
    properties = device_cache.setdefault(object_path, {})

    # Merge changed properties into the cached device state.
    properties.update(changed)

    # Remove properties BlueZ explicitly marked as invalidated.
    for property_name in invalidated:
        properties.pop(property_name, None)

    print_device(object_path, properties, "DEVICE UPDATED")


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
    args = parser.parse_args()

    if args.duration < 1 or args.duration > 300:
        parser.error("Duration must be between 1 and 300 seconds.")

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

    # Initialize cache with devices already known to BlueZ.
    device_cache = {
        path: dict(interfaces[DEVICE_INTERFACE])
        for path, interfaces in objects.items()
        if path.startswith(DEVICE_PREFIX)
        and DEVICE_INTERFACE in interfaces
    }

    state = {"devices": device_cache}

    print("BluetoothSniffer - Passive BLE Scanner")
    print("=" * 46)
    print(f"Adapter: {ADAPTER_PATH}")
    print(f"Duration: {args.duration} seconds")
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
                    f"\nWARNING: Could not stop discovery cleanly: {error}"
                )

        for subscription_id in subscriptions:
            bus.signal_unsubscribe(subscription_id)

    print("BLE scan finished.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())