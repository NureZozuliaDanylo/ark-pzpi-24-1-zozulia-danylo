// Local settings of the device. They are changed through the web page of the setup mode or through
// commands in the serial port and are kept in flash memory.
#pragma once

#include <array>
#include <string>
#include <variant>
#include <vector>

#include "conversion.h"
#include "domain.h"
#include "hardware.h"
#include "texts.h"

namespace bedwise {

struct Settings {
  std::string language = "uk";
  std::string wifi_ssid;
  std::string wifi_password;
  std::string server_url;
  std::string device_key;
  std::string timezone = "EET-2EEST,M3.5.0/3,M10.5.0/4";  // POSIX format, Kyiv

  int zones = kMaxZones;
  int measure_s = 0;  // 0: the interval comes from the server
  int sync_s = 60;
  float ema_alpha = 0.4F;

  float flow_lpm = 0;                                // 0: the value comes from the server
  std::array<SoilCalibration, kMaxZones> soil = {};  // 0 and 0: the calibration comes from the server
  TankCalibration tank = {0, 4095, 200};

  float max_single_l = 50;
  int max_pulse_s = 300;

  // Autonomous mode.
  int autonomy_min = 30;
  float trial_dose_l = 2;
  int pause_s = 300;
  int soak_min = 30;
  int water_from_h = 0;  // equal hours: watering is allowed all day
  int water_to_h = 0;

  Language languageCode() const { return language == "en" ? Language::English : Language::Ukrainian; }
};

struct SettingField {
  using Text = std::string& (*)(Settings&);
  using Integer = int& (*)(Settings&);
  using Real = float& (*)(Settings&);

  const char* key;
  std::variant<Text, Integer, Real> access;
  // Range of a number or of the length of a text.
  float minimum;
  float maximum;
  bedwise::Text description;
  bool is_secret = false;
};

enum class SettingError : uint8_t { None, UnknownKey, NotNumber, OutOfRange, WrongValue };

const std::vector<SettingField>& settingFields();

// Checks the value and writes it into the settings; on an error the settings do not change.
SettingError changeSetting(Settings& settings, const std::string& key, const std::string& value);

// Value for showing to the user; a secret is replaced with asterisks.
std::string settingValue(const Settings& settings, const SettingField& field);

Settings loadSettings(const FileStore& files);
bool saveSettings(FileStore& files, const Settings& settings);

}  // namespace bedwise
