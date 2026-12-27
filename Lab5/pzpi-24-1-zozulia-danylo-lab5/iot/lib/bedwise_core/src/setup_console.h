// Commands for setup and calibration. The serial port and the web page use the same commands.
#pragma once

#include <string>
#include <vector>

#include "controller.h"

namespace bedwise {

// Operation that only the platform can perform.
enum class PlatformRequest : uint8_t { None, Restart };

class SetupConsole {
 public:
  SetupConsole(Controller& controller, Console& console) : controller_(controller), console_(console) {}

  PlatformRequest execute(const std::string& line);

 private:
  void show();
  void set(const std::string& key, const std::string& value);
  void calibrateSoil(const std::string& point, int zone);
  void calibrateTank(const std::string& point);
  void calibratePump(const std::vector<std::string>& words);
  void saveCalibration(const std::string& key, int channel);

  Controller& controller_;
  Console& console_;
};

// Reason of the error for the user.
std::string describeError(SettingError error, const std::string& key, Language language);

}  // namespace bedwise
