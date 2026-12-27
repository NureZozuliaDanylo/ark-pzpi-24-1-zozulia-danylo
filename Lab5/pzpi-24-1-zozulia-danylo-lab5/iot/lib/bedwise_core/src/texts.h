// Texts of the local interface in Ukrainian and English.
#pragma once

#include <cstdint>
#include <string>

namespace bedwise {

enum class Language : uint8_t { Ukrainian, English };

enum class Text : uint8_t {
  // Descriptions of the settings.
  SetLanguage,
  SetWifiSsid,
  SetWifiPassword,
  SetServerUrl,
  SetDeviceKey,
  SetTimezone,
  SetZones,
  SetMeasure,
  SetSync,
  SetEmaAlpha,
  SetFlow,
  SetDry,
  SetWet,
  SetTankEmpty,
  SetTankFull,
  SetTankCapacity,
  SetMaxSingle,
  SetMaxPulse,
  SetAutonomy,
  SetTrialDose,
  SetPause,
  SetSoak,
  SetWaterFrom,
  SetWaterTo,
  // Events of the device.
  Started,
  Measured,
  UnitLiters,
  UnitLux,
  ConfigReceived,
  Synchronized,
  ServerUnavailable,
  KeyRejected,
  AutonomousOn,
  AutonomousOff,
  CommandReceived,
  CommandRefused,
  AutonomousDose,
  PulseStarted,
  WateringFinished,
  WateringInterrupted,
  InterruptedByRestart,
  ResponseLearned,
  NoMoistureGain,
  ZoneSuspended,
  ZoneResumed,
  SensorFault,
  SensorRestored,
  EmergencyOn,
  EmergencyOff,
  // Status; the names of the states have the same order as DeviceState.
  StateConnected,
  StateAutonomous,
  StateConnecting,
  StateWatering,
  StateTankEmpty,
  StateError,
  StateStopped,
  StateSetup,
  StatusState,
  StatusTime,
  StatusZone,
  StatusSuspended,
  StatusTank,
  StatusWater,
  StatusQueue,
  // Setup.
  Saved,
  UnknownKey,
  NotNumber,
  OutOfRange,
  WrongValue,
  UnknownCommand,
  Calibrated,
  PumpRunning,
  PumpCalibrated,
  PumpBusy,
  FactoryReset,
  PlainHttp,
  Help,
  PageTitle,
  PageStatus,
  PageSettings,
  PageSave,
  PageHint,
  PageCommand,
  kCount,
};

const char* translate(Text text, Language language);

// printf-like formatting into a string.
std::string format(const char* pattern, ...);

}  // namespace bedwise
