#pragma once

#include <PN532.h>
#include <PN532_I2C.h>
#include <Wire.h>

#include "event_manager.h"

class RfidManager {
 public:
  explicit RfidManager(EventManager& eventManager);

  void begin();
  void update();
  const char* currentOperatorId() const;
  bool readerReady() const;

 private:
  void emitLogin(const char* operatorId);
  void uidToOperatorId(const uint8_t* uid, uint8_t uidLength, char* output, size_t outputSize);

  EventManager& eventManager_;
  PN532_I2C pn532Interface_;
  PN532 nfc_;
  uint32_t lastPollMs_ = 0;
  bool ready_ = false;
  char currentOperatorId_[32] = "-";
};
