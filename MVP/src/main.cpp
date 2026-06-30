#include <Arduino.h>

#include "config.h"
#include "display_manager.h"
#include "event_manager.h"
#include "machine_manager.h"
#include "mqtt_manager.h"
#include "rfid_manager.h"
#include "wifi_manager.h"

EventManager eventManager;
WiFiManager wifiManager(eventManager);
MachineManager machineManager(eventManager);
RfidManager rfidManager(eventManager);
MqttManager mqttManager(eventManager);
DisplayManager displayManager(wifiManager, mqttManager, machineManager);

uint32_t lastHeartbeatMs = 0;

void emitHeartbeat() {
  FactoryEvent event{};
  event.type = EventType::Heartbeat;
  event.timestampMs = millis();
  event.machineState = machineManager.state();
  event.productionCount = machineManager.productionCount();
  strlcpy(event.operatorId, machineManager.currentOperatorId(), sizeof(event.operatorId));
  event.source = "firmware";
  eventManager.emit(event);
}

void setup() {
  Serial.begin(115200);
  Serial.println();
  Serial.println("[boot] ESP32 Garment Factory Monitoring MVP");

  eventManager.subscribe([](const FactoryEvent& event) {
    if (event.type == EventType::OperatorLoggedIn) {
      machineManager.setOperator(event.operatorId);
    }
  });

  machineManager.begin();
  wifiManager.begin();
  rfidManager.begin();
  mqttManager.begin();
  displayManager.begin();

  emitHeartbeat();
}

void loop() {
  wifiManager.update();
  mqttManager.update(wifiManager.isConnected());
  rfidManager.update();
  machineManager.update();
  displayManager.update();

  if (millis() - lastHeartbeatMs >= Config::HEARTBEAT_INTERVAL_MS) {
    lastHeartbeatMs = millis();
    emitHeartbeat();
  }
}
