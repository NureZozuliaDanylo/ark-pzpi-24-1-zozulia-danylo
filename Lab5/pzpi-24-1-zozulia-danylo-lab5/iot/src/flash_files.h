// Files in the LittleFS partition of the flash memory.
#pragma once

#include "hardware.h"

namespace bedwise {

class FlashFiles : public FileStore {
 public:
  bool begin();

  bool append(const std::string& name, const void* data, size_t size) override;
  bool replace(const std::string& name, const void* data, size_t size) override;
  size_t read(const std::string& name, size_t offset, void* data, size_t size) const override;
  size_t size(const std::string& name) const override;
  void remove(const std::string& name) override;
  std::vector<std::string> list() const override;
};

}  // namespace bedwise
