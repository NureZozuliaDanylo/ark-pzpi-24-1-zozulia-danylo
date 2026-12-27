#include "controller.h"

#include <algorithm>

#include "time_format.h"

namespace bedwise {
namespace {

constexpr const char* kGardenFile = "garden.json";
constexpr const char* kBudgetFile = "budget";
constexpr const char* kStopFile = "stop";

struct BudgetRecord {
  int32_t day;
  float used_l;
};

// Measurements are kept for 7 days: 6 channels every 15 minutes are 4032 records. A segment of
// 256 records occupies exactly one flash block of 4 KB; 17 segments hold at least 4096 records.
constexpr size_t kMeasurementSegment = 256;
constexpr size_t kMeasurementSegments = 17;
static_assert(sizeof(Measurement) == 12, "with the checksum a record occupies 16 bytes");
constexpr size_t kReportSegment = 32;
constexpr size_t kReportSegments = 8;

// A session is limited, so that the exchange of a long backlog does not block the device.
constexpr size_t kMeasurementBatch = 100;
constexpr int kBatchesPerSession = 3;
constexpr size_t kReportsPerSession = 10;
constexpr uint32_t kBacklogPauseMs = 5 * kMsPerSecond;

constexpr uint32_t kConfigIntervalMs = 10 * kMsPerMinute;
constexpr uint32_t kTankCheckIntervalMs = kMsPerSecond;

// Comparison that remains correct when the millisecond counter overflows (every 49.7 days).
bool isDue(uint32_t moment_ms, uint32_t now_ms) { return static_cast<int32_t>(now_ms - moment_ms) >= 0; }

uint32_t earlier(uint32_t first_ms, uint32_t second_ms) {
  return isDue(first_ms, second_ms) ? first_ms : second_ms;
}

}  // namespace

Controller::Controller(Clock& clock, Board& board, HttpTransport& transport, FileStore& files,
                       Console& console)
    : clock_(clock),
      board_(board),
      files_(files),
      console_(console),
      server_(transport),
      settings_(loadSettings(files)),
      sensors_(board, settings_, garden_),
      watering_(board, clock, files),
      planner_(settings_, garden_, files),
      measurements_(files, "m", kMeasurementSegment, kMeasurementSegments),
      reports_(files, "r", kReportSegment, kReportSegments) {}

void Controller::begin() {
  board_.stopPump();
  loadState();
  const uint32_t now_ms = clock_.millis();
  next_measurement_ms_ = next_sync_ms_ = next_config_ms_ = last_contact_ms_ = now_ms;
  log(Text::Started, kFirmwareVersion);
  if (const auto interrupted = watering_.recover()) {
    log(Text::InterruptedByRestart, static_cast<int>(interrupted->zone + 1), interrupted->volume_l);
    budget_.spend(interrupted->volume_l);
    saveBudget();
    if (interrupted->bed_id > 0) reports_.push(*interrupted);
  }
  board_.showState(state());
}

void Controller::tick() {
  updateBudget();
  updateWatering();
  if (isDue(next_measurement_ms_, clock_.millis())) measure();
  if (isDue(next_sync_ms_, clock_.millis())) synchronize();
  updateAutonomousMode();
  planAutonomousWatering();
  startNextTask();
  board_.showState(state());
}

// ---------------------------------------------------------------- actions of the user

void Controller::setEmergencyStop(bool is_on) {
  if (is_on == is_emergency_stop_) return;
  is_emergency_stop_ = is_on;
  if (is_on) {
    board_.stopPump();
    files_.replace(kStopFile, "1", 1);  // the stop remains in force after a restart
    log(Text::EmergencyOn);
    if (watering_.isActive()) finishWatering(watering_.interrupt(Refusal::EmergencyStop));
  } else {
    files_.remove(kStopFile);
    log(Text::EmergencyOff);
  }
  board_.showState(state());
}

void Controller::requestSync() { next_sync_ms_ = next_config_ms_ = clock_.millis(); }

void Controller::applySettings(const Settings& settings) {
  const bool is_server_changed =
      settings.server_url != settings_.server_url || settings.device_key != settings_.device_key;
  for (int zone = 0; zone < kMaxZones; ++zone) {
    // Values on the old and the new scale must not be averaged.
    if (settings.soil[zone] != settings_.soil[zone]) sensors_.resetFilter(zone);
  }
  settings_ = settings;
  saveSettings(files_, settings_);
  is_settings_changed_ = true;
  if (is_server_changed) requestSync();
  // A shorter interval takes effect at once, not after the end of the previous one.
  const uint32_t now_ms = clock_.millis();
  next_measurement_ms_ = earlier(next_measurement_ms_, now_ms + measureIntervalMs());
  next_sync_ms_ = earlier(next_sync_ms_, now_ms + settings_.sync_s * kMsPerSecond);
}

bool Controller::takeSettingsChange() {
  const bool is_changed = is_settings_changed_;
  is_settings_changed_ = false;
  return is_changed;
}

bool Controller::runPump(int seconds) {
  if (is_emergency_stop_ || watering_.isActive() || seconds < 1 || seconds > settings_.max_pulse_s)
    return false;
  WateringTask test;
  test.volume_l = volumeForTime(seconds * kMsPerSecond, flowRate());
  if (test.volume_l > availableWater()) return false;
  watering_.start(test, flowRate(), settings_.max_pulse_s);
  return true;
}

bool Controller::calibratePump(float volume_l) {
  const uint32_t pump_ms = watering_.lastPumpMs();
  if (watering_.isActive() || pump_ms == 0 || volume_l <= 0) return false;
  Settings changed = settings_;
  const float flow_lpm = volume_l / (static_cast<float>(pump_ms) / kMsPerMinute);
  if (changeSetting(changed, "flow_lpm", format("%.3f", flow_lpm)) != SettingError::None) return false;
  applySettings(changed);
  return true;
}

void Controller::resumeZone(int zone) {
  planner_.resume(zone);
  log(Text::ZoneResumed, zone + 1);
}

DeviceState Controller::state() const {
  StateFlags flags{};
  flags.setup_mode = is_setup_mode_;
  flags.emergency_stop = is_emergency_stop_;
  flags.watering = watering_.isActive();
  flags.fault = sensors_.hasFault() || is_key_rejected_;
  flags.tank_empty = sensors_.tank() && *sensors_.tank() <= garden_.reserve_l;
  flags.connected = is_connected_;
  flags.autonomous = is_autonomous_;
  return selectState(flags);
}

void Controller::factoryReset() {
  if (watering_.isActive()) watering_.interrupt(Refusal::Restart);
  for (const std::string& name : files_.list()) files_.remove(name);
  log(Text::FactoryReset);
}

std::string Controller::describe() const {
  const auto line = [this](Text text, auto... values) {
    return format(translate(text, settings_.languageCode()), values...) + "\n";
  };
  const auto state_name =
      static_cast<Text>(static_cast<int>(Text::StateConnected) + static_cast<int>(state()));
  std::string text = line(Text::StatusState, translate(state_name, settings_.languageCode()));
  if (clock_.now() > 0) text += line(Text::StatusTime, formatTime(clock_.now()).c_str());
  for (int zone = 0; zone < settings_.zones; ++zone) {
    if (garden_.zones[zone].bed_id > 0) text += line(Text::StatusZone, zone + 1, describeZone(zone).c_str());
  }
  if (sensors_.tank()) text += line(Text::StatusTank, *sensors_.tank(), garden_.reserve_l);
  text += line(Text::StatusWater, budget_.used(), garden_.daily_limit_l, flowRate());
  text += line(Text::StatusQueue, static_cast<int>(measurements_.size()), static_cast<int>(reports_.size()));
  return text;
}

std::string Controller::describeZone(int zone) const {
  const ZoneConfig& config = garden_.zones[zone];
  const std::optional<float> moisture = sensors_.smoothedMoisture(zone);
  std::string text = moisture ? format("%.1f %%", *moisture) : "-";
  if (config.moisture_min && config.moisture_max) {
    text += format(" (%.0f–%.0f %%)", *config.moisture_min, *config.moisture_max);
  }
  if (planner_.litersPerPercent(zone) > 0) text += format(", %.3f l/%%", planner_.litersPerPercent(zone));
  if (planner_.isSuspended(zone)) {
    text += std::string(", ") + translate(Text::StatusSuspended, settings_.languageCode());
  }
  return text;
}

// ---------------------------------------------------------------- watering

void Controller::updateWatering() {
  const int pulse = watering_.sequence().pulseNumber();
  const bool was_active = watering_.isActive();
  if (const auto report = watering_.update()) {
    finishWatering(*report);
  } else if (was_active && watering_.sequence().pulseNumber() != pulse) {
    log(Text::PulseStarted, watering_.task().zone + 1, watering_.sequence().pulseNumber(),
        watering_.sequence().pulseCount(), watering_.sequence().pulseMs() / 1000.0);
  }
  if (watering_.isPumping()) checkTankDuringWatering();

  const auto result = planner_.checkSoaking(sensors_, clock_.millis());
  if (!result) return;
  if (result->is_suspended) {
    log(Text::ZoneSuspended, result->zone + 1);
  } else if (!result->is_effective) {
    log(Text::NoMoistureGain, result->zone + 1);
  } else {
    log(Text::ResponseLearned, result->zone + 1, result->moisture_gain,
        planner_.litersPerPercent(result->zone));
  }
  requestMeasurement();
}

void Controller::startNextTask() {
  if (tasks_.empty() || watering_.isActive()) return;
  WateringTask task = tasks_.front();
  tasks_.pop_front();
  const int zone = garden_.findZone(task.bed_id);
  if (zone < 0 || zone >= settings_.zones) {
    refuse(task, Refusal::UnknownBed);
    return;
  }
  task.zone = zone;
  moisture_before_ = sensors_.readMoisture(zone);
  const Refusal refusal = checkTask(task, moisture_before_);
  if (refusal != Refusal::None) {
    refuse(task, refusal);
    return;
  }
  if (task.command_id > 0) {
    log(Text::CommandReceived, task.command_id, zone + 1, task.volume_l);
  } else {
    log(Text::AutonomousDose, zone + 1, task.volume_l);
  }
  watering_.start(task, flowRate(), settings_.max_pulse_s);
  log(Text::PulseStarted, zone + 1, 1, watering_.sequence().pulseCount(),
      watering_.sequence().pulseMs() / 1000.0);
}

void Controller::finishWatering(const WateringReport& report) {
  budget_.spend(report.volume_l);
  saveBudget();
  if (report.refusal == Refusal::None) {
    log(Text::WateringFinished, static_cast<int>(report.zone + 1), report.volume_l);
  } else {
    log(Text::WateringInterrupted, static_cast<int>(report.zone + 1), refusalCode(report.refusal),
        report.volume_l);
  }
  if (report.bed_id > 0) {
    if (report.volume_l > 0)
      planner_.onWatered(report.zone, report.volume_l, moisture_before_, clock_.millis());
    reports_.push(report);
    next_sync_ms_ = clock_.millis();
  }
  requestMeasurement();
}

void Controller::refuse(const WateringTask& task, Refusal refusal) {
  log(Text::CommandRefused, task.command_id, refusalCode(refusal));
  if (task.command_id == 0) return;  // the server does not know about this decision
  WateringReport report{};
  report.command_id = task.command_id;
  report.bed_id = task.bed_id;
  report.started_at = clock_.now();
  report.refusal = refusal;
  reports_.push(report);
  next_sync_ms_ = clock_.millis();
}

Refusal Controller::checkTask(const WateringTask& task, std::optional<float> moisture) const {
  SafetyInput input;
  input.volume_l = task.volume_l;
  input.max_single_volume_l = settings_.max_single_l;
  input.moisture = moisture;
  input.moisture_max = garden_.zones[task.zone].moisture_max;
  input.has_tank_sensor = garden_.has_tank_sensor;
  input.tank_l = sensors_.readTank();
  input.reserve_l = garden_.reserve_l;
  input.daily_remainder_l = budget_.remainder(garden_.daily_limit_l);
  input.emergency_stop = is_emergency_stop_;
  return checkSafety(input);
}

void Controller::checkTankDuringWatering() {
  if (!garden_.has_tank_sensor || !isDue(next_tank_check_ms_, clock_.millis())) return;
  next_tank_check_ms_ = clock_.millis() + kTankCheckIntervalMs;
  const std::optional<float> tank = sensors_.readTank();
  if (!tank) {
    finishWatering(watering_.interrupt(Refusal::TankUnknown));
  } else if (*tank < garden_.reserve_l) {
    finishWatering(watering_.interrupt(Refusal::TankLow));
  }
}

void Controller::updateAutonomousMode() {
  const uint32_t silence_ms = clock_.millis() - last_contact_ms_;
  const bool is_needed = has_garden_ && silence_ms >= settings_.autonomy_min * kMsPerMinute;
  if (is_needed == is_autonomous_) return;
  is_autonomous_ = is_needed;
  log(is_needed ? Text::AutonomousOn : Text::AutonomousOff);
  if (is_needed) requestMeasurement();
}

void Controller::planAutonomousWatering() {
  if (!is_autonomous_ || !has_new_data_ || !tasks_.empty() || watering_.isActive()) return;
  has_new_data_ = false;
  if (is_emergency_stop_) return;
  const uint32_t now = clock_.now();
  if (now > 0 && !isHourAllowed(clock_.toLocal(now).hour, settings_.water_from_h, settings_.water_to_h))
    return;
  for (const WateringTask& task : planner_.plan(sensors_, availableWater())) tasks_.push_back(task);
}

float Controller::availableWater() const {
  const float daily = budget_.remainder(garden_.daily_limit_l);
  if (!garden_.has_tank_sensor) return daily;
  return std::clamp(sensors_.tank().value_or(0) - garden_.reserve_l, 0.0F, daily);
}

// ---------------------------------------------------------------- measurements

void Controller::measure() {
  next_measurement_ms_ = clock_.millis() + measureIntervalMs();
  if (!has_garden_) return;
  sensors_.measureAll();
  has_new_data_ = true;
  reportFaults();
  std::string summary;
  for (int channel = 0; channel < kChannelCount; ++channel) {
    if (!sensors_.isUsed(channel) || sensors_.isFaulty(channel)) continue;
    const Measurement measurement{clock_.now(), sensors_.valueForServer(channel), channel};
    if (measurement.measured_at > 0) measurements_.push(measurement);
    if (channel < kMaxZones) {
      if (const auto moisture = sensors_.smoothedMoisture(channel)) {
        summary += format(" %d: %.1f %%;", channel + 1, *moisture);
      }
    } else {
      const Text unit = channel == kTankChannel ? Text::UnitLiters : Text::UnitLux;
      summary += format(" %.1f %s;", measurement.value, translate(unit, settings_.languageCode()));
    }
  }
  log(Text::Measured, summary.c_str());
  next_sync_ms_ = clock_.millis();
}

void Controller::reportFaults() {
  for (int channel = 0; channel < kChannelCount; ++channel) {
    const bool is_faulty = sensors_.isFaulty(channel);
    if (is_faulty == reported_faults_[channel]) continue;
    reported_faults_[channel] = is_faulty;
    if (is_faulty) {
      log(Text::SensorFault, channel, sensors_.raw(channel));
    } else {
      log(Text::SensorRestored, channel);
    }
  }
}

uint32_t Controller::measureIntervalMs() const {
  return (settings_.measure_s > 0 ? settings_.measure_s : garden_.measure_interval_s) * kMsPerSecond;
}

// ---------------------------------------------------------------- exchange with the server

void Controller::synchronize() {
  is_connected_ = !settings_.server_url.empty() && !settings_.device_key.empty() && exchangeData();
  const bool has_backlog = is_connected_ && measurements_.size() >= kMeasurementBatch;
  next_sync_ms_ = clock_.millis() + (has_backlog ? kBacklogPauseMs : settings_.sync_s * kMsPerSecond);
}

bool Controller::exchangeData() {
  if (!updateConfig()) return false;
  const size_t measurements = measurements_.size();
  const size_t reports = reports_.size();
  const bool is_sent = sendReports() && sendMeasurements();
  if (measurements_.size() < measurements || reports_.size() < reports) {
    log(Text::Synchronized, static_cast<int>(measurements - measurements_.size()),
        static_cast<int>(reports - reports_.size()));
  }
  return is_sent && receiveCommands();
}

bool Controller::updateConfig() {
  if (has_garden_ && is_connected_ && !isDue(next_config_ms_, clock_.millis())) return true;
  std::string json;
  if (!isDelivered(server_.fetchConfig(json))) return false;
  const std::optional<GardenConfig> config = parseGardenConfig(json);
  if (!config) return false;
  if (clock_.now() == 0 && config->server_time > 0) clock_.setNow(config->server_time);
  if (!has_garden_) requestMeasurement();
  garden_ = *config;
  has_garden_ = true;
  next_config_ms_ = clock_.millis() + kConfigIntervalMs;
  writeText(files_, kGardenFile, json);
  const int zones = std::count_if(garden_.zones.begin(), garden_.zones.end(),
                                  [](const ZoneConfig& zone) { return zone.bed_id > 0; });
  log(Text::ConfigReceived, zones);
  return true;
}

bool Controller::sendReports() {
  for (size_t sent = 0; sent < kReportsPerSession && !reports_.empty(); ++sent) {
    size_t taken = 0;
    for (WateringReport& report : reports_.peek(1, taken)) {
      if (report.started_at == 0) report.started_at = clock_.now();
      if (!isDelivered(server_.sendReport(report))) return false;
    }
    reports_.pop(taken);
  }
  return true;
}

bool Controller::sendMeasurements() {
  for (int batch = 0; batch < kBatchesPerSession && !measurements_.empty(); ++batch) {
    size_t taken = 0;
    const std::vector<Measurement> records = measurements_.peek(kMeasurementBatch, taken);
    if (!records.empty() && !isDelivered(server_.sendMeasurements(records))) return false;
    measurements_.pop(taken);
  }
  return true;
}

bool Controller::receiveCommands() {
  std::vector<WateringTask> commands;
  if (!isDelivered(server_.fetchCommands(commands))) return false;
  tasks_.insert(tasks_.end(), commands.begin(), commands.end());
  return true;
}

bool Controller::isDelivered(SendResult result) {
  if (result == SendResult::Accepted || result == SendResult::Rejected) {
    last_contact_ms_ = clock_.millis();
    is_key_rejected_ = false;
    return true;
  }
  if (result == SendResult::Unauthorized && !is_key_rejected_) log(Text::KeyRejected);
  if (result == SendResult::Failed) {
    log(Text::ServerUnavailable, server_.lastCode(), static_cast<int>(measurements_.size()));
  }
  is_key_rejected_ = result == SendResult::Unauthorized;
  return false;
}

// ---------------------------------------------------------------- state in flash memory

void Controller::loadState() {
  measurements_.open();
  reports_.open();
  if (const auto config = parseGardenConfig(readText(files_, kGardenFile))) {
    garden_ = *config;
    has_garden_ = true;
  }
  BudgetRecord saved{};
  if (files_.read(kBudgetFile, 0, &saved, sizeof(saved)) == sizeof(saved))
    budget_ = {saved.day, saved.used_l};
  is_emergency_stop_ = files_.size(kStopFile) > 0;
}

void Controller::updateBudget() { budget_.update(today(), clock_.millis()); }

void Controller::saveBudget() {
  const BudgetRecord record{budget_.day(), budget_.used()};
  files_.replace(kBudgetFile, &record, sizeof(record));
}

std::optional<int32_t> Controller::today() const {
  const uint32_t now = clock_.now();
  return now > 0 ? std::optional<int32_t>(clock_.toLocal(now).day) : std::nullopt;
}

}  // namespace bedwise
