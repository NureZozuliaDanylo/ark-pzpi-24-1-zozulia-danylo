#include "settings.h"

#include <ArduinoJson.h>

#include <algorithm>
#include <cmath>
#include <cstdlib>

namespace bedwise {
namespace {

constexpr const char* kSettingsFile = "settings.json";
constexpr float kAdcMax = 4095;

template <typename Value, Value Settings::* Member>
Value& member(Settings& settings) {
  return settings.*Member;
}

template <int Zone>
float& dry(Settings& settings) {
  return settings.soil[Zone].dry;
}

template <int Zone>
float& wet(Settings& settings) {
  return settings.soil[Zone].wet;
}

float& tankEmpty(Settings& settings) { return settings.tank.empty_raw; }
float& tankFull(Settings& settings) { return settings.tank.full_raw; }
float& tankCapacity(Settings& settings) { return settings.tank.capacity_l; }

const SettingField* findField(const std::string& key) {
  const auto& fields = settingFields();
  const auto found = std::find_if(fields.begin(), fields.end(),
                                  [&key](const SettingField& field) { return key == field.key; });
  return found != fields.end() ? &*found : nullptr;
}

// Rules that a range cannot express.
bool isConsistent(const Settings& settings) {
  const auto starts_with = [&settings](const char* scheme) {
    return settings.server_url.rfind(scheme, 0) == 0;
  };
  if (!settings.server_url.empty() && !starts_with("https://") && !starts_with("http://")) return false;
  if (settings.language != "uk" && settings.language != "en") return false;
  return settings.tank.empty_raw != settings.tank.full_raw;
}

SettingError assignNumber(float& number, const SettingField& field, const std::string& value) {
  char* end = nullptr;
  const float parsed = std::strtof(value.c_str(), &end);
  if (value.empty() || *end != '\0' || !std::isfinite(parsed)) return SettingError::NotNumber;
  if (parsed < field.minimum || parsed > field.maximum) return SettingError::OutOfRange;
  number = parsed;
  return SettingError::None;
}

SettingError assign(Settings& settings, const SettingField& field, const std::string& value) {
  if (const auto* text = std::get_if<SettingField::Text>(&field.access)) {
    if (value.size() < field.minimum || value.size() > field.maximum) return SettingError::OutOfRange;
    (*text)(settings) = value;
    return SettingError::None;
  }
  float number = 0;
  const SettingError error = assignNumber(number, field, value);
  if (error != SettingError::None) return error;
  if (const auto* real = std::get_if<SettingField::Real>(&field.access)) {
    (*real)(settings) = number;
  } else {
    if (number != std::floor(number)) return SettingError::WrongValue;
    std::get<SettingField::Integer>(field.access)(settings) = static_cast<int>(number);
  }
  return SettingError::None;
}

std::string rawValue(const Settings& settings, const SettingField& field) {
  auto& source = const_cast<Settings&>(settings);  // the accessors only read here
  if (const auto* text = std::get_if<SettingField::Text>(&field.access)) return (*text)(source);
  if (const auto* integer = std::get_if<SettingField::Integer>(&field.access)) {
    return std::to_string((*integer)(source));
  }
  return format("%g", std::get<SettingField::Real>(field.access)(source));
}

}  // namespace

const std::vector<SettingField>& settingFields() {
  static const std::vector<SettingField> fields = {
      {"language", member<std::string, &Settings::language>, 2, 2, Text::SetLanguage},
      {"wifi_ssid", member<std::string, &Settings::wifi_ssid>, 1, 32, Text::SetWifiSsid},
      {"wifi_password", member<std::string, &Settings::wifi_password>, 0, 63, Text::SetWifiPassword, true},
      {"server_url", member<std::string, &Settings::server_url>, 10, 120, Text::SetServerUrl},
      {"device_key", member<std::string, &Settings::device_key>, 16, 100, Text::SetDeviceKey, true},
      {"timezone", member<std::string, &Settings::timezone>, 3, 60, Text::SetTimezone},
      {"zones", member<int, &Settings::zones>, 1, kMaxZones, Text::SetZones},
      {"measure_s", member<int, &Settings::measure_s>, 0, 86400, Text::SetMeasure},
      {"sync_s", member<int, &Settings::sync_s>, 5, 3600, Text::SetSync},
      {"ema_alpha", member<float, &Settings::ema_alpha>, 0.05F, 1, Text::SetEmaAlpha},
      {"flow_lpm", member<float, &Settings::flow_lpm>, 0, 60, Text::SetFlow},
      {"dry1", dry<0>, 0, kAdcMax, Text::SetDry},
      {"wet1", wet<0>, 0, kAdcMax, Text::SetWet},
      {"dry2", dry<1>, 0, kAdcMax, Text::SetDry},
      {"wet2", wet<1>, 0, kAdcMax, Text::SetWet},
      {"dry3", dry<2>, 0, kAdcMax, Text::SetDry},
      {"wet3", wet<2>, 0, kAdcMax, Text::SetWet},
      {"dry4", dry<3>, 0, kAdcMax, Text::SetDry},
      {"wet4", wet<3>, 0, kAdcMax, Text::SetWet},
      {"tank_empty", tankEmpty, 0, kAdcMax, Text::SetTankEmpty},
      {"tank_full", tankFull, 0, kAdcMax, Text::SetTankFull},
      {"tank_capacity_l", tankCapacity, 1, 10000, Text::SetTankCapacity},
      {"max_single_l", member<float, &Settings::max_single_l>, 0.1F, 1000, Text::SetMaxSingle},
      {"max_pulse_s", member<int, &Settings::max_pulse_s>, 5, 1800, Text::SetMaxPulse},
      {"autonomy_min", member<int, &Settings::autonomy_min>, 1, 1440, Text::SetAutonomy},
      {"trial_dose_l", member<float, &Settings::trial_dose_l>, 0.1F, 50, Text::SetTrialDose},
      {"pause_s", member<int, &Settings::pause_s>, 10, 7200, Text::SetPause},
      {"soak_min", member<int, &Settings::soak_min>, 1, 720, Text::SetSoak},
      {"water_from_h", member<int, &Settings::water_from_h>, 0, 23, Text::SetWaterFrom},
      {"water_to_h", member<int, &Settings::water_to_h>, 0, 23, Text::SetWaterTo},
  };
  return fields;
}

SettingError changeSetting(Settings& settings, const std::string& key, const std::string& value) {
  const SettingField* field = findField(key);
  if (field == nullptr) return SettingError::UnknownKey;
  Settings changed = settings;
  const SettingError error = assign(changed, *field, value);
  if (error != SettingError::None) return error;
  if (!isConsistent(changed)) return SettingError::WrongValue;
  while (!changed.server_url.empty() && changed.server_url.back() == '/') changed.server_url.pop_back();
  settings = changed;
  return SettingError::None;
}

std::string settingValue(const Settings& settings, const SettingField& field) {
  const std::string value = rawValue(settings, field);
  return field.is_secret && !value.empty() ? "********" : value;
}

Settings loadSettings(const FileStore& files) {
  Settings settings;
  JsonDocument document;
  if (deserializeJson(document, readText(files, kSettingsFile))) return settings;
  for (const SettingField& field : settingFields()) {
    // A value that became invalid after a firmware update is replaced with the default one.
    if (document[field.key].is<const char*>()) assign(settings, field, document[field.key].as<std::string>());
  }
  return settings;
}

bool saveSettings(FileStore& files, const Settings& settings) {
  JsonDocument document;
  for (const SettingField& field : settingFields()) document[field.key] = rawValue(settings, field);
  std::string text;
  serializeJson(document, text);
  return writeText(files, kSettingsFile, text);
}

}  // namespace bedwise
