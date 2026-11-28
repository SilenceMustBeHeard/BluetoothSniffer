from gi.repository import GLib

from bluetooth_sniffer.scanner.ble_scanner import (
    format_data,
    get_device_address,
    unpack,
)


def test_unpack_glib_variant():
    value = GLib.Variant("s", "BluetoothSniffer")

    assert unpack(value) == "BluetoothSniffer"


def test_unpack_regular_value():
    assert unpack("BLE") == "BLE"


def test_get_device_address():
    path = "/org/bluez/hci0/dev_DC_23_51_C3_44_73"

    assert get_device_address(path) == "DC:23:51:C3:44:73"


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