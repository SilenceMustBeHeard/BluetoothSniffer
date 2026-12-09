
"""Integration between BLE scanner observations and the device tracker."""

from collections.abc import Callable

from bluetooth_sniffer.models import DeviceObservation
from bluetooth_sniffer.tracker import DeviceTracker, TrackedDevice


def create_tracker_callback(
    tracker: DeviceTracker,
    on_tracked_device: Callable[[TrackedDevice, str], None],
) -> Callable[[DeviceObservation, str], None]:
    """Create a callback that forwards observations to the tracker."""

    def handle_observation(
        observation: DeviceObservation,
        event: str,
    ) -> None:
        tracked_device = tracker.update(observation)
        on_tracked_device(tracked_device, event)

    return handle_observation
