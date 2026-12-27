// Measurements of all channels: sampling, filtering, conversion and fault detection.
#pragma once

#include <array>
#include <optional>

#include "garden_config.h"
#include "hardware.h"
#include "settings.h"
#include "signal_filter.h"

namespace bedwise {

class SensorUnit {
 public:
  SensorUnit(Board& board, const Settings& settings, const GardenConfig& garden)
      : board_(board), settings_(settings), garden_(garden) {}

  // Measures all channels that are in use and updates the smoothed moisture.
  void measureAll();

  // Median of a series of ADC samples.
  float readRaw(int channel) const;

  // Current values without smoothing; empty if the sensor is absent, not calibrated or faulty.
  std::optional<float> readMoisture(int zone) const;
  std::optional<float> readTank() const;

  // Results of the last measureAll().
  std::optional<float> smoothedMoisture(int zone) const { return filters_[zone].value(); }
  std::optional<float> tank() const { return tank_l_; }
  bool isFaulty(int channel) const { return faults_[channel]; }
  bool hasFault() const;
  float raw(int channel) const { return raw_[channel]; }

  bool isUsed(int channel) const;
  // Value of the channel in the form that the server expects: liters, lux or the ADC value of a soil
  // sensor on the scale of the server calibration.
  float valueForServer(int channel) const;

  // Forgets the previous values, for example, after watering, which changes the moisture abruptly.
  void resetFilter(int zone) { filters_[zone].reset(); }

 private:
  // The calibration made on the device is more accurate than the one entered on the server.
  SoilCalibration calibration(int zone) const;
  bool isRawValid(int channel, float raw) const;

  Board& board_;
  const Settings& settings_;
  const GardenConfig& garden_;
  std::array<ExponentialFilter, kMaxZones> filters_;
  std::array<float, kChannelCount> raw_ = {};
  std::array<bool, kChannelCount> faults_ = {};
  std::optional<float> tank_l_;
};

}  // namespace bedwise
