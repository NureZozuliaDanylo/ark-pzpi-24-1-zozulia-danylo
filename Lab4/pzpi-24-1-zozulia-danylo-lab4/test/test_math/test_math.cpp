// Mathematical processing: filters, conversions, doses, safety rules, time.
#include <unity.h>

#include "autonomy.h"
#include "conversion.h"
#include "dosing.h"
#include "indicator.h"
#include "pump_sequence.h"
#include "safety.h"
#include "signal_filter.h"
#include "time_format.h"

using namespace bedwise;

void setUp() {}
void tearDown() {}

static const SoilCalibration kCalibration{3000, 1200};

static void test_median_removes_outliers() {
  TEST_ASSERT_EQUAL_FLOAT(2101, median({2100, 4095, 2101, 0, 2102}));
  TEST_ASSERT_EQUAL_FLOAT(15, median({30, 10, 20, 0}));
}

static void test_exponential_filter_smooths_values() {
  ExponentialFilter filter;
  TEST_ASSERT_EQUAL_FLOAT(50, filter.update(50, 0.4F));
  TEST_ASSERT_EQUAL_FLOAT(46, filter.update(40, 0.4F));
  filter.reset();
  TEST_ASSERT_EQUAL_FLOAT(10, filter.update(10, 0.4F));
}

static void test_moisture_uses_calibration_and_limits() {
  TEST_ASSERT_EQUAL_FLOAT(50, moisturePercent(2100, kCalibration));
  TEST_ASSERT_EQUAL_FLOAT(0, moisturePercent(3100, kCalibration));
  TEST_ASSERT_EQUAL_FLOAT(100, moisturePercent(1000, kCalibration));
  TEST_ASSERT_EQUAL_FLOAT(2100, rawFromMoisture(50, kCalibration));
}

static void test_broken_sensor_is_detected() {
  TEST_ASSERT_TRUE(isPlausible(3300, 3000, 1200));
  TEST_ASSERT_FALSE(isPlausible(4095, 3000, 1200));
  TEST_ASSERT_FALSE(isPlausible(0, 3000, 1200));
}

static void test_tank_volume_and_light() {
  TEST_ASSERT_EQUAL_FLOAT(100, tankVolume(2047.5F, {0, 4095, 200}));
  TEST_ASSERT_EQUAL_FLOAT(0, tankVolume(100, {400, 3600, 200}));
  // R = 50 kOhm at 10 lux: ratio 50 / 60 of the supply voltage.
  TEST_ASSERT_FLOAT_WITHIN(0.1F, 10, illuminance(4095.0F * 50 / 60));
  TEST_ASSERT_TRUE(illuminance(0) > illuminance(1000));
}

static void test_pulse_plan() {
  TEST_ASSERT_EQUAL_FLOAT(60, pumpSeconds(1.5F, 1.5F));
  const PulsePlan plan = makePulsePlan(6, 6, 3, 20, 300);
  TEST_ASSERT_EQUAL(3, plan.count);
  TEST_ASSERT_EQUAL_UINT32(20000, plan.pulse_ms);
  TEST_ASSERT_EQUAL_UINT32(20000, plan.pause_ms);
  // 10 minutes of work are divided so that the pump never runs longer than 4 minutes.
  const PulsePlan limited = makePulsePlan(10, 1, 1, 0, 240);
  TEST_ASSERT_EQUAL(3, limited.count);
  TEST_ASSERT_EQUAL_UINT32(200000, limited.pulse_ms);
  TEST_ASSERT_EQUAL_UINT32(60000, limited.pause_ms);
}

static void test_water_is_shared_by_deficit() {
  TEST_ASSERT_EQUAL_FLOAT(4, shareOfWater(4, 10, 20, 50, 12));
  TEST_ASSERT_EQUAL_FLOAT(2, shareOfWater(4, 10, 20, 50, 5));
  TEST_ASSERT_EQUAL_FLOAT(0, shareOfWater(4, 10, 20, 50, -3));
}

static void test_soil_response_is_learned() {
  SoilResponse response;
  TEST_ASSERT_EQUAL_FLOAT(2, response.dose(30, 2));
  TEST_ASSERT_TRUE(response.learn(2, 10));  // 0.2 l per percent
  TEST_ASSERT_EQUAL_FLOAT(6, response.dose(30, 2));
  TEST_ASSERT_TRUE(response.learn(6, 15));  // 0.4 l per percent, the average is 0.3
  TEST_ASSERT_EQUAL_FLOAT(0.3F, response.litersPerPercent());
  TEST_ASSERT_FALSE(response.learn(6, 0.5F));
  TEST_ASSERT_EQUAL_FLOAT(0.3F, response.litersPerPercent());
}

static void test_pump_sequence() {
  PumpSequence sequence;
  sequence.start({2, 1000, 500}, 0);
  TEST_ASSERT_FALSE(sequence.update(999));
  TEST_ASSERT_TRUE(sequence.update(1300));  // the program is late, but the pulse was stopped by the timer
  TEST_ASSERT_EQUAL(PumpSequence::Phase::Pause, sequence.phase());
  TEST_ASSERT_EQUAL_UINT32(1000, sequence.deliveredMs(1600));
  TEST_ASSERT_TRUE(sequence.update(1800));
  TEST_ASSERT_EQUAL(2, sequence.pulseNumber());
  TEST_ASSERT_EQUAL_UINT32(1400, sequence.deliveredMs(2200));
  TEST_ASSERT_TRUE(sequence.update(2800));
  TEST_ASSERT_EQUAL(PumpSequence::Phase::Idle, sequence.phase());
  TEST_ASSERT_EQUAL_UINT32(2000, sequence.deliveredMs(9000));
}

