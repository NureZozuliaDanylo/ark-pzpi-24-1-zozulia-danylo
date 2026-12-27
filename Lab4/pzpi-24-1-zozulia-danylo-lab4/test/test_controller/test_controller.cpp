// Scenarios of the whole logic with simulated hardware and server.
#include <unity.h>

#include <memory>

#include "../fakes.h"
#include "controller.h"
#include "setup_console.h"

using namespace bedwise;

namespace {

constexpr uint32_t kStepMs = 1000;

// A device with two dry or wet beds; restart() keeps only the flash memory.
struct Device {
  Device() {
    Settings settings;
    settings.server_url = "https://example.com";
    settings.device_key = "0123456789abcdef";
    settings.language = "en";
    saveSettings(files, settings);
    restart();
  }

  void restart() {
    clock.ms = 1000;
    controller = std::make_unique<Controller>(clock, board, server, files, console);
    controller->begin();
  }

  void run(uint32_t seconds) {
    const uint32_t end_ms = clock.ms + seconds * 1000;
    while (clock.ms < end_ms) {
      controller->tick();
      clock.ms += kStepMs;
    }
  }

  void execute(const std::string& command) { SetupConsole(*controller, console).execute(command); }
  void setMoisture(int zone, float percent) {
    board.analog[zone] = static_cast<int>(rawFromMoisture(percent, {3000, 1200}));
  }

  FakeClock clock;
  FakeBoard board;
  FakeServer server;
  MemoryFiles files;
  FakeConsole console;
  std::unique_ptr<Controller> controller;
};

constexpr const char* kCommand =
    R"([{"id":7,"bed_id":11,"volume_l":2,"pulse_count":2,"pulse_s":10,"pause_s":5,"status":"sent"}])";

}  // namespace

void setUp() {}
void tearDown() {}

static void test_measurements_are_sent_in_server_units() {
  Device device;
  device.run(2);
  const std::string body = device.server.lastBody("/iot/measurements");
  TEST_ASSERT_TRUE(body.find(R"("channel":0,"measured_at":"2026-12-20T12:00:02Z","raw_value":2100)") !=
                   std::string::npos);
  TEST_ASSERT_TRUE(body.find(R"("channel":4,"measured_at":"2026-12-20T12:00:02Z","raw_value":200)") !=
                   std::string::npos);
  TEST_ASSERT_TRUE(body.find(R"("channel":2)") == std::string::npos);
  TEST_ASSERT_EQUAL(DeviceState::Connected, device.board.shown);
}

static void test_command_is_performed_in_pulses() {
  Device device;
  device.server.commands = kCommand;
  device.run(30);
  TEST_ASSERT_EQUAL(0, device.board.pumped_zone);
  TEST_ASSERT_EQUAL(2, device.board.pump_limits.size());
  TEST_ASSERT_EQUAL_UINT32(10000, device.board.pump_limits[0]);
  TEST_ASSERT_FALSE(device.board.is_pumping);
  const std::string report = device.server.lastBody("/iot/commands/7/ack");
  TEST_ASSERT_TRUE(report.find(R"("success":true)") != std::string::npos);
  TEST_ASSERT_TRUE(report.find(R"("duration_s":20,"volume_l":2,)") != std::string::npos);
}

static void test_dangerous_command_is_refused() {
  Device device;
  device.setMoisture(0, 70);
  device.server.commands = kCommand;
  device.run(5);
  TEST_ASSERT_TRUE(device.board.pump_limits.empty());
  const std::string report = device.server.lastBody("/iot/commands/7/ack");
  TEST_ASSERT_TRUE(report.find(R"("success":false,"reject_reason":"bed_is_wet")") != std::string::npos);
}

static void test_empty_tank_interrupts_watering() {
  Device device;
  device.server.commands = kCommand;
  device.run(5);
  TEST_ASSERT_TRUE(device.board.is_pumping);
  device.board.analog[kTankChannel] = 100;  // about 5 liters, less than the reserve
  device.run(3);
  TEST_ASSERT_FALSE(device.board.is_pumping);
  TEST_ASSERT_TRUE(device.console.contains("interrupted (tank_low)"));
  TEST_ASSERT_TRUE(device.server.lastBody("/iot/commands/7/ack").find(R"("success":true)") !=
                   std::string::npos);
  TEST_ASSERT_EQUAL(DeviceState::TankEmpty, device.board.shown);
}

