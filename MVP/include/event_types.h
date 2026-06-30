#pragma once

#include <Arduino.h>

enum class MachineState : uint8_t {
  Idle,
  Running,
  Stopped,
};

enum class EventType : uint8_t {
  OperatorLoggedIn,
  MachineStarted,
  MachineStopped,
  ProductionIncremented,
  Heartbeat,
  WifiConnected,
  WifiDisconnected,
  MqttConnected,
  MqttDisconnected,
};

struct FactoryEvent {
  EventType type;
  uint32_t timestampMs;
  MachineState machineState;
  uint32_t productionCount;
  char operatorId[32];
  const char* source;
};

const char* eventTypeToString(EventType type);
const char* machineStateToString(MachineState state);
