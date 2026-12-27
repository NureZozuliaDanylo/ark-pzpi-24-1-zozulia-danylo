// Setup mode: an access point of the device and a web page with the settings.
#pragma once

#include <WebServer.h>

#include <functional>

#include "controller.h"
#include "serial_console.h"
#include "setup_console.h"

namespace bedwise {

class SetupPortal {
 public:
  SetupPortal(Controller& controller, SerialConsole& console, FileStore& files);

  void start();
  void stop();
  void update();
  bool isActive() const { return is_active_; }
  // Request received from the web page since the last call.
  PlatformRequest takeRequest();

 private:
  void showPage(const std::string& messages);
  void saveSettingsFromForm();
  void executeCommand();
  std::string accessPointPassword();

  Controller& controller_;
  SerialConsole& console_;
  FileStore& files_;
  SetupConsole commands_;
  WebServer server_{80};
  PlatformRequest request_ = PlatformRequest::None;
  bool is_active_ = false;
  uint32_t last_activity_ms_ = 0;
};

}  // namespace bedwise
