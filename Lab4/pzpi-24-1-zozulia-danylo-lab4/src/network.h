// Wi-Fi, time synchronization and requests to the server.
#pragma once

#include <HTTPClient.h>
#include <WiFiClientSecure.h>

#include "hardware.h"
#include "settings.h"

namespace bedwise {

class SystemClock : public Clock {
 public:
  // Starts synchronization by NTP; `timezone` is a POSIX string.
  static void beginSync(const std::string& timezone);

  uint32_t millis() const override;
  uint32_t now() const override;
  void setNow(uint32_t unix_time) override;
  LocalTime toLocal(uint32_t unix_time) const override;
};

class Network : public HttpTransport {
 public:
  // Connects in the background; the Wi-Fi driver restores a lost connection itself.
  void configure(const Settings& settings);
  bool isConnected() const;

  HttpResponse request(const char* method, const std::string& path, const std::string& body) override;

 private:
  std::string base_url_;
  std::string device_key_;
  std::string ssid_;
  std::string password_;
  WiFiClient plain_client_;
  WiFiClientSecure secure_client_;
  HTTPClient http_;
};

}  // namespace bedwise
