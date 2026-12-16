cmake_minimum_required(VERSION 3.20)
project(xenia LANGUAGES C CXX)

# ps360x builds for one host only: Linux on x86-64 with Vulkan. The PS5 target
# (FreeBSD-based, also x86-64) will come in through its own toolchain file.
if(NOT CMAKE_SYSTEM_NAME STREQUAL "Linux")
  message(FATAL_ERROR "ps360x only builds on Linux (got ${CMAKE_SYSTEM_NAME}).")
endif()
if(NOT CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64|amd64")
  message(FATAL_ERROR
    "ps360x only builds for x86-64 (got ${CMAKE_SYSTEM_PROCESSOR}).")
endif()
if(MSVC)
  message(FATAL_ERROR "ps360x builds with Clang, not MSVC.")
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)

# The CPU backend is the x64 JIT; the a64 one was removed with ARM support.
set(XE_TARGET_X86_64 TRUE)
set(XE_TARGET_AARCH64 FALSE)

# Options
option(XENIA_BUILD_TESTS "Build test suites" OFF)
option(XENIA_BUILD_MISC "Build misc subprojects (trace viewers, shader compiler, vfs-dump, demos)" OFF)
option(XENIA_ENABLE_GPU_TRACE "Enable GPU trace capture in Release" OFF)

if(XENIA_ENABLE_GPU_TRACE)
  add_compile_definitions(XE_OPTION_GPU_TRACE=1)
endif()

# Toggle profiler
add_compile_definitions(XE_OPTION_PROFILING=0)
add_compile_definitions(XE_OPTION_PROFILING_UI=0)

if(XENIA_BUILD_TESTS)
  enable_testing()
  include(${PROJECT_SOURCE_DIR}/third_party/catch/contrib/Catch.cmake)
endif()

# Multi-config generators (VS, Ninja Multi-Config)
get_property(_is_multi_config GLOBAL PROPERTY GENERATOR_IS_MULTI_CONFIG)
if(_is_multi_config)
  set(CMAKE_CONFIGURATION_TYPES "Checked;Debug;Release" CACHE STRING "" FORCE)
endif()

# Custom Checked configuration (ASan + debug runtime)
set(CMAKE_C_FLAGS_CHECKED "${CMAKE_C_FLAGS_DEBUG}" CACHE STRING "" FORCE)
set(CMAKE_CXX_FLAGS_CHECKED "${CMAKE_CXX_FLAGS_DEBUG}" CACHE STRING "" FORCE)
set(CMAKE_EXE_LINKER_FLAGS_CHECKED "${CMAKE_EXE_LINKER_FLAGS_DEBUG}" CACHE STRING "" FORCE)
set(CMAKE_SHARED_LINKER_FLAGS_CHECKED "${CMAKE_SHARED_LINKER_FLAGS_DEBUG}" CACHE STRING "" FORCE)
set(CMAKE_STATIC_LINKER_FLAGS_CHECKED "${CMAKE_STATIC_LINKER_FLAGS_DEBUG}" CACHE STRING "" FORCE)

# Platform name for output paths
set(XE_PLATFORM_NAME "Linux")

set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin/${XE_PLATFORM_NAME}")
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin/${XE_PLATFORM_NAME}")
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/obj/${XE_PLATFORM_NAME}")

# Create scratch/ if needed
file(MAKE_DIRECTORY "${PROJECT_SOURCE_DIR}/scratch")

# Python for shader compilation scripts
find_package(Python3 REQUIRED COMPONENTS Interpreter)

# Include helpers
include(cmake/XeniaHelpers.cmake)

# Generate version.h (git branch/commit) in the build directory
include(cmake/XeniaVersion.cmake)

# Global include directories (these apply to all targets via directory scope)
include_directories(
  ${PROJECT_SOURCE_DIR}
  ${PROJECT_SOURCE_DIR}/src
  ${CMAKE_BINARY_DIR}
)
# Third-party headers as SYSTEM to suppress warnings under -Werror
include_directories(SYSTEM
  ${PROJECT_SOURCE_DIR}/third_party
)

# Global defines
add_compile_definitions(
  VULKAN_HPP_NO_TO_STRING
  IMGUI_DISABLE_DEFAULT_FONT_BITMAP  # Keep the vector font for the fallback
  IMGUI_DISABLE_OBSOLETE_FUNCTIONS
  IMGUI_USE_WCHAR32  # Characters above U+FFFF
  USE_CPP17  # Tabulate
)

# Prevent ASan error from ImGUI
add_compile_definitions($<$<NOT:$<CONFIG:Checked>>:IMGUI_USE_STB_SPRINTF>)

# Static library define
add_compile_definitions(_LIB)

# ==============================================================================
# Compiler and linker settings (Clang; GCC builds too, without -Werror)
# ==============================================================================

add_compile_options(-mavx)

# Disable specific warnings for C++
add_compile_options(
  $<$<COMPILE_LANGUAGE:CXX>:-Wno-switch>
  $<$<COMPILE_LANGUAGE:CXX>:-Wno-attributes>
)

# Clang-specific C++ warnings
if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(
    $<$<COMPILE_LANGUAGE:CXX>:-Wno-deprecated-register>
    $<$<COMPILE_LANGUAGE:CXX>:-Wno-deprecated-volatile>
    $<$<COMPILE_LANGUAGE:CXX>:-Wno-deprecated-enum-enum-conversion>
  )

  # Check Clang version for newer warnings
  if(CMAKE_CXX_COMPILER_VERSION VERSION_GREATER_EQUAL 20)
    add_compile_options(
      $<$<COMPILE_LANGUAGE:CXX>:-Wno-deprecated-literal-operator>
      $<$<COMPILE_LANGUAGE:CXX>:-Wno-nontrivial-memcall>
    )
  endif()
  if(CMAKE_CXX_COMPILER_VERSION VERSION_GREATER_EQUAL 21)
    add_compile_options(
      $<$<COMPILE_LANGUAGE:CXX>:-Wno-character-conversion>
    )
  endif()
