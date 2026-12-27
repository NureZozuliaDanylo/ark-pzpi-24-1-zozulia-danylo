#include "flash_files.h"

#include <LittleFS.h>
#include <esp_log.h>
#include <sys/stat.h>

namespace bedwise {
namespace {

constexpr const char* kTemporaryFile = "/new";
constexpr const char* kMountPoint = "/littlefs";  // default of LittleFS.begin()

String pathOf(const std::string& name) { return String("/") + name.c_str(); }

// A missing file is a normal case. LittleFS.open() and LittleFS.exists() print an error of the
// Arduino core for it, stat() does not.
bool findFile(const std::string& name, size_t* size) {
  struct stat info{};
  if (stat((std::string(kMountPoint) + "/" + name).c_str(), &info) != 0) return false;
  *size = static_cast<size_t>(info.st_size);
  return true;
}

bool writeFile(const String& path, const char* mode, const void* data, size_t size) {
  File file = LittleFS.open(path, mode);
  if (!file) return false;
  const bool is_written = file.write(static_cast<const uint8_t*>(data), size) == size;
  file.close();
  return is_written;
}

}  // namespace

bool FlashFiles::begin() {
  // An empty partition (the first start, every start in Wokwi) is formatted. The library reports
  // it as a mount error, so its messages are off; a real failure is reported by the caller.
  esp_log_level_set("esp_littlefs", ESP_LOG_NONE);
  const bool format_on_failure = true;
  return LittleFS.begin(format_on_failure);
}

bool FlashFiles::append(const std::string& name, const void* data, size_t size) {
  return writeFile(pathOf(name), FILE_APPEND, data, size);
}

bool FlashFiles::replace(const std::string& name, const void* data, size_t size) {
  // Renaming is atomic in LittleFS, so a power failure cannot damage the old file.
  return writeFile(kTemporaryFile, FILE_WRITE, data, size) && LittleFS.rename(kTemporaryFile, pathOf(name));
}

size_t FlashFiles::read(const std::string& name, size_t offset, void* data, size_t size) const {
  size_t file_size = 0;
  if (!findFile(name, &file_size) || offset >= file_size) return 0;
  File file = LittleFS.open(pathOf(name), FILE_READ);
  if (!file || !file.seek(offset)) return 0;
  return file.read(static_cast<uint8_t*>(data), size);
}

size_t FlashFiles::size(const std::string& name) const {
  size_t file_size = 0;
  return findFile(name, &file_size) ? file_size : 0;
}

void FlashFiles::remove(const std::string& name) {
  size_t file_size = 0;
  if (findFile(name, &file_size)) LittleFS.remove(pathOf(name));
}

std::vector<std::string> FlashFiles::list() const {
  std::vector<std::string> names;
  File root = LittleFS.open("/");
  for (File file = root.openNextFile(); file; file = root.openNextFile()) names.emplace_back(file.name());
  return names;
}

}  // namespace bedwise
