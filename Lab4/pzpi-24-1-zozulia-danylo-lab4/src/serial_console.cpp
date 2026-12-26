#include "serial_console.h"

#include <Arduino.h>

namespace bedwise {
namespace {

constexpr size_t kMaxLineLength = 256;

}  // namespace

void SerialConsole::print(const std::string& line) {
  Serial.println(line.c_str());
  if (captured_) *captured_ += line + "\n";
}

std::optional<std::string> SerialConsole::readLine() {
  while (Serial.available() > 0) {
    const char symbol = static_cast<char>(Serial.read());
    if (symbol == '\n' || symbol == '\r') {
      if (input_.empty()) continue;
      std::string line;
      line.swap(input_);
      return line;
    }
    if (input_.size() < kMaxLineLength) input_ += symbol;
  }
  return std::nullopt;
}

void SerialConsole::beginCapture() { captured_ = ""; }

std::string SerialConsole::endCapture() {
  const std::string text = captured_.value_or("");
  captured_.reset();
  return text;
}

}  // namespace bedwise
