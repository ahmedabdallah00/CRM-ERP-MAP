#pragma once

#include <TFT_eSPI.h>

#include "machine_manager.h"
#include "mqtt_manager.h"
#include "wifi_manager.h"

class DisplayManager {
 public:
  DisplayManager(WiFiManager& wifiManager, MqttManager& mqttManager, MachineManager& machineManager);

  void begin();
  void update();

 private:
  uint16_t stateColor(MachineState state) const;
  void drawStaticFrame();
  void drawStatusPill(int16_t x, int16_t y, const char* label, bool online);
  void drawField(int16_t x, int16_t y, const char* label, const char* value, uint16_t valueColor);

  WiFiManager& wifiManager_;
  MqttManager& mqttManager_;
  MachineManager& machineManager_;
  TFT_eSPI tft_;
  uint32_t lastRefreshMs_ = 0;
};
