// HTTP/1.1 client for the simulator: plain connections only, a new connection for every request.
#pragma once

#include <string>

#include "hardware.h"

namespace bedwise::simulator {

class SocketTransport : public HttpTransport {
 public:
  SocketTransport(const std::string& server_url, std::string device_key);

  HttpResponse request(const char* method, const std::string& path, const std::string& body) override;
  void setOnline(bool is_online) { is_online_ = is_online; }

 private:
  std::string exchange(const std::string& message) const;

  std::string host_;
  std::string port_ = "80";
  std::string device_key_;
  bool is_online_ = true;
};

}  // namespace bedwise::simulator
