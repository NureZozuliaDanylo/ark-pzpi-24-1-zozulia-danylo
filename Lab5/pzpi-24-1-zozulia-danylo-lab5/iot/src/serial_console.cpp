#include "serial_console.h"

#include <Arduino.h>

namespace bedwise {
namespace {

constexpr size_t kMaxLineLength = 256;
constexpr char kEscape = '\x1b';
constexpr char kBackspace = '\b';
constexpr char kDelete = '\x7f';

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
    if (symbol == kBackspace || symbol == kDelete) {
      eraseLastSymbol();
      continue;
    }
    if (isTerminalControl(symbol)) continue;
    if (input_.size() < kMaxLineLength) input_ += symbol;
  }
  return std::nullopt;
}

void SerialConsole::eraseLastSymbol() {
  // A Cyrillic letter takes two bytes in UTF-8: continuation bytes look like 10xxxxxx.
  while (!input_.empty() && (static_cast<unsigned char>(input_.back()) & 0xC0) == 0x80) input_.pop_back();
  if (!input_.empty()) input_.pop_back();
}

bool SerialConsole::isTerminalControl(char symbol) {
  switch (escape_) {
    case Escape::None:
      if (symbol != kEscape) return static_cast<unsigned char>(symbol) < ' ' && symbol != '\t';
      escape_ = Escape::Started;
      return true;
    case Escape::Started:
      escape_ = symbol == '[' ? Escape::Sequence : Escape::None;
      return true;
    case Escape::Sequence:
      // Parameters are digits and separators; a letter or '~' ends the sequence.
      if (symbol >= '@' && symbol <= '~') escape_ = Escape::None;
      return true;
  }
  return false;
}

void SerialConsole::beginCapture() { captured_ = ""; }

std::string SerialConsole::endCapture() {
  const std::string text = captured_.value_or("");
  captured_.reset();
  return text;
}

}  // namespace bedwise
