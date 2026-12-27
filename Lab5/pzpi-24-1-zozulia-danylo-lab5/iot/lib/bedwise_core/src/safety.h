// Safety rules that the device checks itself before every watering, even if the server ordered it.
#pragma once

#include <optional>

#include "domain.h"

namespace bedwise {

struct SafetyInput {
  float volume_l = 0;
  float max_single_volume_l = 0;
  std::optional<float> moisture;
  std::optional<float> moisture_max;
  bool has_tank_sensor = false;
  std::optional<float> tank_l;  // empty if the sensor is faulty
  float reserve_l = 0;
  float daily_remainder_l = 0;
  bool emergency_stop = false;
};

// The first broken rule or Refusal::None.
Refusal checkSafety(const SafetyInput& input);

// Water spent during the local day.
class DailyBudget {
 public:
  DailyBudget() = default;
  DailyBudget(int32_t day, float used_l) : day_(day), used_l_(used_l) {}

  // Resets the counter when a new day comes. Without synchronized time (no day) a day is 24 hours of
  // operation.
  void update(std::optional<int32_t> day, uint32_t now_ms);
  void spend(float volume_l) { used_l_ += volume_l; }
  float remainder(float daily_limit_l) const;

  int32_t day() const { return day_; }
  float used() const { return used_l_; }

 private:
  int32_t day_ = 0;  // 0: unknown
  float used_l_ = 0;
  uint32_t reset_ms_ = 0;
};

}  // namespace bedwise
