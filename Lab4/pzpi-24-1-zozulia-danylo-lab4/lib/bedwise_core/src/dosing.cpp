#include "dosing.h"

#include <algorithm>
#include <cmath>

#include "domain.h"

namespace bedwise {
namespace {

// A smaller gain is comparable to the noise of the sensor.
constexpr float kMinGainPercent = 1.0F;
// Weight of a new observation in the learned coefficient.
constexpr float kLearningRate = 0.5F;
// Rest of the pump between pulses if the server did not set a pause.
constexpr int kDefaultPauseS = 60;

}  // namespace

float pumpSeconds(float volume_l, float flow_lpm) { return volume_l / flow_lpm * kSecondsPerMinute; }

float volumeForTime(uint32_t pump_ms, float flow_lpm) {
  return static_cast<float>(pump_ms) / kMsPerMinute * flow_lpm;
}

PulsePlan makePulsePlan(float volume_l, float flow_lpm, int count, int pause_s, int max_pulse_s) {
  const float total_s = pumpSeconds(volume_l, flow_lpm);
  // The small correction protects from an extra pulse because of a rounding error.
  const int min_count = static_cast<int>(std::ceil(total_s / max_pulse_s - 1e-4F));
  PulsePlan plan;
  plan.count = std::max({count, min_count, 1});
  plan.pulse_ms = static_cast<uint32_t>(std::lround(total_s * kMsPerSecond / plan.count));
  if (plan.count > 1) plan.pause_ms = (pause_s > 0 ? pause_s : kDefaultPauseS) * kMsPerSecond;
  return plan;
}

float shareOfWater(float need_l, float total_need_l, float deficit, float total_deficit, float available_l) {
  if (total_need_l <= available_l) return need_l;
  if (total_deficit <= 0) return 0;
  return std::min(need_l, std::max(available_l, 0.0F) * deficit / total_deficit);
}

bool SoilResponse::learn(float volume_l, float moisture_gain) {
  if (moisture_gain < kMinGainPercent) return false;
  const float observed = volume_l / moisture_gain;
  liters_per_percent_ =
      isKnown() ? kLearningRate * observed + (1 - kLearningRate) * liters_per_percent_ : observed;
  return true;
}

float SoilResponse::dose(float deficit, float trial_dose_l) const {
  if (deficit <= 0) return 0;
  return isKnown() ? liters_per_percent_ * deficit : trial_dose_l;
}

}  // namespace bedwise
