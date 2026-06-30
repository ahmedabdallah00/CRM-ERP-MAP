#include "event_manager.h"

const char* eventTypeToString(EventType type) {
  switch (type) {
    case EventType::OperatorLoggedIn:
      return "operator_logged_in";
    case EventType::MachineStarted:
      return "machine_started";
    case EventType::MachineStopped:
      return "machine_stopped";
    case EventType::ProductionIncremented:
      return "production_incremented";
    case EventType::Heartbeat:
      return "heartbeat";
    case EventType::WifiConnected:
      return "wifi_connected";
    case EventType::WifiDisconnected:
      return "wifi_disconnected";
    case EventType::MqttConnected:
      return "mqtt_connected";
    case EventType::MqttDisconnected:
      return "mqtt_disconnected";
  }

  return "unknown";
}

const char* machineStateToString(MachineState state) {
  switch (state) {
    case MachineState::Idle:
      return "idle";
    case MachineState::Running:
      return "running";
    case MachineState::Stopped:
      return "stopped";
  }

  return "unknown";
}

bool EventManager::subscribe(EventCallback callback) {
  if (listenerCount_ >= MaxListeners) {
    return false;
  }

  listeners_[listenerCount_++] = callback;
  return true;
}

void EventManager::emit(const FactoryEvent& event) {
  for (uint8_t index = 0; index < listenerCount_; index++) {
    if (listeners_[index]) {
      listeners_[index](event);
    }
  }
}
