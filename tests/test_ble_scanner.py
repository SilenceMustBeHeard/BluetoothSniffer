
"""Tests for BLE scanner helpers and observation normalization."""

from gi.repository import GLib

from bluetooth_sniffer.models import DeviceObservation
from bluetooth_sniffer.scanner.ble_scanner import (
    format_data,
    get_device_address,
    normalize_device_observation,
    unpack,
)

DEVICE_PATH = "/org/bluez/hci0/dev_DC_23_51_C3_44_73"


def test_unpack_glib_variant():
    value = GLib.Variant("s", "BluetoothSniffer")

    assert unpack(value) == "BluetoothSniffer"


def test_unpack_regular_value():
    assert unpack("BLE") == "BLE"


def test_get_device_address():
    assert get_device_address(DEVICE_PATH) == "DC:23:51:C3:44:73"


def test_format_data_bytes():
    payload = bytes([0x00, 0x03, 0xFF])

    assert format_data(payload) == "00 03 FF"


def test_format_data_dictionary():
    payload = {
        "service-uuid": bytes([0x01, 0x02, 0x03])
    }

    assert format_data(payload) == {
        "service-uuid": "01 02 03"
    }


def test_format_data_integer_list():
    payload = [0x00, 0xAA, 0xFF]

    assert format_data(payload) == "00 AA FF"


def test_normalize_device_observation():
    properties = {
        "Address": "DC:23:51:C3:44:73",
        "Name": "Test Device",
        "AddressType": "public",
        "RSSI": -65,
        "TxPower": 4,
        "ManufacturerData": {
            0x004C: bytes([0x02, 0x15, 0xAA]),
        },
        "ServiceData": {
            "0000180F-0000-1000-8000-00805F9B34FB": bytes([0x64]),
        },
        "UUIDs": [
            "0000180F-0000-1000-8000-00805F9B34FB",
        ],
        "Connectable": True,
    }

    observation = normalize_device_observation(DEVICE_PATH, properties)

    assert isinstance(observation, DeviceObservation)
    assert observation.address == "DC:23:51:C3:44:73"
    assert observation.name == "Test Device"
    assert observation.address_type == "public"
    assert observation.rssi == -65
    assert observation.tx_power == 4
    assert observation.manufacturer_data == {
        0x004C: "02 15 AA",
    }
    assert observation.service_data == {
        "0000180F-0000-1000-8000-00805F9B34FB": "64",
    }
    assert observation.uuids == (
        "0000180F-0000-1000-8000-00805F9B34FB",
    )
    assert observation.connectable is True


def test_normalize_uses_alias_when_name_is_missing():
    observation = normalize_device_observation(
        DEVICE_PATH,
        {"Alias": "Alias Device"},
    )

    assert observation.name == "Alias Device"


def test_normalize_uses_object_path_when_address_is_missing():
    observation = normalize_device_observation(
        DEVICE_PATH,
        {},
    )

    assert observation.address == "DC:23:51:C3:44:73"


def test_normalize_preserves_missing_optional_properties():
    observation = normalize_device_observation(
        DEVICE_PATH,
        {},
    )

    assert observation.name is None
    assert observation.address_type is None
    assert observation.rssi is None
    assert observation.tx_power is None
    assert dict(observation.manufacturer_data) == {}
    assert dict(observation.service_data) == {}
    assert observation.uuids == ()
    assert observation.connectable is None


def test_normalize_preserves_false_connectable_value():
    observation = normalize_device_observation(
        DEVICE_PATH,
        {"Connectable": False},
    )

    assert observation.connectable is False