static void test_emergency_stop_survives_restart() {
  Device device;
  device.server.commands = kCommand;
  device.run(5);
  device.controller->setEmergencyStop(true);
  TEST_ASSERT_FALSE(device.board.is_pumping);
  TEST_ASSERT_EQUAL(DeviceState::Stopped, device.board.shown);
  device.restart();
  device.server.commands = kCommand;
  device.run(5);
  TEST_ASSERT_FALSE(device.board.is_pumping);
  TEST_ASSERT_TRUE(device.server.lastBody("/iot/commands/7/ack").find("emergency_stop") != std::string::npos);
  device.execute("start");
  TEST_ASSERT_EQUAL(DeviceState::Connected, device.board.shown);
}

static void test_interrupted_watering_is_reported_after_restart() {
  Device device;
  device.server.commands = kCommand;
  device.run(5);
  device.restart();
  device.run(2);
  TEST_ASSERT_TRUE(device.console.contains("interrupted by a restart, 1.00 l"));
  TEST_ASSERT_TRUE(device.server.lastBody("/iot/commands/7/ack").find(R"("volume_l":1,)") !=
                   std::string::npos);
}

static void test_measurements_wait_for_the_server() {
  Device device;
  device.run(2);
  device.server.is_online = false;
  device.run(3 * 3600);
  const int sent = device.server.count("/iot/measurements");
  device.restart();  // the queue is in flash memory
  device.server.is_online = true;
  device.run(10);
  TEST_ASSERT_TRUE(device.server.count("/iot/measurements") > sent);
  TEST_ASSERT_TRUE(device.server.lastBody("/iot/measurements").find(R"("channel":0)") != std::string::npos);
  TEST_ASSERT_TRUE(device.controller->describe().find("measurements 0, reports 0") != std::string::npos);
}

static void test_autonomous_watering_learns_the_dose() {
  Device device;
  device.run(2);
  device.server.is_online = false;
  device.run(29 * 60);
  device.setMoisture(0, 20);
  device.run(60);  // less than 30 minutes without the server
  TEST_ASSERT_TRUE(device.board.pump_limits.empty());
  device.run(60);
  TEST_ASSERT_TRUE(device.console.contains("Autonomous mode is on"));
  TEST_ASSERT_TRUE(device.board.pump_limits.empty());  // the smoothed value is still above the minimum
  device.run(16 * 60);
  TEST_ASSERT_TRUE(device.console.contains("Autonomous watering: zone 1, 2.00 l"));
  device.setMoisture(0, 28);  // 2 liters raised the moisture by 8 %
  device.run(50 * 60);
  TEST_ASSERT_TRUE(device.console.contains("soil response is 0.250 l/%"));
  TEST_ASSERT_TRUE(device.console.contains("Autonomous watering: zone 1, 8.00 l"));  // 32 % * 0.25
  device.server.is_online = true;
  device.run(120);
  TEST_ASSERT_TRUE(device.server.count("/iot/watering-events") >= 1);
  TEST_ASSERT_TRUE(device.server.requests.back().path != "");
  TEST_ASSERT_TRUE(device.console.contains("autonomous mode is off"));
}

static void test_two_portions_are_evaluated_together() {
  Device device;
  device.execute("set trial_dose_l 4");
  device.setMoisture(0, 30);
  device.server.commands = kCommand;
  device.run(60);
  device.setMoisture(0, 35);  // a part of the first 2 liters
  device.server.commands = kCommand;
  device.run(90);
  device.setMoisture(0, 50);
  device.run(31 * 60);
  TEST_ASSERT_TRUE(device.console.contains("rose by 20.0 %, soil response is 0.200 l/%"));
}

static void test_small_portion_gives_no_conclusion() {
  Device device;
  device.execute("set trial_dose_l 10");
  device.server.commands = kCommand;
  device.run(40 * 60);
  TEST_ASSERT_FALSE(device.console.contains("soil response"));
  TEST_ASSERT_FALSE(device.console.contains("does not rise"));
}

static void test_zone_is_suspended_without_effect() {
  Device device;
  device.setMoisture(1, 10);
  device.run(2);
  device.server.is_online = false;
  device.run(4 * 3600);
  TEST_ASSERT_TRUE(device.console.contains("Zone 2: the moisture did not rise after watering"));
  TEST_ASSERT_TRUE(device.console.contains("Zone 2: the moisture does not rise"));
  TEST_ASSERT_FALSE(device.console.contains("soil response"));  // no coefficient is learned from a failure
  const size_t pulses = device.board.pump_limits.size();
  TEST_ASSERT_EQUAL(4, pulses);  // two waterings of two pulses
  device.run(4 * 3600);
  TEST_ASSERT_EQUAL(pulses, device.board.pump_limits.size());
  device.execute("resume 2");
  device.run(20 * 60);
  TEST_ASSERT_TRUE(device.board.pump_limits.size() > pulses);
}

