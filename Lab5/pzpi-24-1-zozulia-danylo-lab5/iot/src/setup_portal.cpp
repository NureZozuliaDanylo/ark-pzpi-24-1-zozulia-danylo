#include "setup_portal.h"

#include <WiFi.h>

#include "setup_page.h"

namespace bedwise {
namespace {

constexpr const char* kAccessPointName = "BedWise-setup";
constexpr const char* kPasswordFile = "ap";
// The setup mode ends by itself, so that the page does not remain open in the network.
constexpr uint32_t kIdleTimeoutMs = 10 * kMsPerMinute;

}  // namespace

SetupPortal::SetupPortal(Controller& controller, SerialConsole& console, FileStore& files)
    : controller_(controller), console_(console), files_(files), commands_(controller, console) {
  server_.on("/", HTTP_GET, [this] { showPage(""); });
  server_.on("/settings", HTTP_POST, [this] { saveSettingsFromForm(); });
  server_.on("/command", HTTP_POST, [this] { executeCommand(); });
}

void SetupPortal::start() {
  if (is_active_) return;
  is_active_ = true;
  last_activity_ms_ = millis();
  controller_.setSetupMode(true);
  if (WiFi.status() == WL_CONNECTED) {
    // The network works, so the page is available at the address of the device in it.
    console_.print(format("http://%s", WiFi.localIP().toString().c_str()));
  } else {
    WiFi.mode(WIFI_AP_STA);
    const std::string password = accessPointPassword();
    WiFi.softAP(kAccessPointName, password.c_str());
    console_.print(format("Wi-Fi: %s / %s, http://%s", kAccessPointName, password.c_str(),
                          WiFi.softAPIP().toString().c_str()));
  }
  server_.begin();
}

void SetupPortal::stop() {
  if (!is_active_) return;
  is_active_ = false;
  server_.stop();
  WiFi.softAPdisconnect(true);
  controller_.setSetupMode(false);
}

void SetupPortal::update() {
  if (!is_active_) return;
  server_.handleClient();
  const bool is_configured = !controller_.settings().wifi_ssid.empty();
  if (is_configured && millis() - last_activity_ms_ > kIdleTimeoutMs) stop();
}

PlatformRequest SetupPortal::takeRequest() {
  const PlatformRequest request = request_;
  request_ = PlatformRequest::None;
  return request;
}

void SetupPortal::showPage(const std::string& messages) {
  last_activity_ms_ = millis();
  const std::string page = renderSetupPage(controller_.settings(), controller_.describe(), messages);
  server_.send(200, "text/html; charset=utf-8", page.c_str());
}

void SetupPortal::saveSettingsFromForm() {
  FormValues form;
  for (int index = 0; index < server_.args(); ++index) {
    form[server_.argName(index).c_str()] = server_.arg(index).c_str();
  }
  Settings changed = controller_.settings();
  const std::string errors = applyForm(changed, form);
  if (errors.empty()) controller_.applySettings(changed);
  showPage(errors.empty() ? translate(Text::Saved, changed.languageCode()) : errors);
}

void SetupPortal::executeCommand() {
  console_.beginCapture();
  request_ = commands_.execute(server_.arg("command").c_str());
  showPage(console_.endCapture());
}

std::string SetupPortal::accessPointPassword() {
  std::string password = readText(files_, kPasswordFile);
  if (password.empty()) {
    password = format("%08u", esp_random() % 100000000U);
    writeText(files_, kPasswordFile, password);
  }
  return password;
}

}  // namespace bedwise
