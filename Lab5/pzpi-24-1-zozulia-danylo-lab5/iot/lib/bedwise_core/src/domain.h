// Common types and constants of the controller.
#pragma once

#include <cstdint>

namespace bedwise {

constexpr const char* kFirmwareVersion = "1.0.0";

// Wiring: channels 0..3 are soil sensors of the zones, then the tank and the light sensor.
constexpr int kMaxZones = 4;
constexpr int kTankChannel = 4;
constexpr int kLightChannel = 5;
constexpr int kChannelCount = 6;

constexpr uint32_t kMsPerSecond = 1000;
constexpr uint32_t kMsPerMinute = 60 * kMsPerSecond;
constexpr uint32_t kMsPerHour = 60 * kMsPerMinute;
constexpr uint32_t kSecondsPerMinute = 60;
constexpr uint32_t kSecondsPerHour = 3600;
constexpr uint32_t kSecondsPerDay = 86400;

// Why watering was refused or interrupted.
enum class Refusal : uint8_t {
  None,
  UnknownBed,
  VolumeTooBig,
  BedIsWet,
  TankLow,
  TankUnknown,
  DailyLimit,
  EmergencyStop,
  Restart,
};

// Code of the reason in the protocol with the server.
const char* refusalCode(Refusal refusal);

}  // namespace bedwise
