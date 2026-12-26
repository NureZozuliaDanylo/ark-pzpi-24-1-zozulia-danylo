// Water dose, its division into pump pulses and the learned response of the soil.
#pragma once

#include <cstdint>

namespace bedwise {

// Cycle-and-soak watering: several pulses with pauses, so that the soil absorbs water.
struct PulsePlan {
  int count = 0;
  uint32_t pulse_ms = 0;
  uint32_t pause_ms = 0;

  uint32_t totalMs() const { return count * pulse_ms; }
};

// Running time of the pump: t = V / q * 60, where q is the flow rate in liters per minute.
float pumpSeconds(float volume_l, float flow_lpm);

float volumeForTime(uint32_t pump_ms, float flow_lpm);

// Divides the volume into at least `count` pulses, none of which is longer than max_pulse_s.
PulsePlan makePulsePlan(float volume_l, float flow_lpm, int count, int pause_s, int max_pulse_s);

// Share of a bed when all dry beds together need more water than is available:
// proportional to the moisture deficit, but not more than the bed needs.
float shareOfWater(float need_l, float total_need_l, float deficit, float total_deficit, float available_l);

// How many liters raise the moisture of a bed by one percent. The device does not know the area and
// the root depth of the bed, so it learns this coefficient from the results of previous waterings.
class SoilResponse {
 public:
  SoilResponse() = default;
  explicit SoilResponse(float liters_per_percent) : liters_per_percent_(liters_per_percent) {}

  bool isKnown() const { return liters_per_percent_ > 0; }
  float litersPerPercent() const { return liters_per_percent_; }

  // Refines the coefficient; returns false if the moisture did not rise (a leak or a clogged line).
  bool learn(float volume_l, float moisture_gain);

  // Dose for the deficit in percent, or the trial dose until the first result is known.
  float dose(float deficit, float trial_dose_l) const;

 private:
  float liters_per_percent_ = 0;
};

}  // namespace bedwise
