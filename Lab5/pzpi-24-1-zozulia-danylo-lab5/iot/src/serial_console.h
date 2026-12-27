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
  // Terminals wrap pasted text in control sequences (ESC [ 200 ~ ... ESC [ 201 ~); they and other
  // control characters are skipped.
  enum class Escape { None, Started, Sequence };
  bool isTerminalControl(char symbol);
  void eraseLastSymbol();

  std::string input_;
  std::optional<std::string> captured_;
  Escape escape_ = Escape::None;
};

}  // namespace bedwise
