// Text messages and commands in the serial port.
#pragma once

#include <optional>

#include "hardware.h"

namespace bedwise {

class SerialConsole : public Console {
 public:
  void print(const std::string& line) override;
  // Next complete line typed by the user.
  std::optional<std::string> readLine();

  // Copies the messages for the web page until endCapture() is called.
  void beginCapture();
  std::string endCapture();

 private:
  std::string input_;
  std::optional<std::string> captured_;
};

}  // namespace bedwise
