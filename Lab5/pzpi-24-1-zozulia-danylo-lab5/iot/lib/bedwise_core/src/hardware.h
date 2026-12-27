// Interfaces between the logic and the platform. The firmware implements them with the ESP32
// peripherals, the simulator and the tests with ordinary objects of the computer.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "indicator.h"

namespace bedwise {

struct LocalTime {
  int32_t day;  // number of the local day, only its change matters
  int hour;
};

class Clock {
 public:
  virtual ~Clock() = default;
  virtual uint32_t millis() const = 0;
  // Unix time in seconds (UTC) or 0 until the time is synchronized.
  virtual uint32_t now() const = 0;
  virtual void setNow(uint32_t unix_time) = 0;
  virtual LocalTime toLocal(uint32_t unix_time) const = 0;
};

class Board {
 public:
  virtual ~Board() = default;
  virtual int readAnalog(int channel) = 0;
  // Opens the valve of the zone and starts the pump. The board itself switches the pump off after
  // limit_ms, even if the main program hangs.
  virtual void startPump(int zone, uint32_t limit_ms) = 0;
  virtual void stopPump() = 0;
  virtual void showState(DeviceState state) = 0;
};

struct HttpResponse {
  int code = 0;  // 0: there is no connection with the server
  std::string body;
};

class HttpTransport {
 public:
  virtual ~HttpTransport() = default;
  virtual HttpResponse request(const char* method, const std::string& path, const std::string& body) = 0;
};

// Files in flash memory.
class FileStore {
 public:
  virtual ~FileStore() = default;
  virtual bool append(const std::string& name, const void* data, size_t size) = 0;
  // Replaces the whole file; after a power failure either the old or the new content remains.
  virtual bool replace(const std::string& name, const void* data, size_t size) = 0;
  virtual size_t read(const std::string& name, size_t offset, void* data, size_t size) const = 0;
  virtual size_t size(const std::string& name) const = 0;
  virtual void remove(const std::string& name) = 0;
  virtual std::vector<std::string> list() const = 0;
};

std::string readText(const FileStore& files, const std::string& name);
bool writeText(FileStore& files, const std::string& name, const std::string& text);

class Console {
 public:
  virtual ~Console() = default;
  virtual void print(const std::string& line) = 0;
};

}  // namespace bedwise
