#!/usr/bin/env python3
"""GPU canary (level N2 of the regression protection, see README.md).

Single frame GPU traces captured from real games are replayed by
xenia-gpu-vulkan-trace-dump on lavapipe, Mesa's software Vulkan driver, and
the SHA-256 of each output image is compared with tests/canary/gpu_baseline.tsv.
On the same image (tools/docker/Dockerfile) lavapipe renders bit for bit the
same image every time, so any difference is a change in the GPU emulation.

Run it inside the build image:

  tools/docker/run.sh tools/canary/gpu_canary.py run
  tools/docker/run.sh tools/canary/gpu_canary.py capture   # once, needs games
  tools/docker/run.sh tools/canary/gpu_canary.py run --update-baseline

Traces live in PS360X_CANARY_DIR (outside the repository: they carry game
data). Games for capture are looked up in PS360X_GAMES_DIR.

Statuses:
  ok          same image as the baseline
  REGRESSION  the image differs from the baseline
  crash       trace dump failed or wrote no image
  hang        trace dump did not finish in time
  new         no baseline for this trace yet
  missing     trace file absent (not captured on this machine); fails
              the run with --require-all, as in CI
"""

import argparse
import concurrent.futures
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TITLES = os.path.join(ROOT, "tests", "canary", "gpu_titles.tsv")
BASELINE = os.path.join(ROOT, "tests", "canary", "gpu_baseline.tsv")
LAVAPIPE_ICD = "/usr/share/vulkan/icd.d/lvp_icd.json"
FAILING = ("REGRESSION", "crash", "hang")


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


def trace_names():
    return [f"{t}_{f}" for t, frames, _ in read_titles() for f in frames]


