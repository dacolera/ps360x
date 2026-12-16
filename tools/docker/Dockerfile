# Build environment for ps360x: Ubuntu 24.04, Clang 20, the Linux libraries
# the build needs and the LunarG Vulkan SDK (for spirv-opt and glslang).
#
# CI and local builds both run inside this image through tools/docker/run.sh,
# so a result on the developer's machine matches the one in CI.
FROM ubuntu:24.04
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates wget gnupg lsb-release software-properties-common git python3 \
      build-essential pkg-config cmake ninja-build ccache \
      libc++-dev libc++abi-dev libgtk-3-dev liblz4-dev libudev-dev libasound2-dev \
      libpulse-dev libpipewire-0.3-dev libvulkan-dev libx11-xcb-dev libxcb1-dev \
      libfontconfig-dev xz-utils \
      mesa-vulkan-drivers xvfb xauth procps python3-pil \
 && wget -qO- https://apt.llvm.org/llvm-snapshot.gpg.key > /etc/apt/trusted.gpg.d/apt.llvm.org.asc \
 && add-apt-repository -y "deb https://apt.llvm.org/noble/ llvm-toolchain-noble-20 main" \
 && apt-get update && apt-get install -y --no-install-recommends clang-20 lld-20 llvm-20 clang-format-20 \
 && rm -rf /var/lib/apt/lists/*
RUN wget -qO /tmp/vk.tar.xz https://sdk.lunarg.com/sdk/download/latest/linux/vulkan-sdk.tar.xz \
 && mkdir -p /opt/vulkan-sdk && tar -xf /tmp/vk.tar.xz -C /opt/vulkan-sdk && rm /tmp/vk.tar.xz \
 && ln -s /opt/vulkan-sdk/$(ls /opt/vulkan-sdk) /opt/vulkan-sdk/current
ENV VULKAN_SDK=/opt/vulkan-sdk/current/x86_64 \
    PATH=/opt/vulkan-sdk/current/x86_64/bin:$PATH \
    CC=clang-20 CXX=clang++-20
