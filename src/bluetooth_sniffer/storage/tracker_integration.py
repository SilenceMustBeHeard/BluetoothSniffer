
"""Integration between the device tracker and SQLite storage."""

from collections.abc import Callable

from bluetooth_sniffer.models import DeviceObservation
from bluetooth_sniffer.storage import DeviceRepository
from bluetooth_sniffer.tracker import DeviceTracker, TrackedDevice


def create_persistent_tracker_callback(
    tracker: DeviceTracker,
    repository: DeviceRepository,
    on_tracked_device: Callable[[TrackedDevice, str], None],
) -> Callable[[DeviceObservation, str], None]:
    """Create a callback that tracks and persists observations."""

    def handle_observation(
        observation: DeviceObservation,
        event: str,
    ) -> None:
        tracked_device = tracker.update(observation)

        repository.save(
            tracked_device,
            observation,
        )

        on_tracked_device(tracked_device, event)

    return handle_observation
