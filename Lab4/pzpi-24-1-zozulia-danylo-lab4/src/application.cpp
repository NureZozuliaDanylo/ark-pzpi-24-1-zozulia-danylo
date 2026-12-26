#include "application.h"

#include <Arduino.h>

#include "pins.h"

namespace bedwise {
namespace {

// The button "Setup": a short press releases the emergency stop, a long one opens the setup mode,
// a very long one restores factory settings.
constexpr uint32_t kDebounceMs = 50;
constexpr uint32_t kSetupHoldMs = 3000;
constexpr uint32_t kResetHoldMs = 10000;

}  // namespace

Application::Application(Esp32Board& board, FileStore& files)
    : board_(board),
      controller_(clock_, board, network_, files, console_),
      commands_(controller_, console_),
      portal_(controller_, console_, files) {}

void Application::begin() {
  pinMode(pins::kSetupButton, INPUT_PULLUP);
  controller_.begin();
  applyNetworkSettings();
  if (controller_.settings().wifi_ssid.empty()) portal_.start();
}

void Application::update() {
  if (board_.takeStopRequest()) controller_.setEmergencyStop(true);
  handleButtons();
  handleCommands();
  portal_.update();
  const bool is_connected = network_.isConnected();
  if (is_connected && !was_connected_) controller_.requestSync();
  was_connected_ = is_connected;
  controller_.tick();
}

void Application::applyNetworkSettings() {
  SystemClock::beginSync(controller_.settings().timezone);
  if (!controller_.settings().wifi_ssid.empty()) network_.configure(controller_.settings());
}

void Application::handleButtons() {
  const bool is_pressed = digitalRead(pins::kSetupButton) == LOW;
  const uint32_t held_ms = millis() - setup_pressed_ms_;
  if (is_pressed && !is_setup_pressed_) {
    setup_pressed_ms_ = millis();
    is_hold_handled_ = false;
  } else if (is_pressed && held_ms >= kResetHoldMs) {
    perform(commands_.execute("factory-reset"));
  } else if (is_pressed && held_ms >= kSetupHoldMs && !is_hold_handled_) {
    is_hold_handled_ = true;
    portal_.isActive() ? portal_.stop() : portal_.start();
  } else if (!is_pressed && is_setup_pressed_ && held_ms >= kDebounceMs && !is_hold_handled_) {
    controller_.setEmergencyStop(false);
  }
  is_setup_pressed_ = is_pressed;
}

void Application::handleCommands() {
  const std::optional<std::string> line = console_.readLine();
  if (line) perform(commands_.execute(*line));
  perform(portal_.takeRequest());
  if (controller_.takeSettingsChange()) applyNetworkSettings();
}

void Application::perform(PlatformRequest request) {
  if (request != PlatformRequest::Restart) return;
  board_.stopPump();
  delay(500);  // the answer of the web page and the messages have to be sent
  ESP.restart();
}

}  // namespace bedwise
