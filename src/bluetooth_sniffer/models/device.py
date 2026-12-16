
"""Domain models for Bluetooth device observations."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType


class BluetoothTransport(StrEnum):
    """Supported Bluetooth discovery transports."""

    BLE = "le"
    CLASSIC = "bredr"
    UNKNOWN = "unknown"


def _local_now() -> datetime:
    """Return the current timezone-aware local datetime."""

    return datetime.now().astimezone()


@dataclass(frozen=True, slots=True)
class DeviceObservation:
    """A normalized snapshot of observed Bluetooth device properties."""

    address: str
    observed_at: datetime = field(default_factory=_local_now)
    name: str | None = None
    address_type: str | None = None
    rssi: int | None = None
    tx_power: int | None = None
    manufacturer_data: Mapping[int, str] = field(default_factory=dict)
    service_data: Mapping[str, str] = field(default_factory=dict)
    uuids: tuple[str, ...] = ()
    connectable: bool | None = None
    transport: BluetoothTransport = BluetoothTransport.UNKNOWN

    def __post_init__(self) -> None:
        """Validate and protect observation data."""

        if not self.address:
            raise ValueError("Device address cannot be empty.")

        if (
            self.observed_at.tzinfo is None
            or self.observed_at.utcoffset() is None
        ):
            raise ValueError("Observation timestamp must be timezone-aware.")

        object.__setattr__(
            self,
            "transport",
            BluetoothTransport(self.transport),
        )
        object.__setattr__(
            self,
            "manufacturer_data",
            MappingProxyType(dict(self.manufacturer_data)),
        )
        object.__setattr__(
            self,
            "service_data",
            MappingProxyType(dict(self.service_data)),
        )
        object.__setattr__(self, "uuids", tuple(self.uuids))
