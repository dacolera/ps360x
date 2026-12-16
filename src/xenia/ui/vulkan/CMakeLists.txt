add_library(xenia-ui-vulkan STATIC)
xe_platform_sources(xenia-ui-vulkan ${CMAKE_CURRENT_SOURCE_DIR})
xe_platform_sources(xenia-ui-vulkan ${CMAKE_CURRENT_SOURCE_DIR}/functions)
xe_shader_rules_spirv(xenia-ui-vulkan ${CMAKE_CURRENT_SOURCE_DIR}/../shaders)
target_include_directories(xenia-ui-vulkan PRIVATE
  ${PROJECT_SOURCE_DIR}/third_party/Vulkan-Headers/include
  ${PROJECT_SOURCE_DIR}/third_party/glslang
)
target_link_libraries(xenia-ui-vulkan PUBLIC xenia-base xenia-ui)
xe_target_defaults(xenia-ui-vulkan)

if(XENIA_BUILD_MISC)
  # Vulkan window demo
  add_executable(xenia-ui-window-vulkan-demo)
  target_sources(xenia-ui-window-vulkan-demo PRIVATE
    ${PROJECT_SOURCE_DIR}/src/xenia/ui/windowed_app_main_posix.cc)
  target_sources(xenia-ui-window-vulkan-demo PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/../window_demo.cc
    ${CMAKE_CURRENT_SOURCE_DIR}/vulkan_window_demo.cc
  )
  target_include_directories(xenia-ui-window-vulkan-demo PRIVATE
    ${PROJECT_SOURCE_DIR}/third_party/Vulkan-Headers/include
  )
  # xenia-gpu and xenia-ui call into the kernel, memory and HID code, so the
  # tool needs the same libraries as the trace dump.
  target_link_libraries(xenia-ui-window-vulkan-demo PRIVATE
    xenia-apu xenia-apu-nop xenia-base xenia-core xenia-cpu
    xenia-cpu-backend-x64 xenia-gpu xenia-gpu-vulkan xenia-hid xenia-hid-nop
    xenia-kernel xenia-patcher xenia-ui xenia-ui-vulkan xenia-vfs
    aes_128 capstone fmt glslang-spirv imgui libavcodec libavutil mspack snappy
    xxhash
  )
  target_link_libraries(xenia-ui-window-vulkan-demo PRIVATE X11 xcb X11-xcb)
  xe_target_defaults(xenia-ui-window-vulkan-demo)
endif()
