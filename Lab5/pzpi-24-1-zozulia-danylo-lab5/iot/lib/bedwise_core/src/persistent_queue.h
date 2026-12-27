// FIFO queue in flash memory. Records survive a restart and wait until the server confirms them.
//
// The queue is a chain of small files (segments): new records are appended to the last one, a segment
// that has been read completely is deleted as a whole. When the queue is full, the oldest segment is
// dropped. Compared to one circular file, flash blocks are not rewritten and wear out evenly.
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <string>
#include <type_traits>
#include <vector>

#include "hardware.h"

namespace bedwise {

// CRC-32 (IEEE 802.3), finds records damaged by a power failure.
uint32_t checksum(const void* data, size_t size);

template <typename Record>
class PersistentQueue {
  static_assert(std::is_trivially_copyable_v<Record>, "records are stored as raw bytes");

 public:
  PersistentQueue(FileStore& files, std::string prefix, size_t segment_records, size_t max_segments)
      : files_(files),
        prefix_(std::move(prefix)),
        segment_records_(segment_records),
        max_segments_(max_segments) {}

  // Finds the segments that remained from the previous run.
  void open() {
    first_ = last_ = head_ = 0;
    bool is_found = false;
    for (const std::string& name : files_.list()) {
      if (name.compare(0, prefix_.size(), prefix_) != 0 || name == headName()) continue;
      const auto number = static_cast<uint32_t>(std::strtoul(name.c_str() + prefix_.size(), nullptr, 10));
      first_ = is_found ? std::min(first_, number) : number;
      last_ = is_found ? std::max(last_, number) : number;
      is_found = true;
    }
    Head saved{};
    if (files_.read(headName(), 0, &saved, sizeof(saved)) == sizeof(saved) && saved.segment == first_) {
      head_ = std::min<size_t>(saved.index, recordsIn(first_));
    }
    // A segment with an incomplete record at the end is not continued.
    if (files_.size(segmentName(last_)) % sizeof(Stored) != 0) ++last_;
  }

  bool push(const Record& record) {
    if (recordsIn(last_) >= segment_records_) ++last_;
    if (last_ - first_ >= max_segments_) dropFirstSegment();
    Stored stored{};
    stored.record = record;
    stored.checksum = checksum(&stored.record, sizeof(Record));
    return files_.append(segmentName(last_), &stored, sizeof(stored));
  }

  // Up to `limit` oldest records. `taken` is how many stored records they occupy (damaged ones are
  // skipped) and has to be passed to pop() after the records have been processed.
  std::vector<Record> peek(size_t limit, size_t& taken) const {
    std::vector<Record> records;
    taken = 0;
    size_t index = head_;
    for (uint32_t segment = first_; segment <= last_ && taken < limit; ++segment, index = 0) {
      const size_t count = recordsIn(segment);
      if (index >= count) continue;
      std::vector<Stored> chunk(std::min(count - index, limit - taken));
      files_.read(segmentName(segment), index * sizeof(Stored), chunk.data(), chunk.size() * sizeof(Stored));
      for (const Stored& stored : chunk) {
        if (stored.checksum == checksum(&stored.record, sizeof(Record))) records.push_back(stored.record);
      }
      taken += chunk.size();
    }
    return records;
  }

  void pop(size_t count) {
    head_ += count;
    while (first_ < last_ && head_ >= recordsIn(first_)) {
      head_ -= recordsIn(first_);
      files_.remove(segmentName(first_++));
    }
    if (head_ > 0 && head_ >= recordsIn(first_)) {
      files_.remove(segmentName(first_));
      first_ = ++last_;
      head_ = 0;
    }
    const Head saved{first_, static_cast<uint32_t>(head_)};
    files_.replace(headName(), &saved, sizeof(saved));
  }

  size_t size() const {
    size_t total = 0;
    for (uint32_t segment = first_; segment <= last_; ++segment) total += recordsIn(segment);
    return total - head_;
  }

  bool empty() const { return size() == 0; }

 private:
  struct Stored {
    Record record;
    uint32_t checksum;
  };
  struct Head {
    uint32_t segment;
    uint32_t index;
  };

  std::string segmentName(uint32_t number) const { return prefix_ + std::to_string(number); }
  std::string headName() const { return prefix_ + "head"; }
  size_t recordsIn(uint32_t segment) const { return files_.size(segmentName(segment)) / sizeof(Stored); }

  void dropFirstSegment() {
    files_.remove(segmentName(first_++));
    head_ = 0;
  }

  FileStore& files_;
  std::string prefix_;
  size_t segment_records_;
  size_t max_segments_;
  uint32_t first_ = 0;
  uint32_t last_ = 0;
  size_t head_ = 0;  // number of processed records in the first segment
};

}  // namespace bedwise
