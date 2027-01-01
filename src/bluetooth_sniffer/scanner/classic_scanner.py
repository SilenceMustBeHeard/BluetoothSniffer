
"""Passive Bluetooth Classic discovery using the shared BlueZ engine."""

import argparse

from gi.repository import GLib

from bluetooth_sniffer.models import BluetoothTransport
from bluetooth_sniffer.scanner.bluez_discovery import (
    DEFAULT_ADAPTER_PATH,
    DEVICE_INTERFACE,
    format_data,
    get_device_address,
    on_interfaces_added,
    on_properties_changed,
    unpack,
)
from bluetooth_sniffer.scanner.bluez_discovery import (
    normalize_device_observation as normalize_bluez_observation,
)
from bluetooth_sniffer.scanner.discovery_engine import run_discovery
from bluetooth_sniffer.storage import Database, DeviceRepository
from bluetooth_sniffer.tracker import DeviceTracker, TrackedDevice

__all__ = [
    "DEVICE_INTERFACE",
    "DEVICE_PREFIX",
    "format_data",
    "get_device_address",
    "normalize_device_observation",
    "on_interfaces_added",
    "on_properties_changed",
    "unpack",
]

ADAPTER_PATH = DEFAULT_ADAPTER_PATH
DEVICE_PREFIX = ADAPTER_PATH + "/dev_"


def normalize_device_observation(path, properties):
    """Normalize a BlueZ device as a Classic observation."""
    return normalize_bluez_observation(
        path,
        properties,
        BluetoothTransport.CLASSIC,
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

    print(f"First seen:   {tracked_device.first_seen.isoformat()}")
    print(f"Last seen:    {tracked_device.last_seen.isoformat()}")
    print(f"Observations: {tracked_device.observation_count}")


def main():
    """Run passive Bluetooth Classic discovery and persist observations."""
    parser = argparse.ArgumentParser(
        description="Passive Bluetooth Classic discovery using BlueZ D-Bus."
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
        run_discovery(
            adapter_path=ADAPTER_PATH,
            transport=BluetoothTransport.CLASSIC,
            duration=args.duration,
            repository=repository,
            tracker=tracker,
            on_tracked_device=print_tracked_device,
        )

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
