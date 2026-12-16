/**
 ******************************************************************************
 * Xenia : Xbox 360 Emulator Research Project                                 *
 ******************************************************************************
 * Copyright 2022 Ben Vanik. All rights reserved.                             *
 * Released under the BSD license - see LICENSE in the root for more details. *
 ******************************************************************************
 */

#include "xenia/base/host_thread_context.h"

#include "xenia/base/assert.h"
#include "xenia/base/platform.h"
#include "xenia/base/string_util.h"

namespace xe {

// NOTE: this order matches 1:1 with the HostRegister enums.
static const char* kRegisterNames[] = {
    "rip",   "eflags", "rax",   "rcx",   "rdx",   "rbx",   "rsp",
    "rbp",   "rsi",    "rdi",   "r8",    "r9",    "r10",   "r11",
    "r12",   "r13",    "r14",   "r15",   "xmm0",  "xmm1",  "xmm2",
    "xmm3",  "xmm4",   "xmm5",  "xmm6",  "xmm7",  "xmm8",  "xmm9",
    "xmm10", "xmm11",  "xmm12", "xmm13", "xmm14", "xmm15",
};

const char* HostThreadContext::GetRegisterName(HostRegister reg) {
  return kRegisterNames[int(reg)];
}

std::string HostThreadContext::GetStringFromValue(HostRegister reg,
                                                  bool hex) const {
  switch (reg) {
    case X64Register::kRip:
      return hex ? string_util::to_hex_string(rip) : std::to_string(rip);
    case X64Register::kEflags:
      return hex ? string_util::to_hex_string(eflags) : std::to_string(eflags);
    default:
      if (reg >= X64Register::kIntRegisterFirst &&
          reg <= X64Register::kIntRegisterLast) {
        auto value =
            int_registers[int(reg) - int(X64Register::kIntRegisterFirst)];
        return hex ? string_util::to_hex_string(value) : std::to_string(value);
      } else if (reg >= X64Register::kXmm0 && reg <= X64Register::kXmm15) {
        auto value = xmm_registers[int(reg) - int(X64Register::kXmm0)];
        return hex ? string_util::to_hex_string(value) : xe::to_string(value);
      } else {
        assert_unhandled_case(reg);
        return std::string();
      }
  }
}

}  // namespace xe
