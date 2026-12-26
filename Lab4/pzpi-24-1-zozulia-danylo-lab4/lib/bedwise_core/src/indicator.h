// State of the device shown by the RGB LED.
#pragma once

#include <cstdint>

namespace bedwise {

enum class DeviceState : uint8_t {
  Connected,
  Autonomous,
  Connecting,
  Watering,
  TankEmpty,
  Error,
  Stopped,
  Setup
};

struct LedPattern {
  bool red;
  bool green;
  bool blue;
  uint16_t blink_ms;  // 0: the LED is on constantly
};

LedPattern ledPattern(DeviceState state);

struct StateFlags {
  bool setup_mode;
  bool emergency_stop;
  bool watering;
  bool fault;
  bool tank_empty;
  bool connected;
  bool autonomous;
};

// The most important state for the user wins.
DeviceState selectState(const StateFlags& flags);

}  // namespace bedwise
