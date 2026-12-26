// Replacements of the hardware for tests: a controllable clock, sensors, server and flash memory.
#pragma once

#include <algorithm>
#include <array>
#include <cstring>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "domain.h"
#include "hardware.h"

namespace bedwise {

constexpr uint32_t kNoon = 1797768000;  // 2026-12-20T12:00:00Z

class FakeClock : public Clock {
 public:
  uint32_t millis() const override { return ms; }
  uint32_t now() const override { return is_synchronized ? kNoon + offset_s + ms / 1000 : 0; }
  void setNow(uint32_t unix_time) override {
    is_synchronized = true;
    offset_s = unix_time - kNoon - ms / 1000;
  }
  LocalTime toLocal(uint32_t unix_time) const override {
    return {static_cast<int32_t>(unix_time / kSecondsPerDay),
            static_cast<int>(unix_time % kSecondsPerDay / kSecondsPerHour)};
  }

  uint32_t ms = 1000;
  uint32_t offset_s = 0;
  bool is_synchronized = true;
};

class FakeBoard : public Board {
 public:
  int readAnalog(int channel) override { return analog[channel]; }
  void startPump(int zone, uint32_t limit_ms) override {
    is_pumping = true;
    pumped_zone = zone;
    pump_limits.push_back(limit_ms);
  }
  void stopPump() override { is_pumping = false; }
  void showState(DeviceState state) override { shown = state; }

  std::array<int, kChannelCount> analog = {2100, 2100, 2100, 2100, 4095, 2048};
  bool is_pumping = false;
  int pumped_zone = -1;
  std::vector<uint32_t> pump_limits;
  DeviceState shown = DeviceState::Connecting;
};

class FakeServer : public HttpTransport {
 public:
  struct Request {
    std::string method;
    std::string path;
    std::string body;
  };

  HttpResponse request(const char* method, const std::string& path, const std::string& body) override {
    if (!is_online) return {};
    requests.push_back({method, path, body});
    const auto special = codes.find(path);
    if (special != codes.end()) return {special->second, ""};
    if (path == "/iot/config") return {200, config};
    if (path == "/iot/commands") return {200, std::exchange(commands, "[]")};
    return {201, "{}"};
  }

  int count(const std::string& path) const {
    return static_cast<int>(std::count_if(requests.begin(), requests.end(),
                                          [&path](const Request& request) { return request.path == path; }));
  }
  std::string lastBody(const std::string& path) const {
    const auto found = std::find_if(requests.rbegin(), requests.rend(),
                                    [&path](const Request& request) { return request.path == path; });
    return found != requests.rend() ? found->body : "";
  }

  bool is_online = true;
  std::map<std::string, int> codes;  // answers with an error
  std::string config =
      R"({"device_id":1,"measure_interval_s":900,"pump_flow_lpm":6,"daily_limit_l":40,"reserve_l":10,
          "server_time":"2026-12-20T12:00:00.123456Z","sensors":[
          {"sensor_id":1,"type":"soil_moisture","channel":0,"bed_id":11,"calib_dry":3000,"calib_wet":1200,
           "moisture_min":30,"moisture_max":60},
          {"sensor_id":2,"type":"soil_moisture","channel":1,"bed_id":12,"calib_dry":3000,"calib_wet":1200,
           "moisture_min":30,"moisture_max":60},
          {"sensor_id":5,"type":"water_level","channel":4,"bed_id":null},
          {"sensor_id":6,"type":"light","channel":5,"bed_id":null}]})";
  std::string commands = "[]";
  std::vector<Request> requests;
};

class MemoryFiles : public FileStore {
 public:
  bool append(const std::string& name, const void* data, size_t size) override {
    files[name].append(static_cast<const char*>(data), size);
    return true;
  }
  bool replace(const std::string& name, const void* data, size_t size) override {
    files[name].assign(static_cast<const char*>(data), size);
    return true;
  }
  size_t read(const std::string& name, size_t offset, void* data, size_t size) const override {
    const auto found = files.find(name);
    if (found == files.end() || offset >= found->second.size()) return 0;
    const size_t count = std::min(size, found->second.size() - offset);
    std::memcpy(data, found->second.data() + offset, count);
    return count;
  }
  size_t size(const std::string& name) const override {
    const auto found = files.find(name);
    return found != files.end() ? found->second.size() : 0;
  }
  void remove(const std::string& name) override { files.erase(name); }
  std::vector<std::string> list() const override {
    std::vector<std::string> names;
    for (const auto& file : files) names.push_back(file.first);
    return names;
  }

  std::map<std::string, std::string> files;
};

class FakeConsole : public Console {
 public:
  void print(const std::string& line) override { text += line + "\n"; }
  bool contains(const std::string& fragment) const { return text.find(fragment) != std::string::npos; }

  std::string text;
};

}  // namespace bedwise
