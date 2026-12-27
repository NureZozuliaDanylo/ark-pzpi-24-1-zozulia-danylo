#include "safety.h"

#include <algorithm>

namespace bedwise {
namespace {

// Rounding of volumes in the protocol must not cause a refusal.
constexpr float kToleranceL = 0.01F;

}  // namespace

const char* refusalCode(Refusal refusal) {
  switch (refusal) {
    case Refusal::None:
      return "none";
    case Refusal::UnknownBed:
      return "unknown_bed";
    case Refusal::VolumeTooBig:
      return "volume_too_big";
    case Refusal::BedIsWet:
      return "bed_is_wet";
    case Refusal::TankLow:
      return "tank_low";
    case Refusal::TankUnknown:
      return "tank_unknown";
    case Refusal::DailyLimit:
      return "daily_limit";
    case Refusal::EmergencyStop:
      return "emergency_stop";
    case Refusal::Restart:
      return "restart";
  }
  return "unknown";
}

Refusal checkSafety(const SafetyInput& input) {
  if (input.emergency_stop) return Refusal::EmergencyStop;
  if (input.volume_l > input.max_single_volume_l + kToleranceL) return Refusal::VolumeTooBig;
  if (input.moisture && input.moisture_max && *input.moisture >= *input.moisture_max)
    return Refusal::BedIsWet;
  if (input.has_tank_sensor) {
    if (!input.tank_l) return Refusal::TankUnknown;
    if (*input.tank_l - input.volume_l < input.reserve_l - kToleranceL) return Refusal::TankLow;
  }
  if (input.volume_l > input.daily_remainder_l + kToleranceL) return Refusal::DailyLimit;
  return Refusal::None;
}

void DailyBudget::update(std::optional<int32_t> day, uint32_t now_ms) {
  if (day && day_ == 0) day_ = *day;  // the time has just been synchronized, the day is the same
  const bool is_new_day = day ? *day != day_ : now_ms - reset_ms_ >= 24 * kMsPerHour;
  if (!is_new_day) return;
  if (day) day_ = *day;
  used_l_ = 0;
  reset_ms_ = now_ms;
}

float DailyBudget::remainder(float daily_limit_l) const { return std::max(daily_limit_l - used_l_, 0.0F); }

}  // namespace bedwise