elseif(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
  # GCC-specific
  add_compile_options(
    $<$<COMPILE_LANGUAGE:CXX>:-Wno-unused-result>
    $<$<COMPILE_LANGUAGE:CXX>:-Wno-volatile>
    $<$<COMPILE_LANGUAGE:CXX>:-Wno-template-id-cdtor>
    $<$<COMPILE_LANGUAGE:CXX>:-Wno-return-type>
    $<$<COMPILE_LANGUAGE:CXX>:-Wno-deprecated>
    -fpermissive  # HACK
  )
  add_link_options(-fpermissive)
  # GCC: do not use -Werror
endif()

# C-specific warnings
add_compile_options(
  $<$<COMPILE_LANGUAGE:C>:-Wno-implicit-function-declaration>
  $<$<COMPILE_LANGUAGE:C>:-Wno-incompatible-pointer-types>
)

# GTK3 via pkg-config
find_package(PkgConfig REQUIRED)
pkg_check_modules(GTK3 REQUIRED gtk+-x11-3.0)
include_directories(${GTK3_INCLUDE_DIRS})
link_directories(${GTK3_LIBRARY_DIRS})
add_compile_options(${GTK3_CFLAGS_OTHER})

# Global Linux libraries
link_libraries(stdc++fs dl lz4 pthread rt)

# Link groups for executables (resolves circular deps)
set(CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS} -Wl,--start-group")
set(CMAKE_CXX_STANDARD_LIBRARIES "${CMAKE_CXX_STANDARD_LIBRARIES} -Wl,--end-group")

# --- Per-configuration flags ---
# Checked
string(APPEND CMAKE_C_FLAGS_CHECKED " -fsanitize=address")
string(APPEND CMAKE_CXX_FLAGS_CHECKED " -fsanitize=address")
string(APPEND CMAKE_EXE_LINKER_FLAGS_CHECKED " -fsanitize=address")
add_compile_definitions(
  $<$<CONFIG:Checked>:DEBUG>
)
add_compile_definitions($<$<CONFIG:Checked>:_GLIBCXX_DEBUG>)

# Debug
add_compile_definitions(
  $<$<CONFIG:Debug>:DEBUG>
  $<$<CONFIG:Debug>:_NO_DEBUG_HEAP=1>
)
add_compile_definitions($<$<CONFIG:Debug>:_GLIBCXX_DEBUG>)

# Release
add_compile_definitions(
  $<$<CONFIG:Release>:NDEBUG>
  $<$<CONFIG:Release>:_NO_DEBUG_HEAP=1>
)
add_compile_options($<$<CONFIG:Release>:-O3>)
# Link-time optimization (use lld and llvm-ar/ranlib to avoid system
# linker/archiver LTO plugin version mismatch with clang's bitcode)
add_compile_options($<$<CONFIG:Release>:-flto=thin>)
add_link_options($<$<CONFIG:Release>:-flto=thin>)
add_link_options($<$<CONFIG:Release>:-fuse-ld=lld>)
# Lets lld reuse the code it generated for unchanged modules in earlier links.
set(XE_THINLTO_CACHE_DIR "" CACHE PATH
    "Directory for lld's ThinLTO cache (empty to disable)")
if(XE_THINLTO_CACHE_DIR)
  add_link_options(
    "$<$<CONFIG:Release>:-Wl,--thinlto-cache-dir=${XE_THINLTO_CACHE_DIR}>"
    "$<$<CONFIG:Release>:-Wl,--thinlto-cache-policy=cache_size_bytes=1g>")
endif()
get_filename_component(XE_COMPILER_REAL_PATH "${CMAKE_CXX_COMPILER}" REALPATH)
get_filename_component(XE_COMPILER_DIR "${XE_COMPILER_REAL_PATH}" DIRECTORY)
string(REGEX MATCH "^[0-9]+" XE_COMPILER_MAJOR "${CMAKE_CXX_COMPILER_VERSION}")
find_program(LLVM_AR NAMES llvm-ar-${XE_COMPILER_MAJOR} llvm-ar
             HINTS "${XE_COMPILER_DIR}")
find_program(LLVM_RANLIB NAMES llvm-ranlib-${XE_COMPILER_MAJOR} llvm-ranlib
             HINTS "${XE_COMPILER_DIR}")
if(LLVM_AR)
  set(CMAKE_AR "${LLVM_AR}" CACHE FILEPATH "" FORCE)
endif()
if(LLVM_RANLIB)
  set(CMAKE_RANLIB "${LLVM_RANLIB}" CACHE FILEPATH "" FORCE)
endif()
# No symbols in release
string(REPLACE "-g" "" CMAKE_C_FLAGS_RELEASE "${CMAKE_C_FLAGS_RELEASE}")
string(REPLACE "-g" "" CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE}")

# ==============================================================================
# Subdirectories
# ==============================================================================
set_property(GLOBAL PROPERTY USE_FOLDERS ON)

# Third-party libraries first (no -Werror applied to these)
set(CMAKE_FOLDER "third_party")
add_subdirectory(third_party)

# Xenia source modules (xe_target_defaults applies -Werror)
set(CMAKE_FOLDER "src")
add_subdirectory(src/xenia)

set(CMAKE_FOLDER "")

