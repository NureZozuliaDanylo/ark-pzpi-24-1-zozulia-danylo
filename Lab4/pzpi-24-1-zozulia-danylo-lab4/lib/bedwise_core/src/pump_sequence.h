// State machine of pulse watering. It does not block the program and measures the real pump time.
#pragma once

#include <cstdint>

#include "dosing.h"

namespace bedwise {

class PumpSequence {
 public:
  enum class Phase : uint8_t { Idle, Pulse, Pause };

  void start(const PulsePlan& plan, uint32_t now_ms);
  // Moves to the next phase when its time comes. Returns true if the phase has changed.
  bool update(uint32_t now_ms);
  void stop(uint32_t now_ms);

  Phase phase() const { return phase_; }
  uint32_t pulseMs() const { return plan_.pulse_ms; }
  // Pump time since the start. A pulse is never counted longer than planned, because the timer of
  // the board switches the pump off in time even when the program is late.
  uint32_t deliveredMs(uint32_t now_ms) const;
  int pulseNumber() const { return pulse_number_; }
  int pulseCount() const { return plan_.count; }

 private:
  PulsePlan plan_;
  Phase phase_ = Phase::Idle;
  uint32_t phase_start_ms_ = 0;
  uint32_t delivered_ms_ = 0;  // without the current pulse
  int pulse_number_ = 0;
};

}  // namespace bedwise
