/**
 ******************************************************************************
 * Xenia : Xbox 360 Emulator Research Project                                 *
 ******************************************************************************
 * Copyright 2020 Ben Vanik. All rights reserved.                             *
 * Released under the BSD license - see LICENSE in the root for more details. *
 ******************************************************************************
 */

#include "xenia/base/string.h"

#include <cstring>

#include "xenia/base/platform.h"

#include <strings.h>

// https://github.com/nemtrif/utfcpp/issues/85
#include "third_party/utfcpp/source/utf8.h"

namespace utfcpp = utf8;

namespace xe {

int xe_strcasecmp(const char* string1, const char* string2) {
  return strcasecmp(string1, string2);
}

int xe_strncasecmp(const char* string1, const char* string2, size_t count) {
  return strncasecmp(string1, string2, count);
}

char* xe_strdup(const char* source) { return strdup(source); }

std::string to_utf8(const std::u16string_view source) {
  return utfcpp::utf16to8(source);
}

std::u16string to_utf16(const std::string_view source) {
  return utfcpp::utf8to16(source);
}

std::string utf8_to_win1252(const std::string_view source) {
  // TODO: Use iconv on POSIX.
  std::string output_str(source);
  return output_str;
}

std::string win1252_to_utf8(const std::string_view source) {
  // TODO: Use iconv on POSIX.
  std::string output_str(source);
  return output_str;
}

}  // namespace xe