static void test_daily_limit_is_never_exceeded() {
  Device device;
  device.execute("set trial_dose_l 30");
  device.setMoisture(0, 10);
  device.setMoisture(1, 20);
  device.run(2);
  device.server.is_online = false;
  device.run(90 * 60);
  // 40 liters are shared as 50 : 40 between the beds.
  TEST_ASSERT_TRUE(device.console.contains("zone 1, 22.22 l"));
  TEST_ASSERT_TRUE(device.console.contains("zone 2, 17.78 l"));
  TEST_ASSERT_TRUE(device.controller->describe().find("Used today: 40.00 of 40.0 l") != std::string::npos);
}

static void test_rejected_key_is_an_error() {
  Device device;
  device.server.codes["/iot/config"] = 401;
  device.run(2);
  TEST_ASSERT_EQUAL(DeviceState::Error, device.board.shown);
  TEST_ASSERT_TRUE(device.console.contains("rejected the device key"));
}

static void test_completed_command_does_not_block_the_queue() {
  Device device;
  device.server.codes["/iot/commands/7/ack"] = 409;
  device.server.commands = kCommand;
  device.run(60);
  TEST_ASSERT_TRUE(device.controller->describe().find("reports 0") != std::string::npos);
}

static void test_local_calibration_is_converted_to_the_server_scale() {
  Device device;
  device.run(2);
  device.board.analog[0] = 2800;
  device.execute("dry 1");
  device.board.analog[0] = 1000;
  device.execute("wet 1");
  device.board.analog[0] = 1900;  // 50 % on the local scale, 2100 on the scale of the server
  device.execute("measure");
  device.execute("sync");
  device.run(2);
  TEST_ASSERT_TRUE(device.server.lastBody("/iot/measurements").find(R"("raw_value":2100)") !=
                   std::string::npos);
}

static void test_calibration_restarts_smoothing() {
  Device device;
  device.run(2);
  device.execute("set dry1 4000");
  device.execute("set wet1 2000");
  device.board.analog[0] = 2400;
  device.execute("measure");
  device.run(1);
  TEST_ASSERT_EQUAL_FLOAT(80, *device.controller->sensors().smoothedMoisture(0));  // not mixed with 50 %
}

static void test_pump_calibration() {
  Device device;
  device.run(2);
  device.execute("pump run 30");
  TEST_ASSERT_TRUE(device.board.is_pumping);
  device.run(31);
  TEST_ASSERT_FALSE(device.board.is_pumping);
  device.execute("pump 2.9");
  TEST_ASSERT_EQUAL_FLOAT(5.8F, device.controller->settings().flow_lpm);
}

static void test_sensor_fault_is_shown() {
  Device device;
  device.board.analog[1] = 4095;
  device.run(2);
  TEST_ASSERT_EQUAL(DeviceState::Error, device.board.shown);
  TEST_ASSERT_TRUE(device.server.lastBody("/iot/measurements").find(R"("channel":1)") == std::string::npos);
}

static void test_factory_reset_erases_everything() {
  Device device;
  device.run(2);
  device.execute("factory-reset");
  TEST_ASSERT_TRUE(device.files.files.empty());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_measurements_are_sent_in_server_units);
  RUN_TEST(test_command_is_performed_in_pulses);
  RUN_TEST(test_dangerous_command_is_refused);
  RUN_TEST(test_empty_tank_interrupts_watering);
  RUN_TEST(test_emergency_stop_survives_restart);
  RUN_TEST(test_interrupted_watering_is_reported_after_restart);
  RUN_TEST(test_measurements_wait_for_the_server);
  RUN_TEST(test_autonomous_watering_learns_the_dose);
  RUN_TEST(test_two_portions_are_evaluated_together);
  RUN_TEST(test_small_portion_gives_no_conclusion);
  RUN_TEST(test_zone_is_suspended_without_effect);
  RUN_TEST(test_daily_limit_is_never_exceeded);
  RUN_TEST(test_rejected_key_is_an_error);
  RUN_TEST(test_completed_command_does_not_block_the_queue);
  RUN_TEST(test_local_calibration_is_converted_to_the_server_scale);
  RUN_TEST(test_calibration_restarts_smoothing);
  RUN_TEST(test_pump_calibration);
  RUN_TEST(test_sensor_fault_is_shown);
  RUN_TEST(test_factory_reset_erases_everything);
  return UNITY_END();
}
