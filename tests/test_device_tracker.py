
"""Tests for Bluetooth device tracking."""

from datetime import UTC, datetime, timedelta

import pytest

from bluetooth_sniffer.models import DeviceObservation
from bluetooth_sniffer.tracker import DeviceTracker, TrackedDevice

ADDRESS = "DC:23:51:C3:44:73"


def make_observation(
    observed_at: datetime,
    address: str = ADDRESS,
    rssi: int = -65,
) -> DeviceObservation:
    """Create a test observation."""

    return DeviceObservation(
        address=address,
        observed_at=observed_at,
        rssi=rssi,
    )


def test_tracker_adds_first_observation() -> None:
    tracker = DeviceTracker()
    timestamp = datetime.now(UTC)
    observation = make_observation(timestamp)

    tracked = tracker.update(observation)

    assert tracked.address == ADDRESS
    assert tracked.first_seen == timestamp
    assert tracked.last_seen == timestamp
    assert tracked.observation_count == 1
    assert tracked.latest_observation == observation


def test_tracker_updates_existing_device() -> None:
    tracker = DeviceTracker()
    first_time = datetime.now(UTC)
    second_time = first_time + timedelta(seconds=5)

    tracker.update(make_observation(first_time))
    tracked = tracker.update(
        make_observation(second_time, rssi=-72)
    )

    assert tracked.observation_count == 2
    assert tracked.first_seen == first_time
    assert tracked.last_seen == second_time
    assert tracked.latest_observation.rssi == -72


def test_tracker_normalizes_address_for_lookup() -> None:
    tracker = DeviceTracker()
    timestamp = datetime.now(UTC)

    tracker.update(make_observation(timestamp))

    assert tracker.get(ADDRESS.lower()) is not None
    assert tracker.get(ADDRESS) is not None


def test_tracker_handles_out_of_order_observations() -> None:
    tracker = DeviceTracker()
    first_time = datetime.now(UTC)
    later_time = first_time + timedelta(seconds=10)
    delayed_time = first_time + timedelta(seconds=3)

    tracker.update(make_observation(first_time))
    tracker.update(make_observation(later_time, rssi=-50))
    tracked = tracker.update(
        make_observation(delayed_time, rssi=-90)
    )

    assert tracked.observation_count == 3
    assert tracked.first_seen == first_time
    assert tracked.last_seen == later_time
    assert tracked.latest_observation.rssi == -50


def test_tracker_keeps_devices_separate() -> None:
    tracker = DeviceTracker()
    timestamp = datetime.now(UTC)

    tracker.update(make_observation(timestamp))
    tracker.update(
        make_observation(
            timestamp,
            address="AA:BB:CC:DD:EE:FF",
        )
    )

    assert len(tracker.get_all()) == 2


def test_tracker_returns_none_for_unknown_device() -> None:
    tracker = DeviceTracker()

    assert tracker.get(ADDRESS) is None


def test_tracker_clear_removes_all_devices() -> None:
    tracker = DeviceTracker()
    timestamp = datetime.now(UTC)

    tracker.update(make_observation(timestamp))
    tracker.clear()

    assert tracker.get_all() == ()
    assert tracker.get(ADDRESS) is None

def test_tracker_restores_persisted_device() -> None:
    """Restore a device without losing its tracking history."""

    first_seen = datetime(2026, 12, 1, tzinfo=UTC)
    last_seen = datetime(2026, 12, 10, tzinfo=UTC)

    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        observed_at=last_seen,
        name="Test Device",
        rssi=-65,
    )

    tracked_device = TrackedDevice(
        address="AA:BB:CC:DD:EE:FF",
        first_seen=first_seen,
        last_seen=last_seen,
        observation_count=25,
        latest_observation=observation,
    )

    tracker = DeviceTracker()
    tracker.restore(tracked_device)

    restored = tracker.get("AA:BB:CC:DD:EE:FF")

    assert restored is not None
    assert restored.address == "AA:BB:CC:DD:EE:FF"
    assert restored.first_seen == first_seen
    assert restored.last_seen == last_seen
    assert restored.observation_count == 25
    assert restored.latest_observation == observation


def test_tracker_continues_count_after_restore() -> None:
    """Continue tracking from the restored observation count."""

    first_seen = datetime(2026, 12, 1, tzinfo=UTC)
    last_seen = datetime(2026, 12, 10, tzinfo=UTC)

    previous_observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        observed_at=last_seen,
        rssi=-65,
    )

    tracked_device = TrackedDevice(
        address="AA:BB:CC:DD:EE:FF",
        first_seen=first_seen,
        last_seen=last_seen,
        observation_count=25,
        latest_observation=previous_observation,
    )

    tracker = DeviceTracker()
    tracker.restore(tracked_device)

    new_observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        observed_at=last_seen + timedelta(minutes=5),
        rssi=-58,
    )

    updated = tracker.update(new_observation)

    assert updated.observation_count == 26
    assert updated.first_seen == first_seen
    assert updated.last_seen == new_observation.observed_at
    assert updated.latest_observation == new_observation


def test_tracker_restore_rejects_mismatched_addresses() -> None:
    """Reject restored devices with inconsistent addresses."""

    timestamp = datetime(2026, 12, 10, tzinfo=UTC)

    observation = DeviceObservation(
        address="AA:BB:CC:DD:EE:FF",
        observed_at=timestamp,
    )

    tracked_device = TrackedDevice(
        address="11:22:33:44:55:66",
        first_seen=timestamp,
        last_seen=timestamp,
        observation_count=1,
        latest_observation=observation,
    )

    tracker = DeviceTracker()

    with pytest.raises(ValueError):
        tracker.restore(tracked_device)