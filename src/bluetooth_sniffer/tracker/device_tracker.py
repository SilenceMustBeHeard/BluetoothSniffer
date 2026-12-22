
"""In-memory tracking of observed Bluetooth devices."""

from dataclasses import dataclass
from datetime import datetime

from bluetooth_sniffer.models import DeviceObservation


@dataclass(frozen=True, slots=True)
class TrackedDevice:
    """Aggregated state for a Bluetooth device."""

    address: str
    first_seen: datetime
    last_seen: datetime
    observation_count: int
    latest_observation: DeviceObservation


class DeviceTracker:
    """Maintain the latest known state of observed Bluetooth devices."""

    def __init__(self) -> None:
        self._devices: dict[str, TrackedDevice] = {}

    @property
    def device_count(self) -> int:
        """Return the number of tracked devices."""
        return len(self._devices)

    @staticmethod
    def _normalize_address(address: str) -> str:
        """Normalize a Bluetooth address for consistent lookup."""

        normalized = address.strip().upper()

        if not normalized:
            raise ValueError("Device address cannot be empty.")

        return normalized

    def update(self, observation: DeviceObservation) -> TrackedDevice:
        """Add an observation or update an existing tracked device."""

        address = self._normalize_address(observation.address)
        existing = self._devices.get(address)

        if existing is None:
            tracked_device = TrackedDevice(
                address=address,
                first_seen=observation.observed_at,
                last_seen=observation.observed_at,
                observation_count=1,
                latest_observation=observation,
            )
        else:
            first_seen = min(
                existing.first_seen,
                observation.observed_at,
            )
            last_seen = max(
                existing.last_seen,
                observation.observed_at,
            )

            latest_observation = existing.latest_observation

            if (
                observation.observed_at
                >= existing.latest_observation.observed_at
            ):
                latest_observation = observation

            tracked_device = TrackedDevice(
                address=address,
                first_seen=first_seen,
                last_seen=last_seen,
                observation_count=existing.observation_count + 1,
                latest_observation=latest_observation,
            )

        self._devices[address] = tracked_device
        return tracked_device

    def restore(self, tracked_device: TrackedDevice) -> None:
        """Restore a previously persisted tracked device."""

        address = self._normalize_address(tracked_device.address)

        if address != self._normalize_address(
            tracked_device.latest_observation.address
        ):
            raise ValueError(
                "Tracked device address does not match its latest observation."
            )

        self._devices[address] = TrackedDevice(
            address=address,
            first_seen=tracked_device.first_seen,
            last_seen=tracked_device.last_seen,
            observation_count=tracked_device.observation_count,
            latest_observation=tracked_device.latest_observation,
        )

    def get(self, address: str) -> TrackedDevice | None:
        """Return a tracked device by Bluetooth address."""

        normalized = self._normalize_address(address)
        return self._devices.get(normalized)

    def get_all(self) -> tuple[TrackedDevice, ...]:
        """Return a snapshot of all tracked devices."""

        return tuple(self._devices.values())

    def clear(self) -> None:
        """Remove all tracked devices."""

        self._devices.clear()
