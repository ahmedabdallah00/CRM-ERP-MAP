#include "machine_manager.h"

#include <Arduino.h>

#include "config.h"

MachineManager::MachineManager(EventManager& eventManager) : eventManager_(eventManager) {}

void MachineManager::begin() {
  pinMode(Config::PIN_MACHINE_BUTTON, INPUT_PULLUP);
  lastButtonReading_ = digitalRead(Config::PIN_MACHINE_BUTTON);
  debouncedButtonState_ = lastButtonReading_;
  Serial.println("[machine] simulator ready");
}

void MachineManager::update() {
  handleButton();
  runSimulation();
  updateProduction();
}

void MachineManager::setOperator(const char* operatorId) {
  strlcpy(currentOperatorId_, operatorId, sizeof(currentOperatorId_));
}

MachineState MachineManager::state() const {
  return state_;
}

uint32_t MachineManager::productionCount() const {
  return productionCount_;
}

const char* MachineManager::currentOperatorId() const {
  return currentOperatorId_;
}

void MachineManager::handleButton() {
  const bool reading = digitalRead(Config::PIN_MACHINE_BUTTON);

  if (reading != lastButtonReading_) {
    lastButtonChangeMs_ = millis();
    lastButtonReading_ = reading;
  }

  if (millis() - lastButtonChangeMs_ < Config::BUTTON_DEBOUNCE_MS) {
    return;
  }

  if (reading != debouncedButtonState_) {
    debouncedButtonState_ = reading;

    if (debouncedButtonState_ == LOW) {
      transitionTo(state_ == MachineState::Running ? MachineState::Stopped : MachineState::Running,
                   "button");
    }
  }
}

void MachineManager::runSimulation() {
  if (millis() - lastSimulationMs_ < Config::MACHINE_SIM_INTERVAL_MS) {
    return;
  }

  lastSimulationMs_ = millis();

  if (state_ == MachineState::Idle) {
    transitionTo(MachineState::Running, "timer");
  } else if (state_ == MachineState::Running) {
    transitionTo(MachineState::Stopped, "timer");
  } else {
    transitionTo(MachineState::Idle, "timer");
  }
}

void MachineManager::updateProduction() {
  if (state_ != MachineState::Running) {
    return;
  }

  if (millis() - lastProductionMs_ < Config::PRODUCTION_INCREMENT_INTERVAL_MS) {
    return;
  }

  lastProductionMs_ = millis();
  productionCount_++;
  Serial.printf("[machine] production count=%lu\n", static_cast<unsigned long>(productionCount_));
  emit(EventType::ProductionIncremented, "machine");
}

void MachineManager::transitionTo(MachineState nextState, const char* source) {
  if (state_ == nextState) {
    return;
  }

  state_ = nextState;
  Serial.printf("[machine] state=%s source=%s\n", machineStateToString(state_), source);

  if (state_ == MachineState::Running) {
    emit(EventType::MachineStarted, source);
  } else if (state_ == MachineState::Stopped) {
    emit(EventType::MachineStopped, source);
  }
}

void MachineManager::emit(EventType type, const char* source) {
  FactoryEvent event{};
  event.type = type;
  event.timestampMs = millis();
  event.machineState = state_;
  event.productionCount = productionCount_;
  strlcpy(event.operatorId, currentOperatorId_, sizeof(event.operatorId));
  event.source = source;
  eventManager_.emit(event);
}
