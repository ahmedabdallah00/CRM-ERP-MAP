#pragma once

#include <ArduinoJson.h>
#include <AsyncMqttClient.h>

#include "event_manager.h"

class MqttManager {
 public:
  explicit MqttManager(EventManager& eventManager);

  void begin();
  void update(bool wifiConnected);
  bool isConnected() const;
  const char* statusText() const;
  void publishStatus(const FactoryEvent& event);

 private:
  void connect();
  void handleEvent(const FactoryEvent& event);
  void publishEvent(const FactoryEvent& event);
  void publishOperator(const FactoryEvent& event);
  void publishJson(const char* topic, const FactoryEvent& event, bool retain);
  void fillEventDocument(JsonDocument& doc, const FactoryEvent& event, const char* messageClass) const;

  EventManager& eventManager_;
  AsyncMqttClient client_;
  uint32_t lastReconnectAttemptMs_ = 0;
  bool mqttConnected_ = false;
};
