// Connects the logic with the hardware of ESP32.
#pragma once

#include <string>

#include "controller.h"
#include "esp32_board.h"
#include "network.h"
#include "serial_console.h"
#include "setup_console.h"
#include "setup_portal.h"

namespace bedwise {

class Application {
 public:
  // The file system must be ready.
  Application(Esp32Board& board, FileStore& files);

  void begin();
  void update();

 private:
  void applyNetworkSettings();
  void handleButtons();
  void handleCommands();
  void perform(PlatformRequest request);

  Esp32Board& board_;
  SystemClock clock_;
  Network network_;
  SerialConsole console_;
  Controller controller_;
  SetupConsole commands_;
  SetupPortal portal_;
  bool is_hold_handled_ = false;  // the current press of "Setup" has already opened or closed the page
  bool is_reset_handled_ = false;
  bool was_connected_ = false;
  std::string timezone_;  // the time zone of the running synchronization
};

}  // namespace bedwise
