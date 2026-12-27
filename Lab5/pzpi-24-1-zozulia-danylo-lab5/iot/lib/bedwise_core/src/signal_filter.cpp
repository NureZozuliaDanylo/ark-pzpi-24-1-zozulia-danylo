#include "signal_filter.h"

#include <algorithm>

namespace bedwise {

float median(std::vector<float> samples) {
  const size_t middle = samples.size() / 2;
  std::nth_element(samples.begin(), samples.begin() + middle, samples.end());
  const float upper = samples[middle];
  if (samples.size() % 2 == 1) return upper;
  const float lower = *std::max_element(samples.begin(), samples.begin() + middle);
  return (lower + upper) / 2;
}

float ExponentialFilter::update(float value, float alpha) {
  smoothed_ = smoothed_ ? alpha * value + (1 - alpha) * *smoothed_ : value;
  return *smoothed_;
}

}  // namespace bedwise
