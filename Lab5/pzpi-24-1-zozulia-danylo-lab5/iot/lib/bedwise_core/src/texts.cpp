#include "texts.h"

#include <array>
#include <cstdarg>
#include <cstdio>

namespace bedwise {
namespace {

struct Translation {
  Text text;
  const char* uk;
  const char* en;
};

// The order is the same as in the enumeration, it is checked during compilation.
constexpr std::array<Translation, static_cast<size_t>(Text::kCount)> kTranslations = {{
    {Text::SetLanguage, "мова: uk або en", "language: uk or en"},
    {Text::SetWifiSsid, "назва мережі Wi-Fi", "Wi-Fi network name"},
    {Text::SetWifiPassword, "пароль мережі Wi-Fi", "Wi-Fi password"},
    {Text::SetServerUrl, "адреса сервера", "server address"},
    {Text::SetDeviceKey, "ключ пристрою", "device key"},
    {Text::SetTimezone, "часовий пояс (POSIX)", "time zone (POSIX)"},
    {Text::SetZones, "кількість зон поливу", "number of watering zones"},
    {Text::SetMeasure, "інтервал вимірювань, с (0 – із сервера)",
     "measurement interval, s (0: from the server)"},
    {Text::SetSync, "інтервал обміну із сервером, с", "interval of data exchange, s"},
    {Text::SetEmaAlpha, "коефіцієнт згладжування", "smoothing factor"},
    {Text::SetFlow, "витрата насоса, л/хв (0 – із сервера)", "pump flow rate, l/min (0: from the server)"},
    {Text::SetDry, "АЦП датчика вологості в сухому повітрі", "ADC of the soil sensor in dry air"},
    {Text::SetWet, "АЦП датчика вологості у воді", "ADC of the soil sensor in water"},
    {Text::SetTankEmpty, "АЦП датчика рівня для порожнього бака", "ADC of the level sensor, empty tank"},
    {Text::SetTankFull, "АЦП датчика рівня для повного бака", "ADC of the level sensor, full tank"},
    {Text::SetTankCapacity, "місткість бака, л", "tank capacity, l"},
    {Text::SetMaxSingle, "найбільший об'єм одного поливу, л", "maximum volume of one watering, l"},
    {Text::SetMaxPulse, "найдовша безперервна робота насоса, с", "maximum continuous pump run, s"},
    {Text::SetAutonomy, "перехід в автономний режим, хв без сервера", "autonomous mode after, min offline"},
    {Text::SetTrialDose, "пробна доза автономного поливу, л", "trial dose of autonomous watering, l"},
    {Text::SetPause, "пауза між імпульсами автономного поливу, с", "pause between autonomous pulses, s"},
    {Text::SetSoak, "час вбирання води після поливу, хв", "soaking time after watering, min"},
    {Text::SetWaterFrom, "автономний полив дозволено з, год", "autonomous watering allowed from, h"},
    {Text::SetWaterTo, "автономний полив дозволено до, год", "autonomous watering allowed until, h"},

    {Text::Started, "BedWise %s: пристрій запущено", "BedWise %s: the device has started"},
    {Text::Measured, "Вимірювання:%s", "Measurement:%s"},
    {Text::UnitLiters, "л", "l"},
    {Text::UnitLux, "лк", "lx"},
    {Text::ConfigReceived, "Отримано налаштування саду, зон із грядками: %d",
     "Garden settings received, zones with beds: %d"},
    {Text::Synchronized, "Передано на сервер: вимірювань %d, звітів про полив %d",
     "Sent to the server: measurements %d, watering reports %d"},
    {Text::ServerUnavailable, "Сервер недоступний (код %d), вимірювань у черзі: %d",
     "The server is unavailable (code %d), measurements in the queue: %d"},
    {Text::KeyRejected, "Сервер відхилив ключ пристрою", "The server has rejected the device key"},
    {Text::AutonomousOn, "Увімкнено автономний режим", "Autonomous mode is on"},
    {Text::AutonomousOff, "Зв'язок відновлено, автономний режим вимкнено",
     "The connection is restored, autonomous mode is off"},
    {Text::CommandReceived, "Команда %d: зона %d, %.2f л", "Command %d: zone %d, %.2f l"},
    {Text::CommandRefused, "Полив %d не виконано, причина: %s", "Watering %d is refused, reason: %s"},
    {Text::AutonomousDose, "Автономний полив: зона %d, %.2f л", "Autonomous watering: zone %d, %.2f l"},
    {Text::PulseStarted, "Зона %d: імпульс %d з %d, %.1f с", "Zone %d: pulse %d of %d, %.1f s"},
    {Text::WateringFinished, "Зона %d: полив завершено, %.2f л", "Zone %d: watering is finished, %.2f l"},
    {Text::WateringInterrupted, "Зона %d: полив перервано (%s), подано %.2f л",
     "Zone %d: watering is interrupted (%s), %.2f l delivered"},
    {Text::InterruptedByRestart, "Зона %d: попередній полив перервано перезапуском, подано %.2f л",
     "Zone %d: the previous watering was interrupted by a restart, %.2f l delivered"},
    {Text::ResponseLearned, "Зона %d: вологість зросла на %.1f %%, відгук ґрунту %.3f л/%%",
     "Zone %d: the moisture rose by %.1f %%, soil response is %.3f l/%%"},
    {Text::NoMoistureGain, "Зона %d: після поливу вологість не зросла, можлива несправність",
     "Zone %d: the moisture did not rise after watering, a fault is possible"},
    {Text::ZoneSuspended, "Зона %d: вологість не зростає, автономний полив призупинено",
     "Zone %d: the moisture does not rise, autonomous watering is suspended"},
    {Text::ZoneResumed, "Зона %d: автономний полив відновлено", "Zone %d: autonomous watering is resumed"},
    {Text::SensorFault, "Несправність датчика, канал %d (АЦП %.0f)", "Sensor fault, channel %d (ADC %.0f)"},
    {Text::SensorRestored, "Датчик працює, канал %d", "The sensor works again, channel %d"},
    {Text::EmergencyOn, "АВАРІЙНА ЗУПИНКА: насос вимкнено", "EMERGENCY STOP: the pump is off"},
    {Text::EmergencyOff, "Аварійну зупинку знято", "The emergency stop is released"},

    {Text::StateConnected, "на зв'язку", "connected"},
    {Text::StateAutonomous, "автономний режим", "autonomous mode"},
    {Text::StateConnecting, "встановлення зв'язку", "connecting"},
    {Text::StateWatering, "полив", "watering"},
    {Text::StateTankEmpty, "бак порожній", "the tank is empty"},
    {Text::StateError, "несправність", "error"},
    {Text::StateStopped, "аварійна зупинка", "emergency stop"},
    {Text::StateSetup, "налаштування", "setup"},
    {Text::StatusState, "Стан: %s", "State: %s"},
    {Text::StatusTime, "Час (UTC): %s", "Time (UTC): %s"},
    {Text::StatusZone, "Зона %d: %s", "Zone %d: %s"},
    {Text::StatusSuspended, "призупинено", "suspended"},
    {Text::StatusTank, "Бак: %.1f л, резерв %.1f л", "Tank: %.1f l, reserve %.1f l"},
    {Text::StatusWater, "Витрачено за добу: %.2f з %.1f л, витрата насоса %.2f л/хв",
     "Used today: %.2f of %.1f l, pump flow rate %.2f l/min"},
    {Text::StatusQueue, "У черзі: вимірювань %d, звітів %d", "In the queue: measurements %d, reports %d"},

    {Text::Saved, "Збережено", "Saved"},
    {Text::UnknownKey, "Невідомий параметр", "Unknown setting"},
    {Text::NotNumber, "Потрібне число", "A number is required"},
    {Text::OutOfRange, "Допустимий діапазон: %g…%g", "Allowed range: %g…%g"},
    {Text::WrongValue, "Неприпустиме значення", "Invalid value"},
    {Text::UnknownCommand, "Невідома команда, перелік команд: help", "Unknown command, see: help"},
    {Text::Calibrated, "%s = %.0f (АЦП) збережено", "%s = %.0f (ADC) is saved"},
    {Text::PumpRunning, "Насос увімкнено на %d с, виміряйте подану воду та введіть: pump <літри>",
     "The pump runs for %d s, measure the water and enter: pump <liters>"},
    {Text::PumpCalibrated, "Витрата насоса: %.2f л/хв", "Pump flow rate: %.2f l/min"},
    {Text::PumpBusy, "Зараз насос увімкнути не можна", "The pump cannot be started now"},
    {Text::FactoryReset, "Відновлено заводські налаштування, перезапустіть пристрій",
     "Factory settings are restored, restart the device"},
    {Text::PlainHttp, "Увага: з'єднання без шифрування, лише для перевірки в локальній мережі",
     "Warning: the connection is not encrypted, only for tests in the local network"},
    {Text::Help,
     "show – налаштування; set <параметр> <значення>; status – стан; measure – виміряти зараз;\n"
     "dry <зона>, wet <зона> – калібрування датчика вологості; tank empty, tank full – датчика рівня;\n"
     "pump run <секунди>, pump <літри> – калібрування насоса; resume <зона> – зняти призупинення;\n"
     "sync – обмін із сервером; stop, start – аварійна зупинка; restart; factory-reset",
     "show: settings; set <setting> <value>; status; measure: measure now;\n"
     "dry <zone>, wet <zone>: calibrate a soil sensor; tank empty, tank full: the level sensor;\n"
     "pump run <seconds>, pump <liters>: calibrate the pump; resume <zone>: end the suspension;\n"
     "sync: exchange data with the server; stop, start: emergency stop; restart; factory-reset"},
    {Text::PageTitle, "Налаштування контролера BedWise", "BedWise controller setup"},
    {Text::PageStatus, "Стан", "Status"},
    {Text::PageSettings, "Параметри", "Settings"},
    {Text::PageSave, "Зберегти", "Save"},
    {Text::PageHint, "Порожні поля пароля та ключа залишають попередні значення.",
     "Empty password and key fields keep the previous values."},
    {Text::PageCommand, "Команда", "Command"},
}};

constexpr bool isOrdered() {
  for (size_t index = 0; index < kTranslations.size(); ++index) {
    if (static_cast<size_t>(kTranslations[index].text) != index) return false;
  }
  return true;
}
static_assert(isOrdered(), "every text must have a translation");

}  // namespace

const char* translate(Text text, Language language) {
  const Translation& translation = kTranslations[static_cast<size_t>(text)];
  return language == Language::English ? translation.en : translation.uk;
}

std::string format(const char* pattern, ...) {
  va_list arguments;
  va_start(arguments, pattern);
  va_list copy;
  va_copy(copy, arguments);
  const int length = std::vsnprintf(nullptr, 0, pattern, copy);
  va_end(copy);
  std::string text(length > 0 ? length : 0, '\0');
  if (length > 0) std::vsnprintf(text.data(), text.size() + 1, pattern, arguments);
  va_end(arguments);
  return text;
}

}  // namespace bedwise