def read_baseline():
    baseline = {}
    driver = None
    if not os.path.exists(BASELINE):
        return baseline, driver
    with open(BASELINE, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("# driver: "):
                driver = line[len("# driver: "):]
            if not line or line.startswith("#"):
                continue
            name, digest = line.split("\t")[:2]
            baseline[name] = digest
    return baseline, driver


def write_baseline(baseline, driver):
    with open(BASELINE, "w", encoding="utf-8") as f:
        f.write("# GPU canary (N2) baseline: SHA-256 of the image that\n")
        f.write("# xenia-gpu-vulkan-trace-dump renders from each trace on lavapipe.\n")
        f.write("# Regenerate with: tools/docker/run.sh tools/canary/gpu_canary.py"
                " run --update-baseline\n")
        f.write(f"# driver: {driver}\n")
        f.write("# trace\tsha256\n")
        for name in sorted(baseline):
            f.write(f"{name}\t{baseline[name]}\n")


def lavapipe_env():
    env = dict(os.environ)
    env["VK_ICD_FILENAMES"] = LAVAPIPE_ICD
    env.setdefault("XDG_RUNTIME_DIR", tempfile.gettempdir())
    return env


def driver_name():
    try:
        out = subprocess.run(["vulkaninfo", "--summary"], env=lavapipe_env(),
                             capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    name = info = ""
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("deviceName"):
            name = line.split("=", 1)[1].strip()
        elif line.startswith("driverInfo"):
            info = line.split("=", 1)[1].strip()
    return f"{name}; {info}" if name else "unknown"


def binary(config, name):
    path = os.path.join(ROOT, "build", "bin", "Linux", config, name)
    if not os.path.exists(path):
        sys.exit(f"{path} not found: build the {config} configuration first.")
    return path


def canary_dir(args):
    path = args.canary_dir or os.environ.get("PS360X_CANARY_DIR")
    if not path:
        sys.exit("Set PS360X_CANARY_DIR (or --canary-dir) to the trace directory.")
    return os.path.join(path, "gpu")


def image_is_black(png_path):
    try:
        from PIL import Image
    except ImportError:
        return None
    with Image.open(png_path) as image:
        extrema = image.convert("L").getextrema()
    return extrema[1] <= 8


def changed_pixels(a_path, b_path, diff_path):
    """(changed pixels, total pixels), and a diff image for triage."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return None
    with Image.open(a_path) as a, Image.open(b_path) as b:
        a = a.convert("RGB")
        b = b.convert("RGB")
        total = a.size[0] * a.size[1]
        if a.size != b.size:
            return total, total
        diff = ImageChops.difference(a, b)
        mask = diff.convert("L").point(lambda v: 255 if v else 0)
        changed = mask.histogram()[255]
        mask.save(diff_path)
        return changed, total


def replay(trace_dump, trace_path, out_dir, timeout):
    """Returns (status, png path or None, seconds)."""
    name = os.path.splitext(os.path.basename(trace_path))[0]
    work = tempfile.mkdtemp(prefix=f"gpu-canary-{name}-")
    start = time.monotonic()
    try:
        # The tool writes xconfig.settings to the working directory.
        proc = subprocess.run(
            [trace_dump, f"--trace_dump_path={work}",
             f"--log_file={os.path.join(out_dir, name + '.log')}", trace_path],
            cwd=work, env=lavapipe_env(), stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=timeout)
        seconds = time.monotonic() - start
        png = os.path.join(work, name + ".png")
        if proc.returncode != 0 or not os.path.exists(png):
            return "crash", None, seconds
        final = os.path.join(out_dir, name + ".png")
        shutil.move(png, final)
        return "ok", final, seconds
    except subprocess.TimeoutExpired:
        return "hang", None, time.monotonic() - start
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cmd_run(args):
    traces = canary_dir(args)
    trace_dump = binary(args.config, "xenia-gpu-vulkan-trace-dump")
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    baseline, baseline_driver = read_baseline()
    driver = driver_name()
    if baseline_driver and baseline_driver != driver:
        print(f"warning: baseline was made on '{baseline_driver}', "
              f"this run uses '{driver}'; differences may come from the driver.")

    names = [n for n in trace_names() if not args.only or n in args.only]
    jobs = {}
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for name in names:
            path = os.path.join(traces, name + ".xtr")
            if not os.path.exists(path):
                results[name] = ("missing", None, 0.0)
                continue
            jobs[pool.submit(replay, trace_dump, path, out_dir, args.timeout)] = name
        for future in concurrent.futures.as_completed(jobs):
            results[jobs[future]] = future.result()

    rows = []
    for name in names:
        status, png, seconds = results[name]
        digest = ""
        note = ""
        if png:
            with open(png, "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
            if image_is_black(png):
                note = "black image"
            expected = baseline.get(name)
            if args.update_baseline:
                baseline[name] = digest
            elif expected is None:
                status = "new"
            elif expected != digest:
                status = "REGRESSION"
                reference = os.path.join(traces, name + ".png")
                if os.path.exists(reference):
                    counts = changed_pixels(
                        reference, png, os.path.join(out_dir, name + ".diff.png"))
                    if counts is not None:
                        note = (f"{counts[0]} of {counts[1]} pixels changed"
                                f" ({counts[0] / counts[1]:.2%})")
        elif name in baseline and status == "missing":
            note = "in baseline, trace not on this machine"
        rows.append((name, status, f"{seconds:.1f}s", digest[:16], note))
        if args.update_baseline and png:
            # Keep the accepted image next to the trace for later diffs.
            shutil.copyfile(png, os.path.join(traces, name + ".png"))

    width = max(len(r[0]) for r in rows) if rows else 10
    for row in rows:
        print(f"{row[0]:<{width}}  {row[1]:<10}  {row[2]:>7}  {row[3]:<16}  {row[4]}")
    counts = {}
    for row in rows:
        counts[row[1]] = counts.get(row[1], 0) + 1
    print("summary: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))

    with open(os.path.join(out_dir, "report.tsv"), "w", encoding="utf-8") as f:
        f.write("trace\tstatus\ttime\tsha256\tnote\n")
        for row in rows:
            f.write("\t".join(row) + "\n")

    if args.update_baseline:
        write_baseline(baseline, driver)
        print(f"baseline written to {os.path.relpath(BASELINE, ROOT)}")
        return 0
    failing = FAILING + (("missing",) if args.require_all else ())
    return 1 if any(r[1] in failing for r in rows) else 0


def find_package(games_dir, title_id):
    for path in sorted(glob.glob(os.path.join(games_dir, "*", title_id, "00007000", "*"))):
        if os.path.isfile(path):
            return path
    return None


def capture_title(app, games_dir, traces, title_id, frames, timeout):
    package = find_package(games_dir, title_id)
    if not package:
        return title_id, "no package", []
    log = os.path.join(traces, f"{title_id}.capture.log")
    work = tempfile.mkdtemp(prefix=f"gpu-capture-{title_id}-")
    try:
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x720x24", app,
               "--headless=true", "--apu=nop", "--discord=false",
               "--trace_gpu_frames=" + ",".join(str(f) for f in frames),
               f"--trace_gpu_prefix={traces}/", f"--log_file={log}", package]
        try:
            subprocess.run(cmd, cwd=work, env=lavapipe_env(), stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired:
            # The emulator never exits by itself; the timeout is the normal end.
            subprocess.run(["pkill", "-f", f"trace_gpu_prefix={traces}/.*{title_id}"],
                           check=False)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    got = [f for f in frames
           if os.path.exists(os.path.join(traces, f"{title_id}_{f}.xtr"))]
    return title_id, "ok" if got == frames else "partial", got


def cmd_capture(args):
    traces = canary_dir(args)
    os.makedirs(traces, exist_ok=True)
    games_dir = args.games_dir or os.environ.get("PS360X_GAMES_DIR")
    if not games_dir:
        sys.exit("Set PS360X_GAMES_DIR (or --games-dir) to the games directory.")
    app = binary(args.config, "xenia_canary")
    titles = [t for t in read_titles() if not args.only or t[0] in args.only]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = []
        for title_id, frames, _ in titles:
            if not args.force and all(os.path.exists(
                    os.path.join(traces, f"{title_id}_{f}.xtr")) for f in frames):
                print(f"{title_id}: already captured")
                continue
            futures.append(pool.submit(capture_title, app, games_dir, traces,
                                       title_id, frames, args.timeout))
        for future in concurrent.futures.as_completed(futures):
            title_id, status, got = future.result()
            print(f"{title_id}: {status}, frames {got}", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--canary-dir", help="Overrides PS360X_CANARY_DIR.")
    parser.add_argument("--config", default="Release", help="Build configuration.")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Replay the traces and compare with the baseline.")
    run.add_argument("--out", default="build/canary/gpu", help="Report and image directory.")
    run.add_argument("--jobs", type=int, default=4)
    run.add_argument("--timeout", type=int, default=300, help="Seconds per trace.")
    run.add_argument("--only", nargs="*", help="Trace names, such as 41560801_300.")
    run.add_argument("--require-all", action="store_true",
                     help="Fail when a listed trace is missing (CI uses this).")
    run.add_argument("--update-baseline", action="store_true",
                     help="Accept the current images as the baseline.")
    run.set_defaults(func=cmd_run)

    capture = sub.add_parser("capture", help="Boot the titles and capture the traces.")
    capture.add_argument("--games-dir", help="Overrides PS360X_GAMES_DIR.")
    capture.add_argument("--jobs", type=int, default=3)
    capture.add_argument("--timeout", type=int, default=900, help="Seconds per title.")
    capture.add_argument("--only", nargs="*", help="Title IDs.")
    capture.add_argument("--force", action="store_true", help="Capture again.")
    capture.set_defaults(func=cmd_capture)

    args = parser.parse_args()
    if args.command == "run" and args.only:
        args.only = set(args.only)
    if args.command == "capture" and args.only:
        args.only = {t.upper() for t in args.only}
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
