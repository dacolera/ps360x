add_library(xenia-base STATIC)
xe_platform_sources(xenia-base ${CMAKE_CURRENT_SOURCE_DIR})
# Exclude console_app_main and main_init files
file(GLOB _base_exclude   "${CMAKE_CURRENT_SOURCE_DIR}/console_app_main_*.cc"
  "${CMAKE_CURRENT_SOURCE_DIR}/main_init_*.cc"
)
get_target_property(_base_srcs xenia-base SOURCES)
if(_base_exclude AND _base_srcs)
  list(REMOVE_ITEM _base_srcs ${_base_exclude})
  set_target_properties(xenia-base PROPERTIES SOURCES "${_base_srcs}")
endif()
target_link_libraries(xenia-base PUBLIC fmt)
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  # Only SDL3's headers: the library is loaded at runtime, see LoadSDL3Library.
  target_include_directories(xenia-base PRIVATE
    ${PROJECT_SOURCE_DIR}/third_party/SDL3/include)
endif()
xe_target_defaults(xenia-base)
# Xbyak never allocates code memory itself: the x64 backend hands it plain
# memory and copies the generated code into the code cache, which xenia-base
# allocates. Public, so every file that includes xbyak.h sees the same
# CodeArray.
target_compile_definitions(xenia-base PUBLIC XBYAK_DONT_USE_MMAP_ALLOCATOR)
xe_version_h_sources(xenia-base)

if(XENIA_BUILD_TESTS)
  set(CMAKE_FOLDER "tests")
  add_subdirectory(testing)
endif()
