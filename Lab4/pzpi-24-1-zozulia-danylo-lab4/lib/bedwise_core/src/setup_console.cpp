#include "setup_console.h"

#include <algorithm>
#include <cstdlib>

namespace bedwise {
namespace {

constexpr const char* kSpaces = " \t\r";

std::vector<std::string> splitWords(const std::string& line) {
  std::vector<std::string> words;
  size_t start = line.find_first_not_of(kSpaces);
  while (start != std::string::npos) {
    const size_t end = line.find_first_of(kSpaces, start);
    words.push_back(line.substr(start, end - start));
    start = line.find_first_not_of(kSpaces, end);
  }
  return words;
}

// The value of a setting is the rest of the line, because a network name may contain spaces.
std::string restAfterWords(const std::string& line, int count) {
  size_t position = 0;
  for (int word = 0; word < count; ++word) {
    position = line.find_first_not_of(' ', position);
    position = line.find(' ', position);
    if (position == std::string::npos) return "";
  }
  const size_t start = line.find_first_not_of(' ', position);
  const size_t end = line.find_last_not_of(" \r");
  return start == std::string::npos || end < start ? "" : line.substr(start, end - start + 1);
}

}  // namespace

PlatformRequest SetupConsole::execute(const std::string& line) {
  std::vector<std::string> words = splitWords(line);
  if (words.empty()) return PlatformRequest::None;
  const std::string command = words[0];
  words.resize(std::max<size_t>(words.size(), 3));

  if (command == "show") {
    show();
  } else if (command == "status") {
    console_.print(controller_.describe());
  } else if (command == "set") {
    set(words[1], restAfterWords(line, 2));
  } else if (command == "measure") {
    controller_.requestMeasurement();
  } else if (command == "sync") {
    controller_.requestSync();
  } else if (command == "dry" || command == "wet") {
    calibrateSoil(command, std::atoi(words[1].c_str()));
  } else if (command == "tank") {
    calibrateTank(words[1]);
  } else if (command == "pump") {
    calibratePump(words);
  } else if (command == "resume") {
    const int zone = std::atoi(words[1].c_str());
    if (zone >= 1 && zone <= kMaxZones) controller_.resumeZone(zone - 1);
  } else if (command == "stop" || command == "start") {
    controller_.setEmergencyStop(command == "stop");
  } else if (command == "restart") {
    return PlatformRequest::Restart;
  } else if (command == "factory-reset") {
    controller_.factoryReset();
    return PlatformRequest::Restart;
  } else {
    controller_.log(command == "help" ? Text::Help : Text::UnknownCommand);
  }
  return PlatformRequest::None;
}

void SetupConsole::show() {
  const Settings& settings = controller_.settings();
  for (const SettingField& field : settingFields()) {
    console_.print(format("%-16s = %-20s  %s", field.key, settingValue(settings, field).c_str(),
                          translate(field.description, settings.languageCode())));
  }
}

void SetupConsole::set(const std::string& key, const std::string& value) {
  Settings changed = controller_.settings();
  const SettingError error = changeSetting(changed, key, value);
  if (error != SettingError::None) {
    console_.print(describeError(error, key, changed.languageCode()));
    return;
  }
  controller_.applySettings(changed);
  controller_.log(Text::Saved);
  if (changed.server_url.rfind("http://", 0) == 0 && key == "server_url") controller_.log(Text::PlainHttp);
}

void SetupConsole::calibrateSoil(const std::string& point, int zone) {
  if (zone < 1 || zone > kMaxZones) {
    controller_.log(Text::OutOfRange, 1.0, static_cast<double>(kMaxZones));
    return;
  }
  saveCalibration(point + std::to_string(zone), zone - 1);
}

void SetupConsole::calibrateTank(const std::string& point) {
  if (point == "empty" || point == "full") {
    saveCalibration("tank_" + point, kTankChannel);
  } else {
    controller_.log(Text::UnknownCommand);
  }
}

void SetupConsole::saveCalibration(const std::string& key, int channel) {
  const float raw = controller_.sensors().readRaw(channel);
  Settings changed = controller_.settings();
  const SettingError error = changeSetting(changed, key, format("%.0f", raw));
  if (error != SettingError::None) {
    console_.print(describeError(error, key, changed.languageCode()));
    return;
  }
  controller_.applySettings(changed);
  controller_.log(Text::Calibrated, key.c_str(), raw);
  controller_.requestMeasurement();
}

void SetupConsole::calibratePump(const std::vector<std::string>& words) {
  if (words[1] == "run") {
    const int seconds = std::atoi(words[2].c_str());
    if (controller_.runPump(seconds)) {
      controller_.log(Text::PumpRunning, seconds);
    } else {
      controller_.log(Text::PumpBusy);
    }
  } else if (controller_.calibratePump(std::strtof(words[1].c_str(), nullptr))) {
    controller_.log(Text::PumpCalibrated, controller_.settings().flow_lpm);
  } else {
    controller_.log(Text::WrongValue);
  }
}

std::string describeError(SettingError error, const std::string& key, Language language) {
  switch (error) {
    case SettingError::None:
      return "";
    case SettingError::UnknownKey:
      return translate(Text::UnknownKey, language);
    case SettingError::NotNumber:
      return translate(Text::NotNumber, language);
    case SettingError::WrongValue:
      return translate(Text::WrongValue, language);
    case SettingError::OutOfRange:
      break;
  }
  const auto& fields = settingFields();
  const auto field = std::find_if(fields.begin(), fields.end(),
                                  [&key](const SettingField& item) { return key == item.key; });
  if (field == fields.end()) return translate(Text::WrongValue, language);
  return format(translate(Text::OutOfRange, language), field->minimum, field->maximum);
}

}  // namespace bedwise
