#include "indicator.h"

namespace bedwise {

LedPattern ledPattern(DeviceState state) {
  switch (state) {
    case DeviceState::Connected:
      return {false, true, false, 0};
    case DeviceState::Autonomous:
      return {false, true, false, 1000};
    case DeviceState::Connecting:
      return {true, true, true, 300};
    case DeviceState::Watering:
      return {false, false, true, 0};
    case DeviceState::TankEmpty:
      return {true, true, false, 500};
    case DeviceState::Error:
      return {true, false, false, 500};
    case DeviceState::Stopped:
      return {true, false, false, 0};
    case DeviceState::Setup:
      return {true, false, true, 0};
  }
  return {true, false, false, 500};
}

DeviceState selectState(const StateFlags& flags) {
  if (flags.emergency_stop) return DeviceState::Stopped;
  if (flags.setup_mode) return DeviceState::Setup;
  if (flags.watering) return DeviceState::Watering;
  if (flags.tank_empty) return DeviceState::TankEmpty;
  if (flags.fault) return DeviceState::Error;
  if (flags.connected) return DeviceState::Connected;
  return flags.autonomous ? DeviceState::Autonomous : DeviceState::Connecting;
}

}  // namespace bedwise
