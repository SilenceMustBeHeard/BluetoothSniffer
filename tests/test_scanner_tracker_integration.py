
"""Tests for BLE scanner and device tracker integration."""

from datetime import UTC, datetime, timedelta

from bluetooth_sniffer.models import DeviceObservation
from bluetooth_sniffer.scanner.tracker_integration import (
    create_tracker_callback,
)
from bluetooth_sniffer.tracker import DeviceTracker

ADDRESS = "DC:23:51:C3:44:73"


def make_observation(
    address: str,
    observed_at: datetime,
    rssi: int,
) -> DeviceObservation:
    """Create a test device observation."""

    return DeviceObservation(
        address=address,
        observed_at=observed_at,
        name="Integration Test Device",
        rssi=rssi,
    )


def test_discovered_observation_reaches_tracker() -> None:
    tracker = DeviceTracker()
    received = []

    callback = create_tracker_callback(
        tracker,
        lambda device, event: received.append((device, event)),
    )

    timestamp = datetime.now(UTC)
    observation = make_observation(
        ADDRESS,
        timestamp,
        -65,
    )

    callback(observation, "DEVICE DISCOVERED")

    tracked = tracker.get(ADDRESS)

    assert tracked is not None
    assert tracked.observation_count == 1
    assert tracked.latest_observation == observation
    assert len(received) == 1
    assert received[0][0] == tracked
    assert received[0][1] == "DEVICE DISCOVERED"


def test_updated_observation_updates_existing_device() -> None:
    tracker = DeviceTracker()
    received = []

    callback = create_tracker_callback(
        tracker,
        lambda device, event: received.append((device, event)),
    )

    first_time = datetime.now(UTC)
    second_time = first_time + timedelta(seconds=5)

    first = make_observation(ADDRESS, first_time, -65)
    second = make_observation(ADDRESS, second_time, -48)

    callback(first, "DEVICE DISCOVERED")
    callback(second, "DEVICE UPDATED")

    tracked = tracker.get(ADDRESS)

    assert tracked is not None
    assert tracked.observation_count == 2
    assert tracked.first_seen == first_time
    assert tracked.last_seen == second_time
    assert tracked.latest_observation.rssi == -48

    assert len(received) == 2
    assert received[1][0] == tracked
    assert received[1][1] == "DEVICE UPDATED"


def test_callback_keeps_different_devices_separate() -> None:
    tracker = DeviceTracker()

    callback = create_tracker_callback(
        tracker,
        lambda device, event: None,
    )

    timestamp = datetime.now(UTC)

    callback(
        make_observation(ADDRESS, timestamp, -65),
        "DEVICE DISCOVERED",
    )

    callback(
        make_observation(
            "AA:BB:CC:DD:EE:FF",
            timestamp,
            -72,
        ),
        "DEVICE DISCOVERED",
    )

    assert len(tracker.get_all()) == 2
    assert tracker.get(ADDRESS) is not None
    assert tracker.get("AA:BB:CC:DD:EE:FF") is not None
