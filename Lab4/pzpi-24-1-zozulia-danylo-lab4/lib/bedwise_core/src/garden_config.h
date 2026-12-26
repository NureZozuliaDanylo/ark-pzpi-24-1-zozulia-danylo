// Settings of the garden that the server sends. The last copy is kept for the autonomous mode.
#pragma once

#include <array>
#include <optional>
#include <string>

#include "conversion.h"
#include "domain.h"

namespace bedwise {

struct ZoneConfig {
  int bed_id = 0;  // 0: no bed is watered by this zone
  SoilCalibration calibration;
  std::optional<float> moisture_min;
  std::optional<float> moisture_max;
};

struct GardenConfig {
  int measure_interval_s = 900;
  float flow_lpm = 1.5F;
  float daily_limit_l = 0;
  float reserve_l = 0;
  bool has_tank_sensor = false;
  bool has_light_sensor = false;
  std::array<ZoneConfig, kMaxZones> zones;
  uint32_t server_time = 0;

  // Number of the zone or -1.
  int findZone(int bed_id) const;
};

// Returns nothing if the text is not a valid configuration.
std::optional<GardenConfig> parseGardenConfig(const std::string& json);

}  // namespace bedwise
