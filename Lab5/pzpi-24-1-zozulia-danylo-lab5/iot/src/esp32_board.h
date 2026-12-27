// Sensors, relays, buttons and the LED of the controller.
#pragma once

#include <esp_timer.h>

#include "hardware.h"

namespace bedwise {

class Esp32Board : public Board {
 public:
  void begin();

  int readAnalog(int channel) override;
  void startPump(int zone, uint32_t limit_ms) override;
  void stopPump() override;
  void showState(DeviceState state) override;

  // True once after the emergency button has been pressed.
  bool takeStopRequest();

 private:
  esp_timer_handle_t pump_timer_ = nullptr;
};

}  // namespace bedwise
