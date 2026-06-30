# ESP32 Smart Garment Factory Monitoring MVP

Industrial IoT firmware MVP for an ESP32 DevKit V1 garment factory node. The node supports PN532 RFID operator login, TFT status UI, MQTT JSON telemetry, non-blocking machine simulation, and an event-driven architecture that can be extended toward sensors, OTA, dashboards, and digital twin synchronization.

## Architecture

```text
/src
  main.cpp
  wifi_manager.cpp
  mqtt_manager.cpp
  display_manager.cpp
  rfid_manager.cpp
  machine_manager.cpp
  event_manager.cpp

/include
  config.h
  event_types.h
  wifi_manager.h
  mqtt_manager.h
  display_manager.h
  rfid_manager.h
  machine_manager.h
  event_manager.h

/lib
  Reserved for project-local drivers and plant-specific components
```

The firmware uses a small in-process event bus. RFID, machine simulation, WiFi, MQTT, and heartbeat events flow through `EventManager`; MQTT listens to those events and publishes JSON payloads without blocking the main loop.

## Library Recommendations

Configured in `platformio.ini`:

- `marvinroger/AsyncMqttClient` for non-blocking MQTT on ESP32
- `me-no-dev/AsyncTCP` as the ESP32 async TCP transport
- `bblanchon/ArduinoJson` for compact JSON payload generation
- `bodmer/TFT_eSPI` for the SPI TFT UI
- `elechouse/PN532` for PN532 NFC/RFID over I2C

## Pin Mapping

| Module | Signal | ESP32 GPIO |
| --- | --- | --- |
| PN532 I2C | SDA | GPIO 21 |
| PN532 I2C | SCL | GPIO 22 |
| TFT SPI | SCLK | GPIO 18 |
| TFT SPI | MOSI | GPIO 23 |
| TFT SPI | MISO | GPIO 19 |
| TFT SPI | CS | GPIO 5 |
| TFT SPI | DC | GPIO 16 |
| TFT SPI | RST | GPIO 17 |
| TFT Backlight | BL | GPIO 4 |
| Machine Button | Input to GND | GPIO 32 |

The TFT is configured as a 128x128 ST7735 display in `platformio.ini`. If your 1.5 inch display uses a different controller or resolution, change the `TFT_eSPI` build flags there.

## Wiring Notes

- ESP32 `3V3` to PN532 `VCC` and TFT `VCC` if your modules support 3.3 V logic.
- ESP32 `GND` to all module grounds.
- PN532 in I2C mode: connect `SDA` to GPIO 21 and `SCL` to GPIO 22.
- TFT SPI: connect `SCK/SCLK`, `MOSI/SDA`, `MISO` if present, `CS`, `DC/A0`, `RST`, and `BL`.
- Button simulation: connect GPIO 32 to one side of a normally open push button, the other side to GND. Firmware uses `INPUT_PULLUP`.

Use level shifting if any display or RFID breakout is not 3.3 V logic tolerant.

## MQTT Topics

```text
factory/line1/machine01/status
factory/line1/machine01/events
factory/line1/machine01/operator
```

Example event payload:

```json
{
  "message_class": "event",
  "event": "production_incremented",
  "factory_id": "factory",
  "line_id": "line1",
  "machine_id": "machine01",
  "firmware_version": "0.1.0-mvp",
  "timestamp_ms": 123456,
  "operator_id": "OP-04AABBCC",
  "machine_state": "running",
  "production_count": 42,
  "source": "machine",
  "mqtt_connected": true
}
```

Supported production events:

- `operator_logged_in`
- `machine_started`
- `machine_stopped`
- `production_incremented`
- `heartbeat`

Internal connectivity events are also emitted for UI/status synchronization.

## Setup

1. Install PlatformIO.
2. Update `include/config.h` with WiFi SSID, WiFi password, MQTT broker host, line ID, and machine ID.
3. Confirm TFT controller flags in `platformio.ini`.
4. Build:

```bash
pio run
```

5. Upload:

```bash
pio run --target upload
```

6. Monitor serial logs:

```bash
pio device monitor
```

## Runtime Behavior

- WiFi reconnects automatically using `millis()` timers.
- MQTT reconnects only when WiFi is online.
- PN532 is polled periodically with a short timeout.
- Machine state can be toggled by button and also cycles by timer for MVP simulation.
- Production count increments only while the simulated machine is running.
- TFT shows WiFi, MQTT, machine ID, operator ID, production count, and color-coded state.

## Scalability Notes

- Add vibration/current sensors as new manager classes that emit events through `EventManager`.
- Add OTA as a separate service module triggered from setup/update without blocking the loop.
- Add digital twin sync by publishing retained shadow/status documents and subscribing to desired-state command topics.
- Add command topics such as `factory/line1/machine01/cmd` for remote reset, calibration, or simulation control.
- For production, move secrets out of `config.h`, add TLS credentials, device provisioning, watchdog policy, persistent counters, and backend acknowledgements.
