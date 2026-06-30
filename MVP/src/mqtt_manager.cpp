#include "mqtt_manager.h"

#include <cstring>

#include "config.h"

MqttManager::MqttManager(EventManager& eventManager) : eventManager_(eventManager) {}

void MqttManager::begin() {
  client_.setClientId(Config::MQTT_CLIENT_ID);
  client_.setServer(Config::MQTT_HOST, Config::MQTT_PORT);
  client_.setKeepAlive(30);
  client_.setCleanSession(true);

  client_.onConnect([this](bool sessionPresent) {
    mqttConnected_ = true;
    Serial.printf("[mqtt] connected sessionPresent=%s\n", sessionPresent ? "true" : "false");

    FactoryEvent event{};
    event.type = EventType::MqttConnected;
    event.timestampMs = millis();
    event.machineState = MachineState::Idle;
    event.productionCount = 0;
    strlcpy(event.operatorId, "-", sizeof(event.operatorId));
    event.source = "mqtt";
    eventManager_.emit(event);
  });

  client_.onDisconnect([this](AsyncMqttClientDisconnectReason reason) {
    mqttConnected_ = false;
    Serial.printf("[mqtt] disconnected reason=%u\n", static_cast<uint8_t>(reason));

    FactoryEvent event{};
    event.type = EventType::MqttDisconnected;
    event.timestampMs = millis();
    event.machineState = MachineState::Idle;
    event.productionCount = 0;
    strlcpy(event.operatorId, "-", sizeof(event.operatorId));
    event.source = "mqtt";
    eventManager_.emit(event);
  });

  eventManager_.subscribe([this](const FactoryEvent& event) { handleEvent(event); });
}

void MqttManager::update(bool wifiConnected) {
  if (!wifiConnected) {
    return;
  }

  if (!client_.connected() && millis() - lastReconnectAttemptMs_ >= Config::MQTT_RECONNECT_INTERVAL_MS) {
    connect();
  }
}

bool MqttManager::isConnected() const {
  return mqttConnected_ && client_.connected();
}

const char* MqttManager::statusText() const {
  return isConnected() ? "ONLINE" : "OFFLINE";
}

void MqttManager::publishStatus(const FactoryEvent& event) {
  publishJson(Config::TOPIC_STATUS, event, Config::MQTT_RETAIN_STATUS);
}

void MqttManager::connect() {
  lastReconnectAttemptMs_ = millis();
  Serial.printf("[mqtt] connecting to %s:%u\n", Config::MQTT_HOST, Config::MQTT_PORT);
  client_.connect();
}

void MqttManager::handleEvent(const FactoryEvent& event) {
  if (!isConnected()) {
    return;
  }

  switch (event.type) {
    case EventType::OperatorLoggedIn:
      publishOperator(event);
      publishEvent(event);
      publishStatus(event);
      break;
    case EventType::MachineStarted:
    case EventType::MachineStopped:
    case EventType::ProductionIncremented:
    case EventType::Heartbeat:
      publishEvent(event);
      publishStatus(event);
      break;
    case EventType::WifiConnected:
    case EventType::WifiDisconnected:
    case EventType::MqttConnected:
    case EventType::MqttDisconnected:
      publishStatus(event);
      break;
  }
}

void MqttManager::publishEvent(const FactoryEvent& event) {
  publishJson(Config::TOPIC_EVENTS, event, Config::MQTT_RETAIN_EVENT);
}

void MqttManager::publishOperator(const FactoryEvent& event) {
  publishJson(Config::TOPIC_OPERATOR, event, Config::MQTT_RETAIN_STATUS);
}

void MqttManager::publishJson(const char* topic, const FactoryEvent& event, bool retain) {
  JsonDocument doc;
  fillEventDocument(doc, event, strcmp(topic, Config::TOPIC_STATUS) == 0 ? "status" : "event");

  char payload[512];
  const size_t length = serializeJson(doc, payload, sizeof(payload));
  if (length == 0 || length >= sizeof(payload)) {
    Serial.printf("[mqtt] payload too large topic=%s length=%u\n", topic, static_cast<unsigned>(length));
    return;
  }

  const uint16_t packetId = client_.publish(topic, Config::MQTT_QOS, retain, payload, length);
  Serial.printf("[mqtt] publish topic=%s packetId=%u payload=%s\n", topic, packetId, payload);
}

void MqttManager::fillEventDocument(JsonDocument& doc,
                                    const FactoryEvent& event,
                                    const char* messageClass) const {
  doc["message_class"] = messageClass;
  doc["event"] = eventTypeToString(event.type);
  doc["factory_id"] = Config::FACTORY_ID;
  doc["line_id"] = Config::LINE_ID;
  doc["machine_id"] = Config::MACHINE_ID;
  doc["firmware_version"] = Config::FIRMWARE_VERSION;
  doc["timestamp_ms"] = event.timestampMs;
  doc["operator_id"] = event.operatorId;
  doc["machine_state"] = machineStateToString(event.machineState);
  doc["production_count"] = event.productionCount;
  doc["source"] = event.source;
  doc["mqtt_connected"] = isConnected();
}
