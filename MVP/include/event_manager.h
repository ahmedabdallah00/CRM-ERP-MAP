#pragma once

#include <functional>

#include "event_types.h"

using EventCallback = std::function<void(const FactoryEvent&)>;

class EventManager {
 public:
  static constexpr uint8_t MaxListeners = 8;

  bool subscribe(EventCallback callback);
  void emit(const FactoryEvent& event);

 private:
  EventCallback listeners_[MaxListeners];
  uint8_t listenerCount_ = 0;
};
