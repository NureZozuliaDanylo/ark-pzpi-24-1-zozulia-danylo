// Protocol of data exchange with the server (REST API, JSON).
#pragma once

#include <optional>
#include <string>
#include <vector>

#include "hardware.h"
#include "watering.h"

namespace bedwise {

// One measurement in the queue.
struct Measurement {
  uint32_t measured_at;
  float value;
  int32_t channel;
};

enum class SendResult : uint8_t {
  Accepted,
  Rejected,     // the server will never accept this record, there is no sense in sending it again
  Failed,       // no connection or a temporary error of the server
  Unauthorized  // the device key is wrong or has been revoked
};

class ServerClient {
 public:
  explicit ServerClient(HttpTransport& transport) : transport_(transport) {}

  // Garden settings as text; it is saved in flash memory without changes.
  SendResult fetchConfig(std::string& json);
  SendResult sendMeasurements(const std::vector<Measurement>& measurements);
  SendResult sendReport(const WateringReport& report);
  // The zone of the tasks is not filled in.
  SendResult fetchCommands(std::vector<WateringTask>& tasks);

  int lastCode() const { return last_code_; }

 private:
  SendResult send(const char* method, const std::string& path, const std::string& body, std::string* answer);

  HttpTransport& transport_;
  int last_code_ = 0;
};

}  // namespace bedwise
