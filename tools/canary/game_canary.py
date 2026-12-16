#!/usr/bin/env python3
"""Game canary (level N3 of the regression protection, see README.md).

Boots each title of tests/canary/game_titles.tsv without input, under Xvfb, on
the host GPU when tools/docker/run.sh mounted one (lavapipe otherwise, or with
--gpu lavapipe), with the guest clock fixed to the same date, and saves the guest
output at the listed frames (cvars canary_frames and canary_output). Each
title ends in one status:

  ok       reached the last frame with a picture that changes
  black    reached the last frame, but the last picture is black
  frozen   reached the last frame, but the last two pictures are identical
  crash    the emulator exited before the last frame
  hang     the guest stopped presenting frames (no progress for --stall s)
  slow     still presenting frames when --timeout ran out

Emulation is multithreaded and timed by the host clock, so the pictures are
not repeatable bit for bit; only the status is compared with
tests/canary/game_baseline.tsv, which records the GPU it was made on. A
title whose status differs from the baseline runs once more, alone, after the
batch: if the second run matches, it is "unsteady" and
does not fail; otherwise it is a REGRESSION (or an improvement, when the
baseline status was not ok). A perceptual hash of the last picture is kept
for triage only.

  tools/docker/run.sh tools/canary/game_canary.py run
  tools/docker/run.sh tools/canary/game_canary.py run --update-baseline

Games are looked up in PS360X_GAMES_DIR, like the GPU canary.
"""

import argparse
import concurrent.futures
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TITLES = os.path.join(ROOT, "tests", "canary", "game_titles.tsv")
BASELINE = os.path.join(ROOT, "tests", "canary", "game_baseline.tsv")
LAVAPIPE_ICD = "/usr/share/vulkan/icd.d/lvp_icd.json"
GUEST_DATE = "2010-01-01"


