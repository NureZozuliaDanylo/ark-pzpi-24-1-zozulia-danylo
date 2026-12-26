// The controller on a computer: the logic is the same as in the firmware, the garden is simulated,
// the data exchange with the server is real.
//
//   pio run -e simulator
//   .pio/build/simulator/program http://localhost:8010 <device key>
//
// Besides the commands of the device (see "help") the simulator has its own:
//   offline, online           break and restore the connection
//   moisture <zone> <%>       change the moisture of a bed
//   drying <%/min>            rate of drying
//   tank-level <liters>       volume of water in the tank
//   leak <zone> <0|1>         water does not reach the bed
//   broken <channel> <0|1>    the sensor is disconnected
//   wait <seconds>            pause between commands of a scenario
//   exit
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <memory>
#include <mutex>
#include <queue>
#include <sstream>
#include <thread>

#include "controller.h"
#include "garden_model.h"
#include "http_client.h"
#include "setup_console.h"

#ifdef _WIN32
#include <windows.h>
#endif

namespace bedwise::simulator {
namespace {

constexpr double kPumpFlowLpm = 6;
constexpr int kStepMs = 20;

class ComputerClock : public Clock {
 public:
  uint32_t millis() const override {
    const auto elapsed = std::chrono::steady_clock::now() - start_;
    return static_cast<uint32_t>(std::chrono::duration_cast<std::chrono::milliseconds>(elapsed).count());
  }
  uint32_t now() const override { return static_cast<uint32_t>(std::time(nullptr)); }
  void setNow(uint32_t) override {}
  LocalTime toLocal(uint32_t unix_time) const override {
    const time_t moment = unix_time;
    const tm local = *std::localtime(&moment);
    return {local.tm_year * 366 + local.tm_yday, local.tm_hour};
  }

 private:
  std::chrono::steady_clock::time_point start_ = std::chrono::steady_clock::now();
};

class SimulatedBoard : public Board {
 public:
  SimulatedBoard(GardenModel& garden, const Clock& clock) : garden_(garden), clock_(clock) {}

  int readAnalog(int channel) override { return garden_.readAnalog(channel); }
  void startPump(int zone, uint32_t limit_ms) override {
    zone_ = zone;
    pump_end_ms_ = clock_.millis() + limit_ms;
  }
  void stopPump() override {
    update();
    zone_ = -1;
  }
  void showState(DeviceState) override {}

  void update() {
    const uint32_t now_ms = clock_.millis();
    const uint32_t end_ms = zone_ >= 0 ? std::min(now_ms, std::max(pump_end_ms_, updated_ms_)) : now_ms;
    const double pumped_l = zone_ >= 0 ? (end_ms - updated_ms_) / 60000.0 * kPumpFlowLpm : 0;
    garden_.advance((now_ms - updated_ms_) / 1000.0, zone_, pumped_l);
    updated_ms_ = now_ms;
  }

 private:
  GardenModel& garden_;
  const Clock& clock_;
  int zone_ = -1;
  uint32_t pump_end_ms_ = 0;
  uint32_t updated_ms_ = 0;
};

class FolderFiles : public FileStore {
 public:
  explicit FolderFiles(std::filesystem::path folder) : folder_(std::move(folder)) {
    std::filesystem::create_directories(folder_);
  }

  bool append(const std::string& name, const void* data, size_t size) override {
    return write(name, data, size, std::ios::app);
  }
  bool replace(const std::string& name, const void* data, size_t size) override {
    return write(name, data, size, std::ios::trunc);
  }
  size_t read(const std::string& name, size_t offset, void* data, size_t size) const override {
    std::ifstream file(folder_ / name, std::ios::binary);
    file.seekg(static_cast<std::streamoff>(offset));
    file.read(static_cast<char*>(data), static_cast<std::streamsize>(size));
    return static_cast<size_t>(std::max<std::streamsize>(file.gcount(), 0));
  }
  size_t size(const std::string& name) const override {
    std::error_code error;
    const auto size = std::filesystem::file_size(folder_ / name, error);
    return error ? 0 : static_cast<size_t>(size);
  }
  void remove(const std::string& name) override {
    std::error_code error;
    std::filesystem::remove(folder_ / name, error);
  }
  std::vector<std::string> list() const override {
    std::vector<std::string> names;
    for (const auto& entry : std::filesystem::directory_iterator(folder_)) {
      names.push_back(entry.path().filename().string());
    }
    return names;
  }

