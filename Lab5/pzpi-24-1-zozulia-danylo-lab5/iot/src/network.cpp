#include "network.h"

#include <WiFi.h>
#include <sys/time.h>

#include <ctime>

#include "domain.h"
#include "root_certificate.h"

namespace bedwise {
namespace {

constexpr int kConnectTimeoutMs = 5000;
constexpr int kAnswerTimeoutMs = 5000;
constexpr const char* kApiPrefix = "/api/v1";
// An earlier time means that the clock has not been set after the power was switched on.
constexpr time_t kEarliestTime = 1767225600;  // 2026-01-01

}  // namespace

void SystemClock::beginSync(const std::string& timezone) {
  configTzTime(timezone.c_str(), "pool.ntp.org", "time.google.com");
}

uint32_t SystemClock::millis() const { return ::millis(); }

uint32_t SystemClock::now() const {
  const time_t current = time(nullptr);
  return current >= kEarliestTime ? static_cast<uint32_t>(current) : 0;
}

void SystemClock::setNow(uint32_t unix_time) {
  timeval value = {};
  value.tv_sec = unix_time;
  settimeofday(&value, nullptr);
}

LocalTime SystemClock::toLocal(uint32_t unix_time) const {
  const time_t moment = unix_time;
  tm local = {};
  localtime_r(&moment, &local);
  return {local.tm_year * 366 + local.tm_yday, local.tm_hour};
}

void Network::configure(const Settings& settings) {
  base_url_ = settings.server_url + kApiPrefix;
  device_key_ = settings.device_key;
  secure_client_.setCACert(kRootCertificates);
  http_.setReuse(true);  // one TLS session for all requests of an exchange
  http_.setConnectTimeout(kConnectTimeoutMs);
  http_.setTimeout(kAnswerTimeoutMs);
  if (settings.wifi_ssid == ssid_ && settings.wifi_password == password_) return;
  ssid_ = settings.wifi_ssid;
  password_ = settings.wifi_password;
  WiFi.setAutoReconnect(true);
  WiFi.begin(ssid_.c_str(), password_.empty() ? nullptr : password_.c_str());
}

bool Network::isConnected() const { return WiFi.status() == WL_CONNECTED; }

HttpResponse Network::request(const char* method, const std::string& path, const std::string& body) {
  if (!isConnected()) return {};
  const std::string url = base_url_ + path;
  const bool is_secure = url.rfind("https://", 0) == 0;
  WiFiClient& client = is_secure ? secure_client_ : plain_client_;
  if (!http_.begin(client, url.c_str())) return {};
  http_.addHeader("X-Device-Key", device_key_.c_str());
  http_.addHeader("Content-Type", "application/json");
  const int code =
      http_.sendRequest(method, reinterpret_cast<uint8_t*>(const_cast<char*>(body.data())), body.size());
  HttpResponse response;
  if (code > 0) {
    response.code = code;
    response.body = http_.getString().c_str();
  }
  http_.end();
  return response;
}

}  // namespace bedwise
