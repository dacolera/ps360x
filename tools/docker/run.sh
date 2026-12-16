#!/usr/bin/env bash
# Runs a command inside the ps360x build image, from the repository root, as
# the calling user. The image is built (or reused from Docker's cache) from
# tools/docker/Dockerfile and tagged with a hash of that file, so a change to
# the Dockerfile always gets a fresh image.
#
#   tools/docker/run.sh ./xenia-build.py build
#   tools/docker/run.sh ./xenia-build.py test --config=Debug
#
# PS360X_CCACHE_DIR picks the host directory for the compiler cache
# (default: ~/.cache/ps360x-ccache).
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
dockerfile="${root}/tools/docker/Dockerfile"
tag="ps360x-env:$(sha256sum "${dockerfile}" | cut -c1-12)"

if ! docker image inspect "${tag}" >/dev/null 2>&1; then
  echo "Building ${tag} from tools/docker/Dockerfile..." >&2
  docker build -q -t "${tag}" -f "${dockerfile}" "${root}/tools/docker" >&2
fi

ccache_dir="${PS360X_CCACHE_DIR:-${HOME}/.cache/ps360x-ccache}"
mkdir -p "${ccache_dir}"

tty_flags=()
if [ -t 0 ] && [ -t 1 ]; then
  tty_flags=(-it)
fi

exec docker run --rm "${tty_flags[@]}" \
  -u "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  -e CCACHE_DIR=/ccache \
  -e CCACHE_MAXSIZE="${CCACHE_MAXSIZE:-20G}" \
  -v "${ccache_dir}:/ccache" \
  -v "${root}:${root}" \
  -w "${root}" \
  "${tag}" \
  bash -c 'git config --global --add safe.directory "*" && exec "$@"' bash "$@"
