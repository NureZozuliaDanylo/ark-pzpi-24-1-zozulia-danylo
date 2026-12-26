#include "conversion.h"

#include <algorithm>
#include <cmath>

namespace bedwise {
namespace {

constexpr float kAdcMax = 4095.0F;
// Part of the calibrated range by which a working sensor may go beyond the calibration points.
constexpr float kPlausibleMargin = 0.25F;

// The photoresistor is connected to the ground, the fixed resistor to the supply voltage.
constexpr float kFixedResistorKohm = 10.0F;
// Datasheet values: resistance at 10 lux and the slope of the log(R) / log(lux) line.
constexpr float kResistanceAt10LuxKohm = 50.0F;
constexpr float kGamma = 0.7F;
constexpr float kReferenceLux = 10.0F;

}  // namespace

float moisturePercent(float raw, const SoilCalibration& calibration) {
  const float percent = (calibration.dry - raw) / (calibration.dry - calibration.wet) * 100.0F;
  return std::clamp(percent, 0.0F, 100.0F);
}

float rawFromMoisture(float percent, const SoilCalibration& calibration) {
  return calibration.dry - percent / 100.0F * (calibration.dry - calibration.wet);
}

bool isPlausible(float raw, float first_point, float second_point) {
  const auto [low, high] = std::minmax(first_point, second_point);
  const float margin = (high - low) * kPlausibleMargin;
  return raw >= low - margin && raw <= high + margin;
}

float tankVolume(float raw, const TankCalibration& calibration) {
  const float share = (raw - calibration.empty_raw) / (calibration.full_raw - calibration.empty_raw);
  return std::clamp(share, 0.0F, 1.0F) * calibration.capacity_l;
}

float illuminance(float raw) {
  // The extreme values would give an infinite or zero resistance.
  const float ratio = std::clamp(raw, 1.0F, kAdcMax - 1) / kAdcMax;
  const float resistance_kohm = kFixedResistorKohm * ratio / (1 - ratio);
  return kReferenceLux * std::pow(kResistanceAt10LuxKohm / resistance_kohm, 1 / kGamma);
}

}  // namespace bedwise
