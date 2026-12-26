#include "http_client.h"

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
#else
#include <netdb.h>
#include <sys/socket.h>
#include <unistd.h>
#endif

#include <cstdlib>

namespace bedwise::simulator {
namespace {

#ifdef _WIN32
using Socket = SOCKET;
constexpr Socket kNoSocket = INVALID_SOCKET;
void closeSocket(Socket socket) { closesocket(socket); }

struct SocketLibrary {
  SocketLibrary() {
    WSADATA data;
    WSAStartup(MAKEWORD(2, 2), &data);
  }
  ~SocketLibrary() { WSACleanup(); }
};
const SocketLibrary library;
#else
using Socket = int;
constexpr Socket kNoSocket = -1;
void closeSocket(Socket socket) { close(socket); }
#endif

Socket openSocket(const std::string& host, const std::string& port) {
  addrinfo hints = {};
  hints.ai_family = AF_INET;
  hints.ai_socktype = SOCK_STREAM;
  addrinfo* addresses = nullptr;
  if (getaddrinfo(host.c_str(), port.c_str(), &hints, &addresses) != 0) return kNoSocket;
  Socket connection = socket(addresses->ai_family, addresses->ai_socktype, addresses->ai_protocol);
  const auto length = static_cast<socklen_t>(addresses->ai_addrlen);
  if (connection != kNoSocket && connect(connection, addresses->ai_addr, length) != 0) {
    closeSocket(connection);
    connection = kNoSocket;
  }
  freeaddrinfo(addresses);
  return connection;
}

}  // namespace

SocketTransport::SocketTransport(const std::string& server_url, std::string device_key)
    : device_key_(std::move(device_key)) {
  const size_t scheme = server_url.find("://");
  host_ = server_url.substr(scheme == std::string::npos ? 0 : scheme + 3);
  const size_t colon = host_.find(':');
  if (colon == std::string::npos) return;
  port_ = host_.substr(colon + 1);
  host_.resize(colon);
}

HttpResponse SocketTransport::request(const char* method, const std::string& path, const std::string& body) {
  if (!is_online_) return {};
  const std::string answer =
      exchange(std::string(method) + " /api/v1" + path + " HTTP/1.1\r\nHost: " + host_ +
               "\r\nX-Device-Key: " + device_key_ + "\r\nContent-Type: application/json\r\nContent-Length: " +
               std::to_string(body.size()) + "\r\nConnection: close\r\n\r\n" + body);
  const size_t code = answer.find(' ');
  const size_t content = answer.find("\r\n\r\n");
  if (code == std::string::npos || content == std::string::npos) return {};
  return {std::atoi(answer.c_str() + code), answer.substr(content + 4)};
}

std::string SocketTransport::exchange(const std::string& message) const {
  const Socket connection = openSocket(host_, port_);
  if (connection == kNoSocket) return "";
  std::string answer;
  if (send(connection, message.data(), static_cast<int>(message.size()), 0) > 0) {
    char buffer[2048];
    for (int count = 0; (count = recv(connection, buffer, sizeof(buffer), 0)) > 0;)
      answer.append(buffer, count);
  }
  closeSocket(connection);
  return answer;
}

}  // namespace bedwise::simulator
