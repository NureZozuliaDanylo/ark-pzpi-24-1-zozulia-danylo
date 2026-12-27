#include "sensors.h"

#include <algorithm>
#include <vector>

namespace bedwise {
namespace {

constexpr size_t kSamples = 9;

}  // namespace

void SensorUnit::measureAll() {
  for (int channel = 0; channel < kChannelCount; ++channel) {
    if (!isUsed(channel)) {
      faults_[channel] = false;
      if (channel < kMaxZones) filters_[channel].reset();
      continue;
    }
    raw_[channel] = readRaw(channel);
    faults_[channel] = !isRawValid(channel, raw_[channel]);
    if (channel >= kMaxZones) continue;
    const SoilCalibration scale = calibration(channel);
    if (faults_[channel] || !scale.isValid()) {
      filters_[channel].reset();
    } else {
      filters_[channel].update(moisturePercent(raw_[channel], scale), settings_.ema_alpha);
    }
  }
  tank_l_ = readTank();
}

float SensorUnit::readRaw(int channel) const {
  std::vector<float> samples(kSamples);
  std::generate(samples.begin(), samples.end(), [this, channel] { return board_.readAnalog(channel); });
  return median(std::move(samples));
}

std::optional<float> SensorUnit::readMoisture(int zone) const {
  const SoilCalibration scale = calibration(zone);
  if (!isUsed(zone) || !scale.isValid()) return std::nullopt;
  const float raw = readRaw(zone);
  if (!isRawValid(zone, raw)) return std::nullopt;
  return moisturePercent(raw, scale);
}

std::optional<float> SensorUnit::readTank() const {
  if (!isUsed(kTankChannel)) return std::nullopt;
  const float raw = readRaw(kTankChannel);
  if (!isRawValid(kTankChannel, raw)) return std::nullopt;
  return tankVolume(raw, settings_.tank);
}

bool SensorUnit::hasFault() const {
  return std::any_of(faults_.begin(), faults_.end(), [](bool is_faulty) { return is_faulty; });
}

bool SensorUnit::isUsed(int channel) const {
  if (channel == kTankChannel) return garden_.has_tank_sensor;
  if (channel == kLightChannel) return garden_.has_light_sensor;
  return channel < settings_.zones && garden_.zones[channel].bed_id > 0;
}

float SensorUnit::valueForServer(int channel) const {
  if (channel == kTankChannel) return tankVolume(raw_[channel], settings_.tank);
  if (channel == kLightChannel) return illuminance(raw_[channel]);
  const SoilCalibration& local = settings_.soil[channel];
  const SoilCalibration& server = garden_.zones[channel].calibration;
  if (!local.isValid() || !server.isValid()) return raw_[channel];
  return rawFromMoisture(moisturePercent(raw_[channel], local), server);
}

SoilCalibration SensorUnit::calibration(int zone) const {
  return settings_.soil[zone].isValid() ? settings_.soil[zone] : garden_.zones[zone].calibration;
}

bool SensorUnit::isRawValid(int channel, float raw) const {
  if (channel == kLightChannel) return true;
  if (channel == kTankChannel) return isPlausible(raw, settings_.tank.empty_raw, settings_.tank.full_raw);
  const SoilCalibration scale = calibration(channel);
  return !scale.isValid() || isPlausible(raw, scale.dry, scale.wet);
}

}  // namespace bedwise
