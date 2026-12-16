#!/usr/bin/env python3
"""Core symbol check (level N1 of the regression protection, see README.md).

The PS5 port replaces the platform layer (xenia-base, xenia-ui and
xenia-ui-vulkan) and keeps the emulation core as it is. That only works if
the core reaches the operating system through the platform layer. This
check lists the symbols the core libraries leave undefined and resolves
each one against the libraries the core may use: the platform layer, the
other core libraries and the plain third party libraries. Whatever is left
comes from outside, and must be in tools/check_core_allowlist.tsv: as C
and C++ runtime the PS5 also has, as a known debt (an operating system
call the port still has to move behind the platform layer), or as inert
(referenced by third party headers on a path the core never takes).

The check fails on a symbol that is in none of them, and on a debt or an
inert entry that is no longer referenced, so those lists only shrink. It reads the Release static
libraries, so build that configuration first:

  tools/docker/run.sh tools/check_core.py
"""

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWLIST = os.path.join(ROOT, "tools", "check_core_allowlist.tsv")

# The emulation core: what the PS5 port keeps unchanged.
CORE = [
    "xenia-core", "xenia-cpu", "xenia-cpu-backend-x64", "xenia-kernel",
    "xenia-vfs", "xenia-gpu", "xenia-gpu-vulkan", "xenia-apu", "xenia-apu-nop",
    "xenia-hid", "xenia-hid-nop", "xenia-patcher",
]
# What the core may call besides itself: the platform layer, which the port
# replaces, and third party code with no operating system dependencies.
PLATFORM = ["xenia-base", "xenia-ui", "xenia-ui-vulkan"]
THIRD_PARTY = [
    "aes_128", "capstone", "fmt", "glslang-spirv", "imgui", "libavcodec", "libavformat",
    "libavutil", "mspack", "pugixml", "snappy", "xxhash", "zarchive",
    "zlib-ng", "zstd",
]


def nm(tool, archive, *flags):
    out = subprocess.run([tool, *flags, archive], capture_output=True, text=True,
                         check=True).stdout
    return out.splitlines()


def undefined(tool, archive):
    """{symbol: set of object files that leave it undefined}."""
    result = {}
    for line in nm(tool, archive, "-A", "-u", "--no-weak"):
        # libxenia-cpu.a:foo.cc.o:          U symbol
        match = re.match(r"^[^:]+:([^:]+):\s+U\s+(\S+)$", line)
        if match:
            result.setdefault(match.group(2), set()).add(match.group(1))
    return result


def defined(tool, archive):
    symbols = set()
    for line in nm(tool, archive, "--defined-only"):
        parts = line.split()
        if len(parts) >= 3:
            symbols.add(parts[2])
    return symbols


def read_allowlist():
    """runtime symbols, runtime prefixes of demangled names, {symbol: kind}
    for the debts and the inert references."""
    runtime, runtime_prefixes, tracked = set(), [], {}
    with open(ALLOWLIST, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            fields = line.split("\t")
            kind, symbol = fields[0], fields[1]
            if kind == "runtime":
                runtime.add(symbol)
            elif kind == "runtime-prefix":
                runtime_prefixes.append(symbol)
            elif kind in ("debt", "inert"):
                tracked[symbol] = kind
            else:
                sys.exit(f"{ALLOWLIST}:{number}: unknown kind '{kind}'")
    return runtime, tuple(runtime_prefixes), tracked


def demangle(tool, symbols):
    if not symbols:
        return {}
    out = subprocess.run([tool], input="\n".join(symbols), capture_output=True,
                         text=True, check=True).stdout.splitlines()
    return dict(zip(symbols, out))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default="Release")
    parser.add_argument("--nm", default="llvm-nm-20")
    parser.add_argument("--cxxfilt", default="llvm-cxxfilt-20")
    args = parser.parse_args()

    lib_dir = os.path.join(ROOT, "build", "obj", "Linux", args.config)

    def archive(name):
        path = os.path.join(lib_dir, f"lib{name}.a")
        if not os.path.exists(path):
            sys.exit(f"{path} not found: build the {args.config} configuration first.")
        return path

    needed = {}
    for name in CORE:
        for symbol, objects in undefined(args.nm, archive(name)).items():
            needed.setdefault(symbol, set()).update(f"{name}/{o}" for o in objects)
    available = set()
    for name in CORE + PLATFORM + THIRD_PARTY:
        available |= defined(args.nm, archive(name))
    external = {s: o for s, o in needed.items() if s not in available}

    runtime, runtime_prefixes, tracked = read_allowlist()
    names = demangle(args.cxxfilt, sorted(external))
    unknown = sorted(s for s in external
                     if s not in runtime and s not in tracked
                     and not names[s].startswith(runtime_prefixes))
    paid = sorted(s for s in tracked if s not in external)

    if unknown:
        print("The core calls outside the platform layer:")
        for symbol in unknown:
            print(f"  {names[symbol]}  ({', '.join(sorted(external[symbol]))})")
        print("Call it through xenia-base (or xenia-ui) instead. If it is plain C or"
              " C++ runtime that the PS5 also has, add it to"
              " tools/check_core_allowlist.tsv as runtime.")
    if paid:
        print("Entries of tools/check_core_allowlist.tsv that the core no longer"
              " references; remove them:")
        for symbol in paid:
            print(f"  {tracked[symbol]}  {symbol}")
    open_debt = sorted(s for s in tracked if s in external and tracked[s] == "debt")
    inert = sorted(s for s in tracked if s in external and tracked[s] == "inert")
    print(f"core check: {len(external)} external symbols, {len(open_debt)} known debts"
          f" ({', '.join(open_debt)}), {len(inert)} inert ({', '.join(inert)})")
    return 1 if unknown or paid else 0


if __name__ == "__main__":
    sys.exit(main())
