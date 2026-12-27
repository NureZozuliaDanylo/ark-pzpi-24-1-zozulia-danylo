// Filtering of sensor signals.
#pragma once

#include <optional>
#include <vector>

namespace bedwise {

// Median of the samples; removes single outliers of the ADC. The samples must not be empty.
float median(std::vector<float> samples);

// Exponential smoothing: S(i) = alpha * x(i) + (1 - alpha) * S(i-1).
class ExponentialFilter {
 public:
  float update(float value, float alpha);
  void reset() { smoothed_.reset(); }
  std::optional<float> value() const { return smoothed_; }

 private:
  std::optional<float> smoothed_;
};

}  // namespace bedwise