def read_titles():
    titles = []
    with open(TITLES, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            title_id, frames, name = line.split("\t", 2)
            titles.append((title_id.upper(), [int(x) for x in frames.split(",")], name))
    return titles


def read_baseline():
    """({title_id: status}, the GPU the baseline was made on or None)."""
    baseline = {}
    gpu = None
    if os.path.exists(BASELINE):
        with open(BASELINE, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line.startswith("# gpu: "):
                    gpu = line[len("# gpu: "):]
                if not line or line.startswith("#"):
                    continue
                title_id, status = line.split("\t")[:2]
                baseline[title_id] = status
    return baseline, gpu


def write_baseline(baseline, names, gpu):
    with open(BASELINE, "w", encoding="utf-8") as f:
        f.write("# Game canary (N3) baseline: the status each title reaches.\n")
        f.write("# Regenerate with: tools/docker/run.sh tools/canary/game_canary.py"
                " run --update-baseline\n")
        f.write("# Some titles render differently on another GPU or driver, so the\n")
        f.write("# baseline records the one it was made on.\n")
        f.write(f"# gpu: {gpu}\n")
        f.write("# title_id\tstatus\tname\n")
        for title_id in sorted(baseline):
            f.write(f"{title_id}\t{baseline[title_id]}\t{names.get(title_id, '')}\n")


def find_package(games_dir, title_id):
    for path in sorted(glob.glob(os.path.join(games_dir, "*", title_id, "00007000", "*"))):
        if os.path.isfile(path):
            return path
    return None


def luma(png_path):
    from PIL import Image
    with Image.open(png_path) as image:
        return image.convert("L")


def is_black(png_path):
    return luma(png_path).getextrema()[1] <= 8


def same_picture(a_path, b_path):
    from PIL import ImageChops
    a = luma(a_path)
    b = luma(b_path)
    return a.size == b.size and ImageChops.difference(a, b).getbbox() is None


def dhash(png_path):
    """64-bit difference hash, for spotting a different screen at a glance."""
    from PIL import Image
    small = luma(png_path).resize((9, 8), Image.BILINEAR)
    pixels = list(small.getdata())
    value = 0
    for row in range(8):
        for col in range(8):
            value = (value << 1) | (pixels[row * 9 + col] > pixels[row * 9 + col + 1])
    return f"{value:016x}"


def read_progress(out_dir):
    try:
        with open(os.path.join(out_dir, "progress"), encoding="utf-8") as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def gpu_env(gpu):
    """Environment for the emulator: the host GPU that tools/docker/run.sh
    mounted, or lavapipe."""
    env = dict(os.environ)
    host_icd = os.environ.get("PS360X_HOST_VK_ICD")
    if gpu == "host" and not host_icd:
        sys.exit("--gpu host: tools/docker/run.sh found no host GPU to mount.")
    if gpu != "lavapipe" and host_icd:
        env["VK_ICD_FILENAMES"] = host_icd
        libs = os.environ.get("PS360X_HOST_GPU_LIBS", "")
        env["LD_LIBRARY_PATH"] = ":".join(
            p for p in (libs, env.get("LD_LIBRARY_PATH", "")) if p)
    else:
        env["VK_ICD_FILENAMES"] = LAVAPIPE_ICD
    env.setdefault("XDG_RUNTIME_DIR", tempfile.gettempdir())
    return env


def gpu_name(env):
    """Device and driver of the Vulkan ICD in env, as vulkaninfo reports them."""
    try:
        out = subprocess.run(["vulkaninfo", "--summary"], env=env, capture_output=True,
                             text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    name = info = ""
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("deviceName") and not name:
            name = line.split("=", 1)[1].strip()
        elif line.startswith("driverInfo") and not info:
            info = line.split("=", 1)[1].strip()
    return f"{name}; {info}" if name else "unknown"


def boot(app, package, frames, out_dir, timeout, stall, env):
    """Returns (status, seconds, last frame reached)."""
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir)
    work = tempfile.mkdtemp(prefix="game-canary-")
    cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x720x24", app,
           "--headless=true", "--apu=nop", "--discord=false",
           f"--guest_start_date={GUEST_DATE}",
           "--canary_frames=" + ",".join(str(f) for f in frames),
           f"--canary_output={out_dir}", f"--log_file={os.path.join(out_dir, 'log.txt')}",
           package]
    start = time.monotonic()
    proc = subprocess.Popen(cmd, cwd=work, env=env, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)
    last_progress = 0
    last_change = start
    status = None
    while True:
        try:
            returncode = proc.wait(timeout=5)
            break
        except subprocess.TimeoutExpired:
            pass
        now = time.monotonic()
        progress = read_progress(out_dir)
        if progress != last_progress:
            last_progress = progress
            last_change = now
        if now - last_change > stall:
            status = "hang"
        elif now - start > timeout:
            status = "slow"
        if status:
            # xvfb-run, Xvfb and the emulator share the session.
            os.killpg(proc.pid, 9)
            proc.wait()
            break
    seconds = time.monotonic() - start
    shutil.rmtree(work, ignore_errors=True)

    last = os.path.join(out_dir, f"{frames[-1]}.png")
    if status is None:
        if returncode != 0 or not os.path.exists(last):
            status = "crash"
        elif is_black(last):
            status = "black"
        elif len(frames) > 1 and same_picture(
                os.path.join(out_dir, f"{frames[-2]}.png"), last):
            status = "frozen"
        else:
            status = "ok"
    return status, seconds, max(last_progress, read_progress(out_dir))


def run_title(app, games_dir, out_root, title, args, env):
    """First boot of a title. Returns its row, verdict still the status."""
    title_id, frames, name = title
    package = find_package(games_dir, title_id)
    if not package:
        return [title_id, "missing", "", "package not found", 0.0, "missing"]
    out_dir = os.path.join(out_root, title_id)
    status, seconds, reached = boot(app, package, frames, out_dir, args.timeout,
                                    args.stall, env)
    note = f"frame {reached}" if status in ("hang", "slow", "crash") else ""
    last = os.path.join(out_dir, f"{frames[-1]}.png")
    picture = dhash(last) if os.path.exists(last) else ""
    return [title_id, status, picture, note, seconds, status]


def retry_title(app, games_dir, out_root, title, expected, row, args, env):
    """Boots a title whose status differs from the baseline once more and
    decides its verdict. Retries run one at a time after the batch, so a
    status that came from the load of the batch does not come back."""
    title_id, frames, name = title
    status = row[5]
    package = find_package(games_dir, title_id)
    again, more, _ = boot(app, package, frames,
                          os.path.join(out_root, title_id) + ".retry",
                          args.timeout, args.stall, env)
    row[4] += more
    if again == expected:
        row[1], row[3] = "unsteady", f"{status} then {again}"
    elif expected == "ok":
        row[1], row[3] = "REGRESSION", f"was ok, now {status} and {again}"
    else:
        row[1] = "improved" if again == "ok" and status == "ok" else "changed"
        row[3] = f"was {expected}, now {status} and {again}"


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--games-dir", help="Overrides PS360X_GAMES_DIR.")
    parser.add_argument("--config", default="Release")
    parser.add_argument("--out", default="build/canary/game")
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=900,
                        help="Seconds per title before it counts as slow.")
    parser.add_argument("--stall", type=int, default=120,
                        help="Seconds without a new frame before it counts as a hang.")
    parser.add_argument("--only", nargs="*", help="Title IDs.")
    parser.add_argument("--gpu", choices=["auto", "host", "lavapipe"], default="auto",
                        help="auto (default) uses the host GPU when tools/docker/run.sh"
                        " mounted one, and lavapipe otherwise.")
    parser.add_argument("--update-baseline", action="store_true",
                        help="Record the statuses of this run as the baseline.")
    args = parser.parse_args()

    games_dir = args.games_dir or os.environ.get("PS360X_GAMES_DIR")
    if not games_dir:
        sys.exit("Set PS360X_GAMES_DIR (or --games-dir) to the games directory.")
    app = os.path.join(ROOT, "build", "bin", "Linux", args.config, "xenia_canary")
    if not os.path.exists(app):
        sys.exit(f"{app} not found: build the {args.config} configuration first.")
    out_root = os.path.abspath(args.out)
    os.makedirs(out_root, exist_ok=True)

    only = {t.upper() for t in args.only} if args.only else None
    titles = [t for t in read_titles() if not only or t[0] in only]
    names = {t[0]: t[2] for t in read_titles()}
    baseline, baseline_gpu = read_baseline()

    env = gpu_env(args.gpu)
    gpu = gpu_name(env)
    print(f"gpu: {gpu}", flush=True)
    if baseline_gpu and baseline_gpu != gpu and not args.update_baseline:
        print(f"warning: the baseline was made on '{baseline_gpu}'; a title can"
              " render differently here.", flush=True)

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(run_title, app, games_dir, out_root, t, args, env): t[0]
                   for t in titles}
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            results[row[0]] = row
            print(f"{row[0]}  {row[1]:<10}  {row[4]:6.0f}s  {row[3]}", flush=True)

    if not args.update_baseline:
        for title in titles:
            row = results[title[0]]
            expected = baseline.get(title[0])
            if row[1] != "missing" and expected and row[5] != expected:
                print(f"{title[0]}  retrying alone (was {expected}, got {row[5]})",
                      flush=True)
                retry_title(app, games_dir, out_root, title, expected, row, args, env)
                print(f"{row[0]}  {row[1]:<10}  {row[4]:6.0f}s  {row[3]}", flush=True)

    rows = [results[t[0]] for t in titles]
    counts = {}
    for row in rows:
        counts[row[1]] = counts.get(row[1], 0) + 1
    print("summary: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    with open(os.path.join(out_root, "report.tsv"), "w", encoding="utf-8") as f:
        f.write("title_id\tverdict\tdhash\tnote\tseconds\tname\n")
        for row in rows:
            f.write(f"{row[0]}\t{row[1]}\t{row[2]}\t{row[3]}\t{row[4]:.0f}\t{names[row[0]]}\n")

    if args.update_baseline:
        for row in rows:
            if row[1] != "missing":
                baseline[row[0]] = row[5]
        write_baseline(baseline, names, gpu)
        print(f"baseline written to {os.path.relpath(BASELINE, ROOT)}")
        return 0
    return 1 if any(row[1] == "REGRESSION" for row in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
