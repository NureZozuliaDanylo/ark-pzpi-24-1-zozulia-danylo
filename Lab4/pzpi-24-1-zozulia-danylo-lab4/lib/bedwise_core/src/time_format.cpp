#include "time_format.h"

#include <cstdio>

#include "domain.h"

namespace bedwise {
namespace {

// Days between 1970-01-01 and a date of the Gregorian calendar. The year is counted from March,
// so that the leap day is the last one.
int64_t daysFromDate(int year, int month, int day) {
  year -= month <= 2 ? 1 : 0;
  const int month_from_march = (month + 9) % 12;
  const int64_t day_of_year = (153 * month_from_march + 2) / 5 + day - 1;
  return 365LL * year + year / 4 - year / 100 + year / 400 + day_of_year - 719468;
}

}  // namespace

std::string formatTime(uint32_t unix_time) {
  int64_t days = unix_time / kSecondsPerDay;
  const uint32_t seconds = unix_time % kSecondsPerDay;
  int year = 1970;
  while (daysFromDate(year + 1, 1, 1) <= days) ++year;
  int month = 1;
  while (month < 12 && daysFromDate(year, month + 1, 1) <= days) ++month;
  const int day = static_cast<int>(days - daysFromDate(year, month, 1)) + 1;
  char text[40];
  std::snprintf(text, sizeof(text), "%04d-%02d-%02dT%02d:%02d:%02dZ", year, month, day,
                static_cast<int>(seconds / kSecondsPerHour), static_cast<int>(seconds / 60 % 60),
                static_cast<int>(seconds % 60));
  return text;
}

uint32_t parseTime(const std::string& text) {
  int year = 0, month = 0, day = 0, hour = 0, minute = 0, second = 0;
  const int found =
      std::sscanf(text.c_str(), "%4d-%2d-%2dT%2d:%2d:%2d", &year, &month, &day, &hour, &minute, &second);
  if (found != 6 || year < 1970 || month < 1 || month > 12 || day < 1 || day > 31) return 0;
  return static_cast<uint32_t>(daysFromDate(year, month, day) * kSecondsPerDay + hour * kSecondsPerHour +
                               minute * 60 + second);
}

}  // namespace bedwise
