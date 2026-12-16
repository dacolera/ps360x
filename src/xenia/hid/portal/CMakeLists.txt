add_library(xenia-hid-portal STATIC
  ${CMAKE_CURRENT_SOURCE_DIR}/portal.h
  ${CMAKE_CURRENT_SOURCE_DIR}/portal.cc
)

# hardware_portal.{h,cc} (the USB portal through libusb) only ever built on
# Windows upstream; it stays out until it is brought up on Linux.
xe_target_defaults(xenia-hid-portal)
