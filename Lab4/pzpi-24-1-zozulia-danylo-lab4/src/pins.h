// Wiring of the controller (see diagram.json).
#pragma once

#include <cstdint>

#include "domain.h"

namespace bedwise::pins {

// Inputs of ADC1 only: ADC2 does not work together with Wi-Fi. Order of the channels: four soil
// sensors, the level sensor of the tank, the photoresistor.
constexpr uint8_t kAnalog[kChannelCount] = {32, 33, 34, 35, 36, 39};

// Relays, the active level is high. These outputs stay low while the board is starting.
constexpr uint8_t kPump = 23;
constexpr uint8_t kValves[kMaxZones] = {16, 17, 18, 19};

constexpr uint8_t kLedRed = 25;
constexpr uint8_t kLedGreen = 26;
constexpr uint8_t kLedBlue = 27;

// Buttons connect the input to the ground.
constexpr uint8_t kStopButton = 13;
constexpr uint8_t kSetupButton = 14;

}  // namespace bedwise::pins
