#include "application.h"

#include <Arduino.h>

#include <algorithm>

#include "pins.h"

namespace bedwise {
namespace {

// The button "Setup": a short press releases the emergency stop, a long one opens the setup mode,
// a very long one restores factory settings.
constexpr uint32_t kDebounceMs = 50;
constexpr uint32_t kSetupHoldMs = 3000;
constexpr uint32_t kResetHoldMs = 10000;

// The main loop can be busy with the exchange for several seconds, so the press is timed in the
// interrupt: a hold is recognized even if the loop did not see the button pressed.
portMUX_TYPE button_lock = portMUX_INITIALIZER_UNLOCKED;
volatile bool is_setup_down = false;
volatile uint32_t setup_down_ms = 0;
volatile uint32_t setup_release_hold_ms = 0;  // duration of a finished press, 0 when it is taken

void IRAM_ATTR onSetupButton() {
  const uint32_t now_ms = millis();
  const bool is_down = digitalRead(pins::kSetupButton) == LOW;
  portENTER_CRITICAL_ISR(&button_lock);
  if (is_down && !is_setup_down) {
    is_setup_down = true;
    setup_down_ms = now_ms;
  } else if (!is_down && is_setup_down) {
    is_setup_down = false;
    const uint32_t held_ms = now_ms - setup_down_ms;
    if (held_ms >= kDebounceMs) setup_release_hold_ms = held_ms;  // shorter changes are contact bounce
  }
  portEXIT_CRITICAL_ISR(&button_lock);
}

}  // namespace

Application::Application(Esp32Board& board, FileStore& files)
    : board_(board),
      controller_(clock_, board, network_, files, console_),
      commands_(controller_, console_),
      portal_(controller_, console_, files) {}

void Application::begin() {
  pinMode(pins::kSetupButton, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(pins::kSetupButton), onSetupButton, CHANGE);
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
  // Restarting the time synchronization on every change of any setting would break the exchange in progress.
  if (controller_.settings().timezone != timezone_) {
    timezone_ = controller_.settings().timezone;
    SystemClock::beginSync(timezone_);
  }
  if (!controller_.settings().wifi_ssid.empty()) network_.configure(controller_.settings());
}

void Application::handleButtons() {
  portENTER_CRITICAL(&button_lock);
  const uint32_t pressed_ms = is_setup_down ? millis() - setup_down_ms : 0;
  const uint32_t released_ms = setup_release_hold_ms;
  setup_release_hold_ms = 0;
  portEXIT_CRITICAL(&button_lock);

  // A long hold acts while the button is still pressed, so the user sees when to release it;
  // the duration of a finished press covers the case when the loop was busy the whole time.
  const uint32_t held_ms = std::max(pressed_ms, released_ms);
  if (held_ms >= kSetupHoldMs && !is_hold_handled_) {
    is_hold_handled_ = true;
    portal_.isActive() ? portal_.stop() : portal_.start();
  }
  if (held_ms >= kResetHoldMs && !is_reset_handled_) {
    is_reset_handled_ = true;  // once per press, the flash is not rewritten while the button is held
    perform(commands_.execute("factory-reset"));
  }
  if (released_ms == 0) return;
  if (released_ms < kSetupHoldMs) controller_.setEmergencyStop(false);
  is_hold_handled_ = false;
  is_reset_handled_ = false;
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
