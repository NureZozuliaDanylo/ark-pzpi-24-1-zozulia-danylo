#include "garden_model.h"

#include <algorithm>
#include <cmath>

namespace bedwise::simulator {
namespace {

constexpr double kTankCapacityL = 200;
constexpr double kAdcMax = 4095;
constexpr double kDryAdc = 3000;
constexpr double kWetAdc = 1200;
constexpr double kDaylightAdc = 900;
// Liters that raise the moisture of the beds by one percent: V = area * root depth * 10.
constexpr double kLitersPerPercent[kMaxZones] = {0.6, 0.4, 0.9, 0.5};
constexpr double kAbsorptionS = 10;
constexpr double kNoiseAdc = 12;
// Interference of the pump motor: about one sample of twenty is spoiled.
constexpr unsigned kOutlierPeriod = 20;

}  // namespace

GardenModel::GardenModel() : random_(2026), noise_(0, kNoiseAdc) {}

void GardenModel::advance(double seconds, int pumped_zone, double pumped_l) {
  if (pumped_zone >= 0) {
    tank_l_ = std::max(tank_l_ - pumped_l, 0.0);
    if (!leaks_[pumped_zone]) absorbing_[pumped_zone] += pumped_l / kLitersPerPercent[pumped_zone];
  }
  for (int zone = 0; zone < kMaxZones; ++zone) {
    const double absorbed = absorbing_[zone] * (1 - std::exp(-seconds / kAbsorptionS));
    absorbing_[zone] -= absorbed;
    moisture_[zone] = std::clamp(moisture_[zone] + absorbed - drying_per_minute_ * seconds / 60, 0.0, 100.0);
  }
}

int GardenModel::readAnalog(int channel) {
  if (broken_[channel]) return static_cast<int>(kAdcMax);
  if (random_() % kOutlierPeriod == 0) return static_cast<int>(random_() % 4096);
  double value = kDaylightAdc;
  if (channel < kMaxZones) value = kDryAdc - moisture_[channel] / 100 * (kDryAdc - kWetAdc);
  if (channel == kTankChannel) value = tank_l_ / kTankCapacityL * kAdcMax;
  return static_cast<int>(std::clamp(value + noise_(random_), 0.0, kAdcMax));
}

}  // namespace bedwise::simulator
