
"""Shared passive Bluetooth discovery helpers for BlueZ D-Bus."""

from gi.repository import Gio, GLib

from bluetooth_sniffer.models import (
    BluetoothTransport,
    DeviceObservation,
)

BLUEZ_SERVICE = "org.bluez"
OBJECT_MANAGER = "org.freedesktop.DBus.ObjectManager"
PROPERTIES_INTERFACE = "org.freedesktop.DBus.Properties"
ADAPTER_INTERFACE = "org.bluez.Adapter1"
DEVICE_INTERFACE = "org.bluez.Device1"

DEFAULT_ADAPTER_PATH = "/org/bluez/hci0"
DEFAULT_DEVICE_PREFIX = DEFAULT_ADAPTER_PATH + "/dev_"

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
    "Class",
    "Icon",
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


def normalize_device_observation(
    path,
    properties,
    transport,
):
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
        transport=transport,
    )


def emit_observation(path, properties, event, state):
    """Normalize a device and pass it to the configured observer."""
    observation = normalize_device_observation(
        path,
        properties,
        state.get("transport", BluetoothTransport.UNKNOWN)
    )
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

    device_prefix = user_data.get(
        "device_prefix",
        DEFAULT_DEVICE_PREFIX,
    )

    if not path.startswith(device_prefix):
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
    device_prefix = user_data.get(
        "device_prefix",
        DEFAULT_DEVICE_PREFIX,
    )

    if not object_path.startswith(device_prefix):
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
