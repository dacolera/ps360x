/**
 ******************************************************************************
 * Xenia : Xbox 360 Emulator Research Project                                 *
 ******************************************************************************
 * Copyright 2022 Ben Vanik. All rights reserved.                             *
 * Released under the BSD license - see LICENSE in the root for more details. *
 ******************************************************************************
 */

#include "xenia/base/console_app_main.h"
#include "xenia/base/cvar.h"
#include "xenia/base/literals.h"
#include "xenia/base/logging.h"
#include "xenia/base/math.h"

#include "xenia/base/filesystem.h"
#include "xenia/base/mapped_memory.h"
#include "xenia/base/string.h"
#include "xenia/base/utf8.h"
#include "xenia/kernel/xam/xcontent/xcontent.h"
#include "xenia/vfs/devices/disc_image_device.h"
#include "xenia/vfs/devices/disc_zarchive_device.h"
#include "xenia/vfs/devices/xcontent_container_device.h"
#include "xenia/vfs/devices/xcontent_devices/stfs_container_device.h"
#include "xenia/vfs/devices/xcontent_devices/svod_container_device.h"
#include "xenia/vfs/file.h"
#include "xenia/vfs/virtual_file_system.h"

namespace xe {
namespace vfs {

DEFINE_transient_path(source, "", "Specifies the file to dump from.",
                      "General");

DEFINE_transient_path(dump_path, "",
                      "Specifies the directory to dump files to.", "General");

// Opens an XContent package (STFS or SVOD), the same way the content manager
// mounts one, keeping only what the device needs from the header.
std::unique_ptr<Device> OpenContentPackage(
    const std::filesystem::path& path,
    kernel::xam::XContentContainerHeader& header) {
  using kernel::xam::XContentVolumeType;
  if (std::filesystem::file_size(path) <
      sizeof(kernel::xam::XContentHeader) +
          sizeof(kernel::xam::XContentMetadata)) {
    return nullptr;
  }
  auto package = MappedMemory::Open(path, MappedMemory::Mode::kRead);
  if (!package) {
    return nullptr;
  }
  header = *reinterpret_cast<const kernel::xam::XContentContainerHeader*>(
      package->data());
  if (!header.content_header.is_magic_valid()) {
    return nullptr;
  }
  switch (header.content_metadata.volume_type) {
    case XContentVolumeType::kStfs: {
      const size_t data_offset =
          xe::round_up(header.content_header.header_size,
                       XContentContainerDevice::kBlockSize);
      return std::make_unique<StfsContainerDevice>(
          "", &header.content_metadata.volume_descriptor.stfs,
          package->Slice(data_offset, package->size() - data_offset));
    }
    case XContentVolumeType::kSvod:
      return std::make_unique<SvodContainerDevice>(
          "", path, header.content_metadata.data_file_count,
          &header.content_metadata.volume_descriptor.svod);
    default:
      return nullptr;
  }
}

int vfs_dump_main(const std::vector<std::string>& args) {
  if (cvars::source.empty() || cvars::dump_path.empty()) {
    XELOGE("Usage: {} [source] [dump_path]", args[0]);
    return 1;
  }

  const std::filesystem::path& source = cvars::source;
  const std::string extension =
      xe::utf8::lower_ascii(xe::path_to_utf8(source.extension()));

  // Outlives the device: the STFS and SVOD devices point into it.
  kernel::xam::XContentContainerHeader header = {};
  std::unique_ptr<Device> device;
  if (extension == ".iso" || extension == ".xiso") {
    device = std::make_unique<DiscImageDevice>("", source);
  } else if (extension == ".zar") {
    device = std::make_unique<DiscZarchiveDevice>("", source);
  } else {
    device = OpenContentPackage(source, header);
  }

  if (!device || !device->Initialize()) {
    XELOGE("Failed to open {} as a disc image or an XContent package",
           xe::path_to_utf8(source));
    return 1;
  }

  uint64_t progress = 0;
  return VirtualFileSystem::ExtractDeviceFiles(device.get(), cvars::dump_path,
                                               progress) == X_STATUS_SUCCESS
             ? 0
             : 1;
}

}  // namespace vfs
}  // namespace xe

XE_DEFINE_CONSOLE_APP("xenia-vfs-dump", xe::vfs::vfs_dump_main,
                      "[source] [dump_path]", "source", "dump_path");
