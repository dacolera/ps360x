# src/xenia/app/CMakeLists.txt - Main xenia_canary executable.

add_executable(xenia-app)

set_target_properties(xenia-app PROPERTIES OUTPUT_NAME "xenia_canary")

# Main source
target_sources(xenia-app PRIVATE
  ${CMAKE_CURRENT_SOURCE_DIR}/xenia_main.cc
)

# Other app sources (emulator_window, profile_dialogs, etc.)
xe_platform_sources(xenia-app ${CMAKE_CURRENT_SOURCE_DIR})

# Entry points
target_sources(xenia-app PRIVATE
  ${PROJECT_SOURCE_DIR}/src/xenia/base/main_init_posix.cc
  ${PROJECT_SOURCE_DIR}/src/xenia/ui/windowed_app_main_posix.cc
)
# main_init_posix.cc checks for AVX, so it must run on CPUs without it.
set_source_files_properties(
  ${PROJECT_SOURCE_DIR}/src/xenia/base/main_init_posix.cc
  PROPERTIES COMPILE_OPTIONS "-msse2;-mno-avx"
)

target_compile_definitions(xenia-app PRIVATE
  XBYAK_NO_OP_NAMES
  XBYAK_ENABLE_OMITTED_OPERAND
)

# Core libraries
target_link_libraries(xenia-app PRIVATE
  xenia-apu
  xenia-apu-nop
  xenia-base
  xenia-core
  xenia-cpu
  xenia-gpu
  xenia-gpu-null
  xenia-hid
  xenia-hid-nop
  xenia-kernel
  xenia-patcher
  xenia-ui
  xenia-vfs
  # Third-party
  aes_128
  capstone
  fmt
  discord-rpc
  imgui
  libavcodec
  libavutil
  mspack
  snappy
  xxhash
)

# Vulkan/SPIR-V backend
target_link_libraries(xenia-app PRIVATE
  xenia-gpu-vulkan
  xenia-ui-vulkan
  glslang-spirv
)

target_link_libraries(xenia-app PRIVATE
  xenia-app-discord
  xenia-apu-sdl
  xenia-debug-ui
  xenia-helper-sdl
  xenia-hid-sdl
  xenia-hid-keyboard
)

# CPU backend: the x64 JIT
target_link_libraries(xenia-app PRIVATE xenia-cpu-backend-x64)

# Host libraries
target_link_libraries(xenia-app PRIVATE
  X11
  xcb
  X11-xcb
  SDL3
)

xe_target_defaults(xenia-app)
