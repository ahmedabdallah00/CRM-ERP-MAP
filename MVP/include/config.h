#pragma once

#include <Arduino.h>

namespace Config {

// Change these for your plant network before flashing.
constexpr char WIFI_SSID[] = "4DT.io";
constexpr char WIFI_PASSWORD[] = "23756229";

constexpr char MQTT_HOST[] = "192.168.1.10";
constexpr uint16_t MQTT_PORT = 1883;
constexpr char MQTT_CLIENT_ID[] = "garment-line1-machine01";

constexpr char FACTORY_ID[] = "factory";
constexpr char LINE_ID[] = "line1";
constexpr char MACHINE_ID[] = "machine01";
constexpr char FIRMWARE_VERSION[] = "0.1.0-mvp";

constexpr char TOPIC_STATUS[] = "factory/line1/machine01/status";
constexpr char TOPIC_EVENTS[] = "factory/line1/machine01/events";
constexpr char TOPIC_OPERATOR[] = "factory/line1/machine01/operator";

constexpr uint32_t WIFI_RECONNECT_INTERVAL_MS = 5000;
constexpr uint32_t MQTT_RECONNECT_INTERVAL_MS = 3000;
constexpr uint32_t HEARTBEAT_INTERVAL_MS = 30000;
constexpr uint32_t DISPLAY_REFRESH_INTERVAL_MS = 500;
constexpr uint32_t RFID_POLL_INTERVAL_MS = 250;
constexpr uint32_t MACHINE_SIM_INTERVAL_MS = 7000;
constexpr uint32_t PRODUCTION_INCREMENT_INTERVAL_MS = 2500;
constexpr uint32_t BUTTON_DEBOUNCE_MS = 80;

constexpr uint8_t PIN_PN532_SDA = 21;
constexpr uint8_t PIN_PN532_SCL = 22;
constexpr uint8_t PIN_MACHINE_BUTTON = 32;
constexpr uint8_t PIN_TFT_BACKLIGHT = 4;

constexpr uint8_t MQTT_QOS = 1;
constexpr bool MQTT_RETAIN_STATUS = true;
constexpr bool MQTT_RETAIN_EVENT = false;

}  // namespace Config
