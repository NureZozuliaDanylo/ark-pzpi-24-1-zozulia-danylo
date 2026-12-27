// ISO 8601 time of the protocol with the server. All moments are in UTC.
#pragma once

#include <cstdint>
#include <string>

namespace bedwise {

std::string formatTime(uint32_t unix_time);  // 2026-12-20T09:30:00Z

// Parses the formats that the server sends; returns 0 for an invalid string.
uint32_t parseTime(const std::string& text);

}  // namespace bedwise
