// Main logic of the device: measurements, data exchange, execution of commands, autonomous mode.
#pragma once

#include <array>
#include <deque>
#include <optional>
#include <string>

#include "autonomy.h"
#include "garden_config.h"
#include "hardware.h"
#include "persistent_queue.h"
#include "safety.h"
#include "sensors.h"
#include "server_client.h"
#include "settings.h"
#include "texts.h"
#include "watering.h"

namespace bedwise {

class Controller {
 public:
  Controller(Clock& clock, Board& board, HttpTransport& transport, FileStore& files, Console& console);

  void begin();
  // One step of the main loop; never waits except for the answer of the server.
  void tick();

  // Actions of the user.
  void setEmergencyStop(bool is_on);
  void setSetupMode(bool is_on) { is_setup_mode_ = is_on; }
  void requestMeasurement() { next_measurement_ms_ = clock_.millis(); }
  void requestSync();
  void applySettings(const Settings& settings);
  bool runPump(int seconds);
  // Calculates the flow rate from the volume measured by the user after runPump().
  bool calibratePump(float volume_l);
  void resumeZone(int zone);
  // Erases settings, keys and data; the device has to be restarted after that.
  void factoryReset();

  const Settings& settings() const { return settings_; }
  // True once after the settings have been changed.
  bool takeSettingsChange();
  const SensorUnit& sensors() const { return sensors_; }
  DeviceState state() const;
  std::string describe() const;  // several lines of text for the user
  template <typename... Values>
  void log(Text text, Values... values) {
    console_.print(format(translate(text, settings_.languageCode()), values...));
  }

 private:
  // Watering.
  void updateWatering();
  void startNextTask();
  void finishWatering(const WateringReport& report);
  void refuse(const WateringTask& task, Refusal refusal);
  Refusal checkTask(const WateringTask& task, std::optional<float> moisture) const;
  void checkTankDuringWatering();
  void updateAutonomousMode();
  void planAutonomousWatering();
  float availableWater() const;
  float flowRate() const { return settings_.flow_lpm > 0 ? settings_.flow_lpm : garden_.flow_lpm; }

  // Measurements and exchange with the server.
  void measure();
  void reportFaults();
  uint32_t measureIntervalMs() const;
  void synchronize();
  bool exchangeData();
  bool updateConfig();
  bool sendReports();
  bool sendMeasurements();
  bool receiveCommands();
  bool isDelivered(SendResult result);

  std::string describeZone(int zone) const;
  void loadState();
  void updateBudget();
  void saveBudget();
  std::optional<int32_t> today() const;

  Clock& clock_;
  Board& board_;
  FileStore& files_;
  Console& console_;
  ServerClient server_;

  Settings settings_;
  GardenConfig garden_;
  bool has_garden_ = false;
  SensorUnit sensors_;
  WateringUnit watering_;
  AutonomousPlanner planner_;
  DailyBudget budget_;
  std::deque<WateringTask> tasks_;
  std::optional<float> moisture_before_;

  PersistentQueue<Measurement> measurements_;
  PersistentQueue<WateringReport> reports_;

  uint32_t next_measurement_ms_ = 0;
  uint32_t next_sync_ms_ = 0;
  uint32_t next_config_ms_ = 0;
  uint32_t next_tank_check_ms_ = 0;
  uint32_t last_contact_ms_ = 0;
  std::array<bool, kChannelCount> reported_faults_ = {};
  bool has_new_data_ = false;  // measurements that autonomous planning has not seen yet
  bool is_connected_ = false;
  bool is_key_rejected_ = false;
  bool is_autonomous_ = false;
  bool is_emergency_stop_ = false;
  bool is_setup_mode_ = false;
  bool is_settings_changed_ = false;
};

}  // namespace bedwise
