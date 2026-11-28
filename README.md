# BluetoothSniffer

A modular Linux desktop application for passive Bluetooth Classic and Bluetooth Low Energy (BLE) discovery and monitoring.

## Features

### Implemented

- Passive BLE discovery through BlueZ D-Bus.
- Bluetooth adapter validation.
- Device discovery and property updates.
- Device address and name collection.
- RSSI monitoring.
- Manufacturer Data and Service Data collection.
- Service UUID discovery.
- Configurable scan duration.
- Graceful scan termination.
- BlueZ D-Bus diagnostic probe.

### Planned

- Bluetooth Classic discovery.
- Device tracking and observation history.
- SQLite database.
- Live RSSI visualization.
- Approximate signal-strength categories.
- PySide6 desktop interface.
- CSV and JSON export.
- Multiple adapter support.

## Technology Stack

- Python
- PySide6 / Qt 6
- PyGObject (Gio / GLib)
- BlueZ D-Bus API
- SQLite
- PyQtGraph
- Pytest

## Architecture

The application is designed around independent modules:

- Core: configuration and data models.
- Adapters: Bluetooth adapter management.
- Scanner: Bluetooth Classic and BLE discovery.
- Tracker: device observation and history.
- Database: persistent storage.
- Proximity: RSSI analysis.
- Reporting: CSV and JSON export.
- GUI: desktop interface and visualizations.

Bluetooth operations will run outside the GUI thread. Database operations will also be isolated from the GUI thread.

## Running the BLE Scanner

The current scanner uses the primary BlueZ adapter `hci0`.

```bash
python src/bluetooth_sniffer/scanner/ble_scanner.py --duration 15
```

The duration can be configured between 1 and 300 seconds.

The scanner uses BlueZ D-Bus and does not pair with or connect to discovered devices.

## Testing

Run the automated tests:

```bash
pytest
```

## Data Collection Limitations

Bluetooth observations are sampled through BlueZ D-Bus. They do not represent every raw Bluetooth advertising packet.

BlueZ may suppress duplicate advertisement updates. The application therefore cannot guarantee capture of every advertising event.

RSSI is an approximate signal-strength indicator, not a precise distance measurement. Walls, antenna orientation, transmission power and environmental conditions can affect readings.

Reliable indoor positioning would require multiple receivers and environmental calibration.

## Operating Scope

BluetoothSniffer is designed for passive discovery and monitoring.

It does not implement jamming, disruption, unauthorized pairing, exploitation or credential collection.

## Development Status

Early development — initial BLE scanner prototype implemented and functionally tested on Arch Linux with BlueZ.

## License

MIT