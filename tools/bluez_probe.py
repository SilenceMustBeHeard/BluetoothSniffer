
from gi.repository import Gio, GLib


BLUEZ_SERVICE = "org.bluez"
OBJECT_MANAGER = "org.freedesktop.DBus.ObjectManager"
ADAPTER_PATH = "/org/bluez/hci0"


def get_managed_objects():
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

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


def get_property(properties, name):
    value = properties.get(name)

    if hasattr(value, "unpack"):
        return value.unpack()

    return value


def main():
    print("BluetoothSniffer - BlueZ D-Bus Probe")
    print("=" * 42)

    objects = get_managed_objects()

    adapter = objects.get(ADAPTER_PATH, {})
    properties = adapter.get("org.bluez.Adapter1")

    if properties is None:
        print("ERROR: Intel hci0 adapter not found in BlueZ.")
        return 1

    print("\n[ADAPTER]")
    for name in (
        "Address",
        "Name",
        "Alias",
        "Powered",
        "Discovering",
        "AddressType",
    ):
        value = get_property(properties, name)
        if value is not None:
            print(f"{name}: {value}")

    print("\n[DISCOVERED DEVICE OBJECTS]")

    device_count = 0

    for path, interfaces in sorted(objects.items()):
        device = interfaces.get("org.bluez.Device1")

        if device is None or not path.startswith(ADAPTER_PATH + "/"):
            continue

        device_count += 1

        address = get_property(device, "Address")
        name = get_property(device, "Name")
        alias = get_property(device, "Alias")
        rssi = get_property(device, "RSSI")
        address_type = get_property(device, "AddressType")

        print(f"\nDevice {device_count}:")
        print(f"  Address: {address}")
        print(f"  Name: {name or alias or 'Unknown'}")
        print(f"  Address type: {address_type}")
        print(f"  RSSI: {rssi}")

    print(f"\nTotal cached device objects: {device_count}")
    print("\nD-Bus communication successful.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
PY