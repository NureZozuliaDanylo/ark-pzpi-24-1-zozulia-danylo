// Watering decisions of the device when the server is unavailable.
#pragma once

#include <array>
#include <optional>
#include <vector>

#include "dosing.h"
#include "garden_config.h"
#include "hardware.h"
#include "sensors.h"
#include "settings.h"
#include "watering.h"

namespace bedwise {

// True if the hour belongs to the interval [from, to), which may pass over midnight.
bool isHourAllowed(int hour, int from, int to);

class AutonomousPlanner {
 public:
  struct SoakResult {
    int zone;
    float moisture_gain;
    bool is_effective;  // the moisture rose, the soil response is refined
    bool is_suspended;
  };

  AutonomousPlanner(const Settings& settings, const GardenConfig& garden, FileStore& files);

  // Doses for all dry zones within the available volume of water.
  std::vector<WateringTask> plan(const SensorUnit& sensors, float available_l) const;

  // Remembers a watering to check its effect when the water has been absorbed.
  void onWatered(int zone, float volume_l, std::optional<float> moisture_before, uint32_t now_ms);
  // Checks one zone with the soaking time over: refines the soil response or counts a failure.
  std::optional<SoakResult> checkSoaking(SensorUnit& sensors, uint32_t now_ms);

  float litersPerPercent(int zone) const { return memory_[zone].liters_per_percent; }
  bool isSuspended(int zone) const;
  void resume(int zone);

 private:
  struct ZoneMemory {
    float liters_per_percent;
    uint32_t failures;  // waterings in a row without a rise of the moisture
  };
  struct Soaking {
    bool is_active = false;
    uint32_t start_ms = 0;
    float volume_l = 0;
    std::optional<float> moisture_before;
  };

  bool isDry(int zone, const SensorUnit& sensors) const;
  float deficit(int zone, const SensorUnit& sensors) const;
  void save() { files_.replace(kMemoryFile, memory_.data(), sizeof(memory_)); }

  static constexpr const char* kMemoryFile = "soil";

  const Settings& settings_;
  const GardenConfig& garden_;
  FileStore& files_;
  std::array<ZoneMemory, kMaxZones> memory_ = {};
  std::array<Soaking, kMaxZones> soaking_;
};

}  // namespace bedwise
