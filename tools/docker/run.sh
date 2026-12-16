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
# (default: ~/.cache/ps360x-ccache). PS360X_CANARY_DIR and PS360X_GAMES_DIR
# are passed through and mounted, for tools/canary.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
dockerfile="${root}/tools/docker/Dockerfile"
binutils="${root}/third_party/binutils"
# The tag follows everything the image is built from.
tag="ps360x-env:$(cat "${dockerfile}" "${binutils}/binutils-2.24-vmx128.patch" |
  sha256sum | cut -c1-12)"

if ! docker image inspect "${tag}" >/dev/null 2>&1; then
  echo "Building ${tag} from tools/docker/Dockerfile..." >&2
  docker build -q -t "${tag}" -f "${dockerfile}" \
    --build-context binutils="${binutils}" "${root}/tools/docker" >&2
fi

ccache_dir="${PS360X_CCACHE_DIR:-${HOME}/.cache/ps360x-ccache}"
mkdir -p "${ccache_dir}"

# The canary trace and game directories (see tools/canary) are mounted at the
# same path when set, so the paths given in them work inside the container.
extra=()
for var in PS360X_CANARY_DIR PS360X_GAMES_DIR; do
  dir="${!var:-}"
  if [ -n "${dir}" ] && [ -d "${dir}" ]; then
    extra+=(-e "${var}=${dir}" -v "${dir}:${dir}")
  fi
done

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
  "${extra[@]}" \
  -w "${root}" \
  "${tag}" \
  bash -c 'git config --global --add safe.directory "*" && exec "$@"' bash "$@"
