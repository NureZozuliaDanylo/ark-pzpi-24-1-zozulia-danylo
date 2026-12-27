#include "pump_sequence.h"

#include <algorithm>

namespace bedwise {

void PumpSequence::start(const PulsePlan& plan, uint32_t now_ms) {
  plan_ = plan;
  phase_ = Phase::Pulse;
  phase_start_ms_ = now_ms;
  delivered_ms_ = 0;
  pulse_number_ = 1;
}

bool PumpSequence::update(uint32_t now_ms) {
  const uint32_t elapsed = now_ms - phase_start_ms_;
  if (phase_ == Phase::Pulse && elapsed >= plan_.pulse_ms) {
    delivered_ms_ += plan_.pulse_ms;
    phase_ = pulse_number_ >= plan_.count ? Phase::Idle : Phase::Pause;
  } else if (phase_ == Phase::Pause && elapsed >= plan_.pause_ms) {
    phase_ = Phase::Pulse;
    ++pulse_number_;
  } else {
    return false;
  }
  phase_start_ms_ = now_ms;
  return true;
}

void PumpSequence::stop(uint32_t now_ms) {
  delivered_ms_ = deliveredMs(now_ms);
  phase_ = Phase::Idle;
}

uint32_t PumpSequence::deliveredMs(uint32_t now_ms) const {
  if (phase_ != Phase::Pulse) return delivered_ms_;
  return delivered_ms_ + std::min(now_ms - phase_start_ms_, plan_.pulse_ms);
}

}  // namespace bedwise
