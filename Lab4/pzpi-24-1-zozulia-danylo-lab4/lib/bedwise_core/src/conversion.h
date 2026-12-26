// Conversion of raw ADC values into physical quantities.
#pragma once

namespace bedwise {

// Two-point calibration of a soil sensor: ADC values in dry air (0 %) and in water (100 %).
struct SoilCalibration {
  float dry = 0;
  float wet = 0;

  bool isValid() const { return dry != wet; }
  bool operator!=(const SoilCalibration& other) const { return dry != other.dry || wet != other.wet; }
};

// Linear calibration of the level sensor.
struct TankCalibration {
  float empty_raw = 0;
  float full_raw = 0;
  float capacity_l = 0;
};

// Volumetric moisture in percent, limited to 0..100.
float moisturePercent(float raw, const SoilCalibration& calibration);

// Inverse task: the ADC value that corresponds to the moisture on the scale of the calibration.
float rawFromMoisture(float percent, const SoilCalibration& calibration);

// False if the value is far outside the range between two calibration points: the sensor is broken
// or disconnected.
bool isPlausible(float raw, float first_point, float second_point);

// Volume of water in the tank in liters.
float tankVolume(float raw, const TankCalibration& calibration);

// Illuminance in lux from a photoresistor in a voltage divider.
float illuminance(float raw);

}  // namespace bedwise