 private:
  bool write(const std::string& name, const void* data, size_t size, std::ios::openmode mode) {
    std::ofstream file(folder_ / name, std::ios::binary | mode);
    return static_cast<bool>(file.write(static_cast<const char*>(data), static_cast<std::streamsize>(size)));
  }

  std::filesystem::path folder_;
};

class TerminalConsole : public Console {
 public:
  explicit TerminalConsole(const Clock& clock) : clock_(clock) {}
  void print(const std::string& line) override {
    std::printf("[%7.1f] %s\n", clock_.millis() / 1000.0, line.c_str());
    std::fflush(stdout);
  }

 private:
  const Clock& clock_;
};

// Lines of the standard input are read in a separate thread, so that the device does not wait.
class InputReader {
 public:
  InputReader() {
    std::thread([this] {
      for (std::string line; std::getline(std::cin, line);) add(line);
      add("exit");
    }).detach();
  }
  bool take(std::string& line) {
    const std::lock_guard<std::mutex> lock(mutex_);
    if (lines_.empty()) return false;
    line = lines_.front();
    lines_.pop();
    return true;
  }

 private:
  void add(const std::string& line) {
    const std::lock_guard<std::mutex> lock(mutex_);
    lines_.push(line);
  }

  std::mutex mutex_;
  std::queue<std::string> lines_;
};

class Simulator {
 public:
  Simulator(const std::string& server_url, const std::string& device_key)
      : board_(garden_, clock_),
        transport_(server_url, device_key),
        files_("simulator-data"),
        console_(clock_) {
    Settings settings = loadSettings(files_);
    changeSetting(settings, "server_url", server_url);
    changeSetting(settings, "device_key", device_key);
    saveSettings(files_, settings);
    controller_ = std::make_unique<Controller>(clock_, board_, transport_, files_, console_);
  }

  void run() {
    controller_->begin();
    while (is_running_) {
      board_.update();
      controller_->tick();
      std::string line;
      if (static_cast<int32_t>(clock_.millis() - resume_ms_) >= 0 && input_.take(line)) execute(line);
      std::this_thread::sleep_for(std::chrono::milliseconds(kStepMs));
    }
    board_.stopPump();
  }

 private:
  void execute(const std::string& line) {
    std::istringstream stream(line);
    std::string command;
    double first = 0;
    double second = 0;
    stream >> command >> first >> second;
    const int index = static_cast<int>(first);
    console_.print("> " + line);
    if (command == "exit") {
      is_running_ = false;
    } else if (command == "offline" || command == "online") {
      transport_.setOnline(command == "online");
    } else if (command == "wait") {
      resume_ms_ = clock_.millis() + static_cast<uint32_t>(first * 1000);
    } else if (command == "drying") {
      garden_.setDryingRate(first);
    } else if (command == "tank-level") {
      garden_.setTank(first);
    } else if (command == "broken" && index >= 0 && index < kChannelCount) {
      garden_.setBroken(index, second != 0);
    } else if (command == "moisture" && index >= 1 && index <= kMaxZones) {
      garden_.setMoisture(index - 1, second);
    } else if (command == "leak" && index >= 1 && index <= kMaxZones) {
      garden_.setLeak(index - 1, second != 0);
    } else if (SetupConsole(*controller_, console_).execute(line) == PlatformRequest::Restart) {
      controller_ = std::make_unique<Controller>(clock_, board_, transport_, files_, console_);
      controller_->begin();
    }
  }

  ComputerClock clock_;
  GardenModel garden_;
  SimulatedBoard board_;
  SocketTransport transport_;
  FolderFiles files_;
  TerminalConsole console_;
  InputReader input_;
  std::unique_ptr<Controller> controller_;
  uint32_t resume_ms_ = 0;
  bool is_running_ = true;
};

}  // namespace
}  // namespace bedwise::simulator

int main(int argc, char** argv) {
#ifdef _WIN32
  SetConsoleOutputCP(CP_UTF8);
#endif
  if (argc != 3) {
    std::puts("Usage: program <server address> <device key>");
    return 1;
  }
  bedwise::simulator::Simulator(argv[1], argv[2]).run();
  return 0;
}