static void test_safety_rules() {
  SafetyInput input;
  input.volume_l = 5;
  input.max_single_volume_l = 50;
  input.moisture = 25;
  input.moisture_max = 60;
  input.has_tank_sensor = true;
  input.tank_l = 100;
  input.reserve_l = 10;
  input.daily_remainder_l = 20;
  TEST_ASSERT_EQUAL(Refusal::None, checkSafety(input));

  const auto refusal = [&input](auto change) {
    SafetyInput changed = input;
    change(changed);
    return checkSafety(changed);
  };
  TEST_ASSERT_EQUAL(Refusal::EmergencyStop, refusal([](SafetyInput& item) { item.emergency_stop = true; }));
  TEST_ASSERT_EQUAL(Refusal::VolumeTooBig, refusal([](SafetyInput& item) { item.volume_l = 51; }));
  TEST_ASSERT_EQUAL(Refusal::BedIsWet, refusal([](SafetyInput& item) { item.moisture = 60; }));
  TEST_ASSERT_EQUAL(Refusal::TankUnknown, refusal([](SafetyInput& item) { item.tank_l.reset(); }));
  TEST_ASSERT_EQUAL(Refusal::TankLow, refusal([](SafetyInput& item) { item.tank_l = 14; }));
  TEST_ASSERT_EQUAL(Refusal::DailyLimit, refusal([](SafetyInput& item) { item.daily_remainder_l = 4; }));
}

static void test_daily_budget() {
  DailyBudget budget;
  budget.update(std::nullopt, 0);
  budget.spend(3);
  budget.update(100, 1000);  // the time is synchronized, the spent water is not forgotten
  TEST_ASSERT_EQUAL_FLOAT(7, budget.remainder(10));
  budget.update(101, 2000);
  TEST_ASSERT_EQUAL_FLOAT(10, budget.remainder(10));

  DailyBudget restored(0, 8);
  restored.update(std::nullopt, 5000);
  TEST_ASSERT_EQUAL_FLOAT(2, restored.remainder(10));
  restored.update(std::nullopt, 24 * kMsPerHour);
  TEST_ASSERT_EQUAL_FLOAT(10, restored.remainder(10));
}

static void test_watering_hours() {
  TEST_ASSERT_TRUE(isHourAllowed(15, 0, 0));
  TEST_ASSERT_TRUE(isHourAllowed(6, 5, 9));
  TEST_ASSERT_FALSE(isHourAllowed(9, 5, 9));
  TEST_ASSERT_TRUE(isHourAllowed(23, 20, 8));
  TEST_ASSERT_TRUE(isHourAllowed(7, 20, 8));
  TEST_ASSERT_FALSE(isHourAllowed(12, 20, 8));
}

static void test_time_format() {
  TEST_ASSERT_EQUAL_STRING("2026-12-20T12:00:00Z", formatTime(1797768000).c_str());
  TEST_ASSERT_EQUAL_STRING("2028-02-29T23:59:59Z", formatTime(1835481599).c_str());
  TEST_ASSERT_EQUAL_UINT32(1797768000, parseTime("2026-12-20T12:00:00.123456Z"));
  TEST_ASSERT_EQUAL_UINT32(1835481599, parseTime("2028-02-29T23:59:59Z"));
  TEST_ASSERT_EQUAL_UINT32(0, parseTime("yesterday"));
}

static void test_indicator_priority() {
  StateFlags flags{};
  TEST_ASSERT_EQUAL(DeviceState::Connecting, selectState(flags));
  flags.connected = true;
  TEST_ASSERT_EQUAL(DeviceState::Connected, selectState(flags));
  flags.fault = flags.tank_empty = true;
  TEST_ASSERT_EQUAL(DeviceState::TankEmpty, selectState(flags));
  flags.watering = true;
  TEST_ASSERT_EQUAL(DeviceState::Watering, selectState(flags));
  flags.emergency_stop = true;
  TEST_ASSERT_EQUAL(DeviceState::Stopped, selectState(flags));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_median_removes_outliers);
  RUN_TEST(test_exponential_filter_smooths_values);
  RUN_TEST(test_moisture_uses_calibration_and_limits);
  RUN_TEST(test_broken_sensor_is_detected);
  RUN_TEST(test_tank_volume_and_light);
  RUN_TEST(test_pulse_plan);
  RUN_TEST(test_water_is_shared_by_deficit);
  RUN_TEST(test_soil_response_is_learned);
  RUN_TEST(test_pump_sequence);
  RUN_TEST(test_safety_rules);
  RUN_TEST(test_daily_budget);
  RUN_TEST(test_watering_hours);
  RUN_TEST(test_time_format);
  RUN_TEST(test_indicator_priority);
  return UNITY_END();
}
