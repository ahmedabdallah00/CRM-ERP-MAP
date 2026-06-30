#include "wifi_manager.h"

#include "config.h"

WiFiManager::WiFiManager(EventManager& eventManager) : eventManager_(eventManager) {}

void WiFiManager::begin() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);
  connect();
}

void WiFiManager::update() {
  const bool connected = isConnected();

  if (connected != wasConnected_) {
    wasConnected_ = connected;
    emitConnectionEvent(connected ? EventType::WifiConnected : EventType::WifiDisconnected);
    Serial.printf("[wifi] %s\n", connected ? "connected" : "disconnected");
  }

  if (!connected && millis() - lastReconnectAttemptMs_ >= Config::WIFI_RECONNECT_INTERVAL_MS) {
    connect();
  }
}

bool WiFiManager::isConnected() const {
  return WiFi.status() == WL_CONNECTED;
}

const char* WiFiManager::statusText() const {
  return isConnected() ? "ONLINE" : "OFFLINE";
}

IPAddress WiFiManager::localIp() const {
  return WiFi.localIP();
}

void WiFiManager::connect() {
  lastReconnectAttemptMs_ = millis();
  Serial.printf("[wifi] connecting to %s\n", Config::WIFI_SSID);
  WiFi.disconnect(false, false);
  WiFi.begin(Config::WIFI_SSID, Config::WIFI_PASSWORD);
}

void WiFiManager::emitConnectionEvent(EventType type) {
  FactoryEvent event{};
  event.type = type;
  event.timestampMs = millis();
  event.machineState = MachineState::Idle;
  event.productionCount = 0;
  strlcpy(event.operatorId, "-", sizeof(event.operatorId));
  event.source = "wifi";
  eventManager_.emit(event);
}
