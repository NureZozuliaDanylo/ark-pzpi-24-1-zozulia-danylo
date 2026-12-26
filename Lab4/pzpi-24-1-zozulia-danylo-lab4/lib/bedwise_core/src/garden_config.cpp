#include "garden_config.h"

#include <ArduinoJson.h>

#include "time_format.h"

namespace bedwise {
namespace {

std::optional<float> optionalNumber(JsonVariantConst value) {
  return value.is<float>() ? std::optional<float>(value.as<float>()) : std::nullopt;
}

// The wiring is fixed, so a sensor is used only if its type matches the channel.
void applySensor(GardenConfig& config, JsonObjectConst sensor) {
  const int channel = sensor["channel"] | -1;
  const std::string type = sensor["type"] | "";
  if (type == "soil_moisture" && channel >= 0 && channel < kMaxZones) {
    ZoneConfig& zone = config.zones[channel];
    zone.bed_id = sensor["bed_id"] | 0;
    zone.calibration = {sensor["calib_dry"] | 0.0F, sensor["calib_wet"] | 0.0F};
    zone.moisture_min = optionalNumber(sensor["moisture_min"]);
    zone.moisture_max = optionalNumber(sensor["moisture_max"]);
  } else if (type == "water_level" && channel == kTankChannel) {
    config.has_tank_sensor = true;
  } else if (type == "light" && channel == kLightChannel) {
    config.has_light_sensor = true;
  }
}

}  // namespace

int GardenConfig::findZone(int bed_id) const {
  for (int zone = 0; zone < kMaxZones; ++zone) {
    if (bed_id > 0 && zones[zone].bed_id == bed_id) return zone;
  }
  return -1;
}

std::optional<GardenConfig> parseGardenConfig(const std::string& json) {
  JsonDocument document;
  if (deserializeJson(document, json) || !document["sensors"].is<JsonArrayConst>()) return std::nullopt;
  GardenConfig config;
  config.measure_interval_s = document["measure_interval_s"] | config.measure_interval_s;
  config.flow_lpm = document["pump_flow_lpm"] | config.flow_lpm;
  config.daily_limit_l = document["daily_limit_l"] | 0.0F;
  config.reserve_l = document["reserve_l"] | 0.0F;
  config.server_time = parseTime(document["server_time"] | "");
  if (config.flow_lpm <= 0 || config.measure_interval_s <= 0) return std::nullopt;
  for (JsonObjectConst sensor : document["sensors"].as<JsonArrayConst>()) applySensor(config, sensor);
  return config;
}

}  // namespace bedwise
