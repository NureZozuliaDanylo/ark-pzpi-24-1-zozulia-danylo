// Simplified physics of the garden: drying beds, absorption of water, a tank, sensors with noise.
#pragma once

#include <array>
#include <cstdint>
#include <random>

#include "domain.h"

namespace bedwise::simulator {

class GardenModel {
 public:
  GardenModel();

  // Changes the state after `seconds` of real time; the pump works for `pumped_l` liters.
  void advance(double seconds, int pumped_zone, double pumped_l);
  int readAnalog(int channel);

  // Evaporation is accelerated, so that the beds dry out in minutes instead of days.
  void setDryingRate(double percent_per_minute) { drying_per_minute_ = percent_per_minute; }
  void setMoisture(int zone, double percent) { moisture_[zone] = percent; }
  void setTank(double volume_l) { tank_l_ = volume_l; }
  void setLeak(int zone, bool is_leaking) { leaks_[zone] = is_leaking; }
  void setBroken(int channel, bool is_broken) { broken_[channel] = is_broken; }

 private:
  std::array<double, kMaxZones> moisture_ = {45, 38, 55, 33};
  std::array<double, kMaxZones> absorbing_ = {};  // water that has not reached the sensor yet, in percent
  std::array<bool, kMaxZones> leaks_ = {};
  std::array<bool, kChannelCount> broken_ = {};
  double tank_l_ = 150;
  double drying_per_minute_ = 0.2;
  std::mt19937 random_;
  std::normal_distribution<double> noise_;
};

}  // namespace bedwise::simulator
