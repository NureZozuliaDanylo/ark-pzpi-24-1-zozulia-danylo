// Queue in flash memory, settings and the setup page.
#include <unity.h>

#include "../fakes.h"
#include "persistent_queue.h"
#include "settings.h"
#include "setup_page.h"

using namespace bedwise;

using NumberQueue = PersistentQueue<uint32_t>;

void setUp() {}
void tearDown() {}

static NumberQueue openQueue(FileStore& files) {
  NumberQueue queue(files, "q", 4, 3);
  queue.open();
  return queue;
}

static void assertRecords(const std::vector<uint32_t>& expected, const NumberQueue& queue) {
  size_t taken = 0;
  const std::vector<uint32_t> actual = queue.peek(100, taken);
  TEST_ASSERT_EQUAL(expected.size(), actual.size());
  if (!expected.empty()) TEST_ASSERT_EQUAL_UINT32_ARRAY(expected.data(), actual.data(), expected.size());
}

static void test_checksum() { TEST_ASSERT_EQUAL_HEX32(0xCBF43926, checksum("123456789", 9)); }

static void test_queue_keeps_order_after_restart() {
  MemoryFiles files;
  {
    NumberQueue queue = openQueue(files);
    for (uint32_t value = 1; value <= 10; ++value) queue.push(value);
    queue.pop(6);
  }
  NumberQueue queue = openQueue(files);
  TEST_ASSERT_EQUAL(4, queue.size());
  assertRecords({7, 8, 9, 10}, queue);
  queue.pop(4);
  TEST_ASSERT_TRUE(queue.empty());
  queue.push(11);
  assertRecords({11}, openQueue(files));
}

static void test_full_queue_drops_oldest_segment() {
  MemoryFiles files;
  NumberQueue queue = openQueue(files);
  for (uint32_t value = 1; value <= 13; ++value) queue.push(value);
  assertRecords({5, 6, 7, 8, 9, 10, 11, 12, 13}, queue);
}

static void test_damaged_record_is_skipped() {
  MemoryFiles files;
  NumberQueue queue = openQueue(files);
  for (uint32_t value = 1; value <= 3; ++value) queue.push(value);
  files.files["q0"][8] ^= 1;  // the second record
  assertRecords({1, 3}, queue);
  size_t taken = 0;
  queue.peek(100, taken);
  TEST_ASSERT_EQUAL(3, taken);
}

static void test_incomplete_record_is_ignored() {
  MemoryFiles files;
  openQueue(files).push(1);
  files.files["q0"] += "abc";
  NumberQueue queue = openQueue(files);
  queue.push(2);
  assertRecords({1, 2}, queue);
}

static void test_settings_are_checked() {
  Settings settings;
  TEST_ASSERT_EQUAL(SettingError::UnknownKey, changeSetting(settings, "color", "red"));
  TEST_ASSERT_EQUAL(SettingError::NotNumber, changeSetting(settings, "zones", "two"));
  TEST_ASSERT_EQUAL(SettingError::OutOfRange, changeSetting(settings, "zones", "5"));
  TEST_ASSERT_EQUAL(SettingError::WrongValue, changeSetting(settings, "zones", "2.5"));
  TEST_ASSERT_EQUAL(SettingError::WrongValue, changeSetting(settings, "server_url", "ftp://example.com"));
  TEST_ASSERT_EQUAL(SettingError::WrongValue, changeSetting(settings, "tank_full", "0"));
  TEST_ASSERT_EQUAL(SettingError::WrongValue, changeSetting(settings, "language", "xx"));
  TEST_ASSERT_EQUAL(kMaxZones, settings.zones);
  TEST_ASSERT_EQUAL(SettingError::None, changeSetting(settings, "zones", "2"));
  TEST_ASSERT_EQUAL(2, settings.zones);
  TEST_ASSERT_EQUAL(SettingError::None, changeSetting(settings, "server_url", "https://example.com/"));
  TEST_ASSERT_EQUAL_STRING("https://example.com", settings.server_url.c_str());
}

static void test_settings_survive_restart() {
  MemoryFiles files;
  Settings settings;
  changeSetting(settings, "wifi_ssid", "Мій \"сад\"");
  changeSetting(settings, "dry2", "2950");
  changeSetting(settings, "ema_alpha", "0.25");
  saveSettings(files, settings);
  const Settings loaded = loadSettings(files);
  TEST_ASSERT_EQUAL_STRING("Мій \"сад\"", loaded.wifi_ssid.c_str());
  TEST_ASSERT_EQUAL_FLOAT(2950, loaded.soil[1].dry);
  TEST_ASSERT_EQUAL_FLOAT(0.25F, loaded.ema_alpha);
  writeText(files, "settings.json", "{damaged");
  TEST_ASSERT_EQUAL(kMaxZones, loadSettings(files).zones);
}

static void test_page_hides_secrets_and_escapes_values() {
  Settings settings;
  changeSetting(settings, "wifi_ssid", "<b>\"garden\"");
  changeSetting(settings, "wifi_password", "secret-password");
  const std::string page = renderSetupPage(settings, "", "");
  TEST_ASSERT_TRUE(page.find("secret-password") == std::string::npos);
  TEST_ASSERT_TRUE(page.find("&lt;b&gt;&quot;garden&quot;") != std::string::npos);
  TEST_ASSERT_TRUE(page.find("назва мережі Wi-Fi") != std::string::npos);
  settings.language = "en";
  TEST_ASSERT_TRUE(renderSetupPage(settings, "", "").find("Wi-Fi network name") != std::string::npos);
}

static void test_form_is_applied_completely_or_not_at_all() {
  Settings settings;
  changeSetting(settings, "wifi_password", "old-password");
  TEST_ASSERT_FALSE(applyForm(settings, {{"zones", "2"}, {"sync_s", "1"}}).empty());
  TEST_ASSERT_EQUAL(kMaxZones, settings.zones);
  TEST_ASSERT_TRUE(applyForm(settings, {{"zones", "2"}, {"wifi_password", ""}}).empty());
  TEST_ASSERT_EQUAL(2, settings.zones);
  TEST_ASSERT_EQUAL_STRING("old-password", settings.wifi_password.c_str());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_checksum);
  RUN_TEST(test_queue_keeps_order_after_restart);
  RUN_TEST(test_full_queue_drops_oldest_segment);
  RUN_TEST(test_damaged_record_is_skipped);
  RUN_TEST(test_incomplete_record_is_ignored);
  RUN_TEST(test_settings_are_checked);
  RUN_TEST(test_settings_survive_restart);
  RUN_TEST(test_page_hides_secrets_and_escapes_values);
  RUN_TEST(test_form_is_applied_completely_or_not_at_all);
  return UNITY_END();
}
