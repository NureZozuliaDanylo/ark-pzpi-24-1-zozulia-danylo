// Web page of the setup mode.
#pragma once

#include <map>
#include <string>

#include "settings.h"

namespace bedwise {

using FormValues = std::map<std::string, std::string>;

std::string escapeHtml(const std::string& text);

// `messages` are the results of the previous action.
std::string renderSetupPage(const Settings& settings, const std::string& status, const std::string& messages);

// Applies all values of the form or none of them. Returns the text of the errors.
std::string applyForm(Settings& settings, const FormValues& form);

}  // namespace bedwise
