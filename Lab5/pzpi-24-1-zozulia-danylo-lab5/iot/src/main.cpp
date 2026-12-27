// Firmware of the BedWise watering controller for ESP32.
#include <Arduino.h>
#include <esp_task_wdt.h>

#include <memory>

#include "application.h"
#include "flash_files.h"

// A TLS handshake needs more stack than the default 8 KB leave for the program.
SET_LOOP_TASK_STACK_SIZE(16 * 1024);

namespace {

// Longer than the slowest exchange with the server; after that the board restarts itself.
constexpr int kWatchdogTimeoutS = 120;
constexpr int kLoopDelayMs = 10;

bedwise::Esp32Board board;
bedwise::FlashFiles files;
std::unique_ptr<bedwise::Application> application;

#ifdef BEDWISE_WOKWI
#ifndef BEDWISE_SERVER_URL
#define BEDWISE_SERVER_URL "http://host.wokwi.internal:8010"
#endif

// The flash memory of the simulator is empty after every start, so the network settings are known in
// advance; only the device key has to be entered.
void prepareSimulatorSettings() {
  if (files.size("settings.json") > 0) return;
  bedwise::Settings settings;
  settings.wifi_ssid = "Wokwi-GUEST";
  settings.server_url = BEDWISE_SERVER_URL;
  bedwise::saveSettings(files, settings);
}
#endif

}  // namespace

void setup() {
  board.begin();  // first of all the pump must be switched off
  Serial.begin(115200);
  if (!files.begin()) Serial.println("LittleFS error");
#ifdef BEDWISE_WOKWI
  prepareSimulatorSettings();
#endif
  application = std::make_unique<bedwise::Application>(board, files);
  application->begin();
  esp_task_wdt_init(kWatchdogTimeoutS, true);
  esp_task_wdt_add(nullptr);
}

void loop() {
  esp_task_wdt_reset();
  application->update();
  delay(kLoopDelayMs);
}
