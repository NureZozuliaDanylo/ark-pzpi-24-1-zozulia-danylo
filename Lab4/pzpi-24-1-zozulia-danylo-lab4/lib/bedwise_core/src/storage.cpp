#include "hardware.h"
#include "persistent_queue.h"

namespace bedwise {

uint32_t checksum(const void* data, size_t size) {
  constexpr uint32_t kPolynomial = 0xEDB88320;
  const auto* bytes = static_cast<const uint8_t*>(data);
  uint32_t crc = 0xFFFFFFFF;
  for (size_t index = 0; index < size; ++index) {
    crc ^= bytes[index];
    for (int bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ ((crc & 1) ? kPolynomial : 0);
  }
  return ~crc;
}

std::string readText(const FileStore& files, const std::string& name) {
  std::string text(files.size(name), '\0');
  text.resize(files.read(name, 0, text.data(), text.size()));
  return text;
}

bool writeText(FileStore& files, const std::string& name, const std::string& text) {
  return files.replace(name, text.data(), text.size());
}

}  // namespace bedwise
