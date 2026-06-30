#pragma once

#include <WiFi.h>

#include "event_manager.h"

class WiFiManager {
 public:
  explicit WiFiManager(EventManager& eventManager);

  void begin();
  void update();
  bool isConnected() const;
  const char* statusText() const;
  IPAddress localIp() const;

 private:
  void connect();
  void emitConnectionEvent(EventType type);

  EventManager& eventManager_;
  uint32_t lastReconnectAttemptMs_ = 0;
  bool wasConnected_ = false;
};
