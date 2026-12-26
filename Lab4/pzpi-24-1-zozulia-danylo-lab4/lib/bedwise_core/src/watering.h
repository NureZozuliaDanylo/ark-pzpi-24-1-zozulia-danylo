// Execution of one watering: pump pulses, control of the tank, accounting of the spent water.
#pragma once

#include <optional>

#include "domain.h"
#include "hardware.h"
#include "pump_sequence.h"

namespace bedwise {

struct WateringTask {
  int command_id = 0;  // 0: the decision was made by the device
  int bed_id = 0;      // 0: calibration of the pump
  int zone = 0;
  float volume_l = 0;
  int pulse_count = 1;
  int pause_s = 0;
};

// Result for the server, stored in flash memory until it is sent.
struct WateringReport {
  int32_t command_id;
  int32_t bed_id;
  int32_t zone;
  uint32_t started_at;
  uint32_t duration_s;  // pump time without pauses
  float volume_l;
  Refusal refusal;
};

class WateringUnit {
 public:
  WateringUnit(Board& board, const Clock& clock, FileStore& files)
      : board_(board), clock_(clock), files_(files) {}

  // Watering that was interrupted by a restart or a power failure.
  std::optional<WateringReport> recover();

  void start(const WateringTask& task, float flow_lpm, int max_pulse_s);
  // Continues the watering; returns a report when it is over.
  std::optional<WateringReport> update();
  WateringReport interrupt(Refusal refusal);

  bool isActive() const { return sequence_.phase() != PumpSequence::Phase::Idle; }
  bool isPumping() const { return sequence_.phase() == PumpSequence::Phase::Pulse; }
  const WateringTask& task() const { return task_; }
  const PumpSequence& sequence() const { return sequence_; }
  uint32_t lastPumpMs() const { return last_pump_ms_; }

 private:
  void startPulse();
  WateringReport finish(Refusal refusal);
  WateringReport makeReport(uint32_t pump_ms, Refusal refusal) const;

  Board& board_;
  const Clock& clock_;
  FileStore& files_;
  WateringTask task_;
  PumpSequence sequence_;
  float flow_lpm_ = 0;
  uint32_t started_at_ = 0;
  uint32_t last_pump_ms_ = 0;
};

}  // namespace bedwise
