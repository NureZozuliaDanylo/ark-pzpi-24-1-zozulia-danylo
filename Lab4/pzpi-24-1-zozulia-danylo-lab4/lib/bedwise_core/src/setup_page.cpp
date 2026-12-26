#include "setup_page.h"

#include "setup_console.h"

namespace bedwise {
namespace {

constexpr const char* kStyle =
    "body{font:16px sans-serif;max-width:40em;margin:1em auto;padding:0 1em}"
    "label{display:block;margin:.7em 0}input{display:block;width:100%;box-sizing:border-box;padding:.4em}"
    "button{padding:.5em 1em}pre{background:#eee;padding:.7em;white-space:pre-wrap}";

std::string renderField(const Settings& settings, const SettingField& field, Language language) {
  // A secret is never sent back to the browser. dir=auto supports right-to-left names of networks.
  const std::string value = field.is_secret ? "" : escapeHtml(settingValue(settings, field));
  const char* type = field.is_secret ? "password" : "text";
  return format("<label>%s<input name=\"%s\" type=\"%s\" dir=\"auto\" value=\"%s\"></label>\n",
                translate(field.description, language), field.key, type, value.c_str());
}

// Calibration fields have the same description, the key shows the zone.
bool isCalibration(const SettingField& field) {
  return field.description == Text::SetDry || field.description == Text::SetWet;
}

}  // namespace

std::string escapeHtml(const std::string& text) {
  std::string escaped;
  for (const char symbol : text) {
    switch (symbol) {
      case '&':
        escaped += "&amp;";
        break;
      case '<':
        escaped += "&lt;";
        break;
      case '>':
        escaped += "&gt;";
        break;
      case '"':
        escaped += "&quot;";
        break;
      default:
        escaped += symbol;
    }
  }
  return escaped;
}

std::string renderSetupPage(const Settings& settings, const std::string& status,
                            const std::string& messages) {
  const Language language = settings.languageCode();
  const char* title = translate(Text::PageTitle, language);
  std::string page = format(
      "<!DOCTYPE html><html lang=\"%s\"><head><meta charset=\"utf-8\">"
      "<meta name=\"viewport\" content=\"width=device-width\"><title>%s</title><style>%s</style></head>"
      "<body><h1>%s</h1>\n",
      settings.language.c_str(), title, kStyle, title);
  if (!messages.empty()) page += "<pre>" + escapeHtml(messages) + "</pre>\n";
  page += format("<h2>%s</h2><pre>", translate(Text::PageStatus, language)) + escapeHtml(status) + "</pre>\n";
  page += format(
      "<form method=\"post\" action=\"/command\"><label>%s<input name=\"command\" value=\"help\">"
      "</label><button>OK</button></form>\n",
      translate(Text::PageCommand, language));
  page += format("<h2>%s</h2><form method=\"post\" action=\"/settings\"><p>%s</p>\n",
                 translate(Text::PageSettings, language), translate(Text::PageHint, language));
  for (const SettingField& field : settingFields()) {
    if (isCalibration(field)) page += std::string("<b>") + field.key + "</b>";
    page += renderField(settings, field, language);
  }
  return page + format("<button>%s</button></form></body></html>", translate(Text::PageSave, language));
}

std::string applyForm(Settings& settings, const FormValues& form) {
  Settings changed = settings;
  std::string errors;
  for (const SettingField& field : settingFields()) {
    const auto found = form.find(field.key);
    if (found == form.end() || found->second == settingValue(settings, field)) continue;
    if (found->second.empty() && field.is_secret) continue;
    const SettingError error = changeSetting(changed, field.key, found->second);
    if (error == SettingError::None) continue;
    errors += std::string(field.key) + ": " + describeError(error, field.key, settings.languageCode()) + "\n";
  }
  if (errors.empty()) settings = changed;
  return errors;
}

}  // namespace bedwise
