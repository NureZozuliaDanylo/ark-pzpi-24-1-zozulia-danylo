#include "watering.h"

#include <cmath>

namespace bedwise {
namespace {

constexpr const char* kProgressFile = "watering";

}  // namespace

std::optional<WateringReport> WateringUnit::recover() {
  WateringReport report{};
  const bool is_found = files_.read(kProgressFile, 0, &report, sizeof(report)) == sizeof(report);
  files_.remove(kProgressFile);
  return is_found ? std::optional<WateringReport>(report) : std::nullopt;
}

void WateringUnit::start(const WateringTask& task, float flow_lpm, int max_pulse_s) {
  task_ = task;
  flow_lpm_ = flow_lpm;
  started_at_ = clock_.now();
  const PulsePlan plan = makePulsePlan(task.volume_l, flow_lpm, task.pulse_count, task.pause_s, max_pulse_s);
  sequence_.start(plan, clock_.millis());
  startPulse();
}

std::optional<WateringReport> WateringUnit::update() {
  if (!isActive() || !sequence_.update(clock_.millis())) return std::nullopt;
  switch (sequence_.phase()) {
    case PumpSequence::Phase::Pulse:
      startPulse();
      return std::nullopt;
    case PumpSequence::Phase::Pause:
      board_.stopPump();
      return std::nullopt;
    default:
      return finish(Refusal::None);
  }
}

WateringReport WateringUnit::interrupt(Refusal refusal) {
  sequence_.stop(clock_.millis());
  return finish(refusal);
}

void WateringUnit::startPulse() {
  // The pulse is recorded in advance as completed: after a power failure the spent water may be
  // overestimated by one pulse, but never underestimated.
  const uint32_t expected_ms = sequence_.deliveredMs(clock_.millis()) + sequence_.pulseMs();
  const WateringReport progress = makeReport(expected_ms, Refusal::Restart);
  files_.replace(kProgressFile, &progress, sizeof(progress));
  board_.startPump(task_.zone, sequence_.pulseMs());
}

WateringReport WateringUnit::finish(Refusal refusal) {
  board_.stopPump();
  files_.remove(kProgressFile);
  last_pump_ms_ = sequence_.deliveredMs(clock_.millis());
  return makeReport(last_pump_ms_, refusal);
}

WateringReport WateringUnit::makeReport(uint32_t pump_ms, Refusal refusal) const {
  WateringReport report{};
  report.command_id = task_.command_id;
  report.bed_id = task_.bed_id;
  report.zone = task_.zone;
  report.started_at = started_at_;
  report.duration_s = static_cast<uint32_t>(std::lround(static_cast<float>(pump_ms) / kMsPerSecond));
  report.volume_l = volumeForTime(pump_ms, flow_lpm_);
  report.refusal = refusal;
  return report;
}

}  // namespace bedwise
