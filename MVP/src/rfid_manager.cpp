#include "rfid_manager.h"

#include "config.h"

RfidManager::RfidManager(EventManager& eventManager)
    : eventManager_(eventManager), pn532Interface_(Wire), nfc_(pn532Interface_) {}

void RfidManager::begin() {
  Wire.begin(Config::PIN_PN532_SDA, Config::PIN_PN532_SCL);
  nfc_.begin();

  const uint32_t versionData = nfc_.getFirmwareVersion();
  if (!versionData) {
    Serial.println("[rfid] PN532 not found");
    ready_ = false;
    return;
  }

  nfc_.SAMConfig();
  ready_ = true;
  Serial.printf("[rfid] PN532 ready firmware=0x%08lx\n", static_cast<unsigned long>(versionData));
}

void RfidManager::update() {
  if (!ready_ || millis() - lastPollMs_ < Config::RFID_POLL_INTERVAL_MS) {
    return;
  }

  lastPollMs_ = millis();

  uint8_t uid[] = {0, 0, 0, 0, 0, 0, 0};
  uint8_t uidLength = 0;
  const bool cardDetected = nfc_.readPassiveTargetID(PN532_MIFARE_ISO14443A, uid, &uidLength, 50);

  if (!cardDetected || uidLength == 0) {
    return;
  }

  char operatorId[32];
  uidToOperatorId(uid, uidLength, operatorId, sizeof(operatorId));

  if (strcmp(operatorId, currentOperatorId_) == 0) {
    return;
  }

  strlcpy(currentOperatorId_, operatorId, sizeof(currentOperatorId_));
  Serial.printf("[rfid] operator=%s\n", currentOperatorId_);
  emitLogin(currentOperatorId_);
}

const char* RfidManager::currentOperatorId() const {
  return currentOperatorId_;
}

bool RfidManager::readerReady() const {
  return ready_;
}

void RfidManager::emitLogin(const char* operatorId) {
  FactoryEvent event{};
  event.type = EventType::OperatorLoggedIn;
  event.timestampMs = millis();
  event.machineState = MachineState::Idle;
  event.productionCount = 0;
  strlcpy(event.operatorId, operatorId, sizeof(event.operatorId));
  event.source = "rfid";
  eventManager_.emit(event);
}

void RfidManager::uidToOperatorId(const uint8_t* uid, uint8_t uidLength, char* output, size_t outputSize) {
  if (outputSize == 0) {
    return;
  }

  size_t written = strlcpy(output, "OP-", outputSize);
  for (uint8_t index = 0; index < uidLength && written + 2 < outputSize; index++) {
    written += snprintf(output + written, outputSize - written, "%02X", uid[index]);
  }
}
