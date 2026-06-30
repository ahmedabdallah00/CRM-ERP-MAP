#pragma once

#include "event_manager.h"

class MachineManager {
 public:
  explicit MachineManager(EventManager& eventManager);

  void begin();
  void update();
  void setOperator(const char* operatorId);

  MachineState state() const;
  uint32_t productionCount() const;
  const char* currentOperatorId() const;

 private:
  void handleButton();
  void runSimulation();
  void updateProduction();
  void transitionTo(MachineState nextState, const char* source);
  void emit(EventType type, const char* source);

  EventManager& eventManager_;
  MachineState state_ = MachineState::Idle;
  uint32_t productionCount_ = 0;
  char currentOperatorId_[32] = "-";
  uint32_t lastSimulationMs_ = 0;
  uint32_t lastProductionMs_ = 0;
  uint32_t lastButtonChangeMs_ = 0;
  bool lastButtonReading_ = true;
  bool debouncedButtonState_ = true;
};
