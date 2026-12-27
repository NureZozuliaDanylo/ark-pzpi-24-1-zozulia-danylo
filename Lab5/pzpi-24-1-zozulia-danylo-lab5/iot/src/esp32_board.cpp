#include "esp32_board.h"

#include <Arduino.h>

#include "pins.h"

namespace bedwise {
namespace {

constexpr int kSampleIntervalUs = 500;

volatile bool is_stop_requested = false;

// The pump is switched off before the valve closes, so that it does not work against a closed pipe.
void IRAM_ATTR switchEverythingOff() {
  digitalWrite(pins::kPump, LOW);
  for (const uint8_t valve : pins::kValves) digitalWrite(valve, LOW);
}

// The button acts directly on the relay and does not depend on the state of the main program.
void IRAM_ATTR onStopButton() {
  switchEverythingOff();
  is_stop_requested = true;
}

}  // namespace

void Esp32Board::begin() {
  pinMode(pins::kPump, OUTPUT);
  for (const uint8_t valve : pins::kValves) pinMode(valve, OUTPUT);
  switchEverythingOff();
  for (const uint8_t led : {pins::kLedRed, pins::kLedGreen, pins::kLedBlue}) pinMode(led, OUTPUT);
  analogReadResolution(12);

  esp_timer_create_args_t options = {};
  options.callback = [](void*) { switchEverythingOff(); };
  options.name = "pump_limit";
  ESP_ERROR_CHECK(esp_timer_create(&options, &pump_timer_));

  pinMode(pins::kStopButton, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(pins::kStopButton), onStopButton, FALLING);
}

int Esp32Board::readAnalog(int channel) {
  delayMicroseconds(kSampleIntervalUs);  // neighboring samples must not catch the same interference
  return analogRead(pins::kAnalog[channel]);
}

void Esp32Board::startPump(int zone, uint32_t limit_ms) {
  if (is_stop_requested) return;
  esp_timer_stop(pump_timer_);
  if (esp_timer_start_once(pump_timer_, limit_ms * 1000ULL) != ESP_OK) return;
  digitalWrite(pins::kValves[zone], HIGH);
  digitalWrite(pins::kPump, HIGH);
}

void Esp32Board::stopPump() {
  esp_timer_stop(pump_timer_);
  switchEverythingOff();
}

void Esp32Board::showState(DeviceState state) {
  const LedPattern pattern = ledPattern(state);
  const bool is_lit = pattern.blink_ms == 0 || ::millis() / pattern.blink_ms % 2 == 0;
  digitalWrite(pins::kLedRed, is_lit && pattern.red);
  digitalWrite(pins::kLedGreen, is_lit && pattern.green);
  digitalWrite(pins::kLedBlue, is_lit && pattern.blue);
}

bool Esp32Board::takeStopRequest() {
  const bool is_requested = is_stop_requested;
  is_stop_requested = false;
  return is_requested;
}

}  // namespace bedwise
