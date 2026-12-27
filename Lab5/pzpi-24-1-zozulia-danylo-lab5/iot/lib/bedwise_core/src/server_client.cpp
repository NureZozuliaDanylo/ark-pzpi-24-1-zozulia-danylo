#include "server_client.h"

#include <ArduinoJson.h>

#include "time_format.h"

namespace bedwise {
namespace {

SendResult classify(int code) {
  if (code >= 200 && code < 300) return SendResult::Accepted;
  if (code == 401 || code == 403) return SendResult::Unauthorized;
  // 408 and 429 are temporary: a timeout and too many requests.
  const bool is_permanent = code >= 400 && code < 500 && code != 408 && code != 429;
  return is_permanent ? SendResult::Rejected : SendResult::Failed;
}

std::string serialize(const JsonDocument& document) {
  std::string text;
  serializeJson(document, text);
  return text;
}

}  // namespace

SendResult ServerClient::fetchConfig(std::string& json) { return send("GET", "/iot/config", "", &json); }

SendResult ServerClient::sendMeasurements(const std::vector<Measurement>& measurements) {
  JsonDocument document;
  document["firmware_version"] = kFirmwareVersion;
  JsonArray readings = document["readings"].to<JsonArray>();
  for (const Measurement& measurement : measurements) {
    JsonObject reading = readings.add<JsonObject>();
    reading["channel"] = measurement.channel;
    reading["measured_at"] = formatTime(measurement.measured_at);
    reading["raw_value"] = measurement.value;
  }
  return send("POST", "/iot/measurements", serialize(document), nullptr);
}

SendResult ServerClient::sendReport(const WateringReport& report) {
  JsonDocument document;
  document["duration_s"] = report.duration_s;
  document["volume_l"] = report.volume_l;
  if (report.started_at > 0) document["started_at"] = formatTime(report.started_at);
  if (report.command_id == 0) {
    document["bed_id"] = report.bed_id;
    return send("POST", "/iot/watering-events", serialize(document), nullptr);
  }
  // An interrupted watering is reported as performed with the real volume, so that the server
  // takes the spent water into account.
  const bool is_watered = report.volume_l > 0;
  document["success"] = is_watered;
  if (!is_watered) document["reject_reason"] = refusalCode(report.refusal);
  return send("POST", "/iot/commands/" + std::to_string(report.command_id) + "/ack", serialize(document),
              nullptr);
}

SendResult ServerClient::fetchCommands(std::vector<WateringTask>& tasks) {
  std::string answer;
  const SendResult result = send("GET", "/iot/commands", "", &answer);
  if (result != SendResult::Accepted) return result;
  JsonDocument document;
  if (deserializeJson(document, answer)) return SendResult::Failed;
  for (JsonObjectConst command : document.as<JsonArrayConst>()) {
    WateringTask task;
    task.command_id = command["id"] | 0;
    task.bed_id = command["bed_id"] | 0;
    task.volume_l = command["volume_l"] | 0.0F;
    task.pulse_count = command["pulse_count"] | 1;
    task.pause_s = command["pause_s"] | 0;
    if (task.command_id > 0 && task.volume_l > 0) tasks.push_back(task);
  }
  return result;
}

SendResult ServerClient::send(const char* method, const std::string& path, const std::string& body,
                              std::string* answer) {
  HttpResponse response = transport_.request(method, path, body);
  last_code_ = response.code;
  if (answer != nullptr) *answer = std::move(response.body);
  return classify(response.code);
}

}  // namespace bedwise
