#include "autonomy.h"

#include <algorithm>

namespace bedwise {
namespace {

constexpr uint32_t kMaxFailures = 2;
constexpr int kMinPulses = 2;
// A smaller dose does not even fill the tubes.
constexpr float kMinDoseL = 0.05F;
// The effect of a smaller part of the trial dose cannot be distinguished from the noise.
constexpr float kConclusiveShare = 0.5F;

}  // namespace

bool isHourAllowed(int hour, int from, int to) {
  if (from == to) return true;
  return from < to ? hour >= from && hour < to : hour >= from || hour < to;
}

AutonomousPlanner::AutonomousPlanner(const Settings& settings, const GardenConfig& garden, FileStore& files)
    : settings_(settings), garden_(garden), files_(files) {
  if (files_.read(kMemoryFile, 0, memory_.data(), sizeof(memory_)) != sizeof(memory_)) memory_ = {};
}

std::vector<WateringTask> AutonomousPlanner::plan(const SensorUnit& sensors, float available_l) const {
  std::vector<WateringTask> tasks;
  float total_need = 0;
  float total_deficit = 0;
  for (int zone = 0; zone < kMaxZones; ++zone) {
    if (!isDry(zone, sensors)) continue;
    WateringTask task;
    task.bed_id = garden_.zones[zone].bed_id;
    task.zone = zone;
    task.pulse_count = kMinPulses;
    task.pause_s = settings_.pause_s;
    const SoilResponse response(memory_[zone].liters_per_percent);
    task.volume_l =
        std::min(response.dose(deficit(zone, sensors), settings_.trial_dose_l), settings_.max_single_l);
    total_need += task.volume_l;
    total_deficit += deficit(zone, sensors);
    tasks.push_back(task);
  }
  for (WateringTask& task : tasks) {
    task.volume_l =
        shareOfWater(task.volume_l, total_need, deficit(task.zone, sensors), total_deficit, available_l);
  }
  const auto is_tiny = [](const WateringTask& task) { return task.volume_l < kMinDoseL; };
  tasks.erase(std::remove_if(tasks.begin(), tasks.end(), is_tiny), tasks.end());
  return tasks;
}

void AutonomousPlanner::onWatered(int zone, float volume_l, std::optional<float> moisture_before,
                                  uint32_t now_ms) {
  Soaking& soaking = soaking_[zone];
  if (soaking.is_active) {
    // The previous portion is still being absorbed, both will be evaluated together.
    soaking.volume_l += volume_l;
    soaking.start_ms = now_ms;
  } else {
    soaking = {true, now_ms, volume_l, moisture_before};
  }
}

std::optional<AutonomousPlanner::SoakResult> AutonomousPlanner::checkSoaking(SensorUnit& sensors,
                                                                             uint32_t now_ms) {
  const uint32_t soak_ms = settings_.soak_min * kMsPerMinute;
  const auto ready =
      std::find_if(soaking_.begin(), soaking_.end(), [now_ms, soak_ms](const Soaking& soaking) {
        return soaking.is_active && now_ms - soaking.start_ms >= soak_ms;
      });
  if (ready == soaking_.end()) return std::nullopt;
  ready->is_active = false;
  const int zone = static_cast<int>(ready - soaking_.begin());
  sensors.resetFilter(zone);
  const std::optional<float> moisture = sensors.readMoisture(zone);
  const bool is_conclusive = ready->volume_l >= settings_.trial_dose_l * kConclusiveShare;
  if (!moisture || !ready->moisture_before || !is_conclusive) return std::nullopt;

  SoakResult result{zone, *moisture - *ready->moisture_before, false, false};
  SoilResponse response(memory_[zone].liters_per_percent);
  result.is_effective = response.learn(ready->volume_l, result.moisture_gain);
  memory_[zone].liters_per_percent = response.litersPerPercent();
  memory_[zone].failures = result.is_effective ? 0 : memory_[zone].failures + 1;
  result.is_suspended = isSuspended(zone);
  save();
  return result;
}

bool AutonomousPlanner::isSuspended(int zone) const { return memory_[zone].failures >= kMaxFailures; }

void AutonomousPlanner::resume(int zone) {
  memory_[zone].failures = 0;
  save();
}

bool AutonomousPlanner::isDry(int zone, const SensorUnit& sensors) const {
  const ZoneConfig& config = garden_.zones[zone];
  const std::optional<float> moisture = sensors.smoothedMoisture(zone);
  if (!moisture || !config.moisture_min || !config.moisture_max) return false;
  return *moisture <= *config.moisture_min && !soaking_[zone].is_active && !isSuspended(zone);
}

float AutonomousPlanner::deficit(int zone, const SensorUnit& sensors) const {
  return *garden_.zones[zone].moisture_max - *sensors.smoothedMoisture(zone);
}

}  // namespace bedwise
