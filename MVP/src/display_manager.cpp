#include "display_manager.h"

#include "config.h"

DisplayManager::DisplayManager(WiFiManager& wifiManager,
                               MqttManager& mqttManager,
                               MachineManager& machineManager)
    : wifiManager_(wifiManager), mqttManager_(mqttManager), machineManager_(machineManager) {}

void DisplayManager::begin() {
  pinMode(Config::PIN_TFT_BACKLIGHT, OUTPUT);
  digitalWrite(Config::PIN_TFT_BACKLIGHT, HIGH);

  tft_.init();
  tft_.setRotation(0);
  tft_.fillScreen(TFT_BLACK);
  drawStaticFrame();
  Serial.println("[display] TFT ready");
}

void DisplayManager::update() {
  if (millis() - lastRefreshMs_ < Config::DISPLAY_REFRESH_INTERVAL_MS) {
    return;
  }

  lastRefreshMs_ = millis();

  drawStatusPill(4, 20, "WIFI", wifiManager_.isConnected());
  drawStatusPill(67, 20, "MQTT", mqttManager_.isConnected());

  drawField(4, 45, "MACHINE", Config::MACHINE_ID, TFT_WHITE);
  drawField(4, 63, "OPERATOR", machineManager_.currentOperatorId(), TFT_CYAN);

  char countBuffer[16];
  snprintf(countBuffer, sizeof(countBuffer), "%lu",
           static_cast<unsigned long>(machineManager_.productionCount()));
  drawField(4, 81, "COUNT", countBuffer, TFT_YELLOW);

  tft_.fillRect(4, 101, 120, 22, TFT_BLACK);
  tft_.drawRect(4, 101, 120, 22, TFT_DARKGREY);
  tft_.setTextColor(TFT_WHITE, TFT_BLACK);
  tft_.setTextSize(1);
  tft_.setCursor(8, 108);
  tft_.print("STATE");

  const uint16_t color = stateColor(machineManager_.state());
  tft_.fillRect(62, 104, 58, 16, color);
  tft_.setTextColor(TFT_BLACK, color);
  tft_.setCursor(67, 109);
  tft_.print(machineStateToString(machineManager_.state()));
}

uint16_t DisplayManager::stateColor(MachineState state) const {
  switch (state) {
    case MachineState::Running:
      return TFT_GREEN;
    case MachineState::Idle:
      return TFT_ORANGE;
    case MachineState::Stopped:
      return TFT_RED;
  }

  return TFT_DARKGREY;
}

void DisplayManager::drawStaticFrame() {
  tft_.fillScreen(TFT_BLACK);
  tft_.fillRect(0, 0, 128, 16, TFT_NAVY);
  tft_.setTextColor(TFT_WHITE, TFT_NAVY);
  tft_.setTextSize(1);
  tft_.setCursor(5, 5);
  tft_.print("GARMENT IO NODE");
  tft_.drawFastHLine(0, 17, 128, TFT_DARKGREY);
}

void DisplayManager::drawStatusPill(int16_t x, int16_t y, const char* label, bool online) {
  const uint16_t color = online ? TFT_GREEN : TFT_RED;
  tft_.fillRect(x, y, 57, 16, TFT_BLACK);
  tft_.drawRect(x, y, 57, 16, color);
  tft_.fillCircle(x + 8, y + 8, 4, color);
  tft_.setTextColor(TFT_WHITE, TFT_BLACK);
  tft_.setCursor(x + 17, y + 5);
  tft_.print(label);
}

void DisplayManager::drawField(int16_t x, int16_t y, const char* label, const char* value, uint16_t valueColor) {
  tft_.fillRect(x, y, 120, 15, TFT_BLACK);
  tft_.setTextSize(1);
  tft_.setTextColor(TFT_DARKGREY, TFT_BLACK);
  tft_.setCursor(x, y + 4);
  tft_.print(label);

  tft_.setTextColor(valueColor, TFT_BLACK);
  tft_.setCursor(x + 55, y + 4);
  tft_.print(value);
}
