# Building

ps360x builds on one host only: **Linux on x86-64, with Vulkan.** There is no
Windows, macOS, Android or ARM64 build (see the README for why). The PS5 build
will come in through its own toolchain file.

Always run your system updater before building and make sure you have the
latest Vulkan drivers.

## Commands

```sh
git clone https://github.com/dacolera/ps360x.git
cd ps360x
./xb setup

# Build on command line (add --config=release for release):
./xb build

# Pull latest changes, rebase, update submodules, and run cmake configure:
./xb pull

# Run cmake configure and open CLion:
./xb devenv

# Run cmake configure to regenerate the build files in build/
./xb configure

# Format code to the style guide:
./xb format

# Check for lint errors with clang-format:
./xb lint

# Build and run the unit tests (level N0 of the regression protection):
./xb test

# Generate the SPIR-V shader headers after changing a shader:
./xb buildshaders
```

Outputs go to `build/bin/Linux/<Config>/`.

## Building inside Docker

`tools/docker/run.sh` runs any command inside the build image defined by
`tools/docker/Dockerfile` (Ubuntu 24.04, Clang 20, the Vulkan SDK and every
library below), as your own user and from the repository root. The image is
built on first use and rebuilt whenever the Dockerfile changes. The compiler
cache lives in `~/.cache/ps360x-ccache` (set `PS360X_CCACHE_DIR` to move it).

```sh
tools/docker/run.sh ./xenia-build.py setup --skip-deps
tools/docker/run.sh ./xenia-build.py build --config=release
tools/docker/run.sh ./xenia-build.py test
```

CI runs the same image on a self-hosted runner, so a local result matches
the CI one.

## Toolchain and dependencies

The build script uses Clang 19 or newer, and CI builds with Clang 20. GCC while
it should work in theory, is not easily interchangeable right now.

Clang builds against the system's GCC C++ standard library (libstdc++), which
must support C++20 `<format>`. That needs libstdc++ from GCC 13 or newer, so
distributions with an older default GCC, such as Debian 12 or Ubuntu 22.04,
can't build Xenia with their default toolchain. CI builds on Ubuntu 24.04.

* Normal building via `xb build` uses CMake+Ninja.
* Environment variables:
  Name  | Default Value
  ----- | -------------
  `CC`  | `clang`
  `CXX` | `clang++`

<!--* [CodeLite](https://codelite.org) is supported. `xb devenv` will generate a workspace and attempt to open it. Your distribution's version may be out of date so check their website.
* [CLion](https://www.jetbrains.com/clion/) can open the project folder directly, since the build is CMake-based. If `clion` is available inside `$PATH`, `xb devenv` will start it.-->

The build uses Clang 20. When `clang-20` is installed `xb` configures
with it, otherwise with plain `clang`. Set `CC`/`CXX` to pick another
compiler. If your distribution doesn't ship Clang 20, it's available from
[apt.llvm.org](https://apt.llvm.org).

You will also need some development libraries. `xb setup` installs whichever
of them are missing through apt-get, dnf or pacman. Pass `--skip-deps` to
skip this. To install them by hand on an Ubuntu system:

```sh
sudo apt-get install build-essential pkg-config cmake ninja-build mesa-vulkan-drivers libc++-dev libc++abi-dev libgtk-3-dev liblz4-dev libudev-dev libasound2-dev libpulse-dev libpipewire-0.3-dev libvulkan-dev libx11-xcb-dev libxcb1-dev libfontconfig-dev spirv-tools glslang-tools clang-20 lld-20 llvm-20
```

SDL3 is taken from the system when it is installed (`libsdl3-dev`, Ubuntu 25.04
or newer), and built from `third_party/SDL3` otherwise. That build needs the
ALSA, PulseAudio and PipeWire development packages above for sound, and
`libudev-dev` for controller hotplug.

In addition, you will need up to date Vulkan libraries and drivers for your hardware, which most distributions have in their standard repositories nowadays.

**Vulkan SDK (for shader compilation)**

The build uses `spirv-opt` and `glslangValidator` for shader compilation. Check
if your system version is recent enough:

```sh
spirv-opt --version
```

If the version is older than 2026.1, the system `spirv-tools` package will not
support all required options (e.g. `--canonicalize-ids`). In that case, install
the [Vulkan SDK from LunarG](https://vulkan.lunarg.com/sdk/home) and set
`VULKAN_SDK` so the build picks up the correct tools:

```sh
wget -qO vulkan-sdk.tar.xz https://sdk.lunarg.com/sdk/download/latest/linux/vulkan-sdk.tar.xz
mkdir -p ~/vulkan-sdk
tar -xf vulkan-sdk.tar.xz -C ~/vulkan-sdk
rm vulkan-sdk.tar.xz
export VULKAN_SDK=$HOME/vulkan-sdk/$(ls ~/vulkan-sdk)/x86_64
export PATH="$VULKAN_SDK/bin:$PATH"
```

Add the `export` lines to your shell profile to persist them across sessions.

## Debugging

By default logs are written to a file with the name of the executable. You can
override this with `--log_file=log.txt`.

To look at the JIT'ed code (available around 0xA0000000) pass
`--emit_source_annotations` to get helpful spacers/movs in the disassembly.

## Running

To make life easier you can set the program startup arguments in your IDE to something like `--log_file=stdout /path/to/Default.xex` to log to console rather than a file and start up the emulator right away.
