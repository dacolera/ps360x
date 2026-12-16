# Canary suites

The canary suites check the emulator against real games. Game data never
enters the repository: only title IDs, frame numbers and hashes do. Traces
and captures live in a directory outside the repository, named by
`PS360X_CANARY_DIR`, and the games in `PS360X_GAMES_DIR`.

Every command runs inside the build image, through `tools/docker/run.sh`,
which mounts both directories when they are set.

## GPU canary (N2)

`tests/canary/gpu_titles.tsv` lists the titles and, for each, the frames to
capture. Each title is booted once, without input, under Xvfb and lavapipe
(Mesa's software Vulkan driver), and a single frame GPU trace is written at
each listed frame. CI then replays every trace with
`xenia-gpu-vulkan-trace-dump`, also on lavapipe, and compares the SHA-256 of
the image with `tests/canary/gpu_baseline.tsv`.

On the same image lavapipe renders bit for bit the same output on every run,
including several replays in parallel, so an exact hash is enough: a
different hash means the GPU emulation changed. The baseline records the
driver it was made with, and the script warns when the driver differs.

```sh
export PS360X_CANARY_DIR=/path/to/canary PS360X_GAMES_DIR=/path/to/games

# Once per machine, or when titles are added: boot the titles and capture
# the traces. Needs a Release build with trace capture compiled in.
tools/docker/run.sh cmake -S . -B build -DXENIA_ENABLE_GPU_TRACE=ON
tools/docker/run.sh cmake --build build --config Release --target xenia-app
tools/docker/run.sh tools/canary/gpu_canary.py capture

# Replay and compare (what CI runs).
tools/docker/run.sh tools/canary/gpu_canary.py run
```

`run` prints one line per trace and writes the images, the logs and
`report.tsv` to `build/canary/gpu`:

| Status | Meaning |
| ------ | ------- |
| `ok` | same image as the baseline |
| `REGRESSION` | the image changed; a `.diff.png` marks the changed pixels |
| `crash` | the trace dump failed or wrote no image |
| `hang` | the trace dump did not finish in time |
| `new` | no baseline yet |
| `missing` | the trace is not on this machine |

`REGRESSION`, `crash` and `hang` fail the run. CI passes `--require-all`,
so `missing` fails it too, and the job also fails when the runner has no
`PS360X_CANARY_DIR`: a canary that cannot run must not pass. A runner gets
the traces by setting `PS360X_CANARY_DIR` in its `.env` file and running
`capture` once; restart the runner service after editing `.env`, and check
that only one `Runner.Listener` is left for it. When a change is meant to
alter the output (a rendering fix), look at each changed image, then accept
them with `run --update-baseline` and commit the new baseline separately,
saying in the body why the images changed.

A trace captured by an older build may stop replaying after a change to the
trace format; capture it again with `capture --only <title id> --force` and
update its baseline in the same pull request.

## Game canary (N3)

`tests/canary/game_titles.tsv` lists the titles and the frames at which the
guest output is saved. Each title boots without input under Xvfb and
lavapipe, with the guest clock started at 2010-01-01 (`--guest_start_date`),
so titles that show or seed from the date behave the same on every run. The
emulator saves the frames with `--canary_frames` and `--canary_output`,
rewrites a `progress` file every 30 frames and exits by itself after the
last frame.

```sh
export PS360X_GAMES_DIR=/path/to/games
tools/docker/run.sh tools/canary/game_canary.py run
```

Each title ends in one status:

| Status | Meaning |
| ------ | ------- |
| `ok` | reached the last frame, and the last two pictures differ |
| `black` | reached the last frame, but the last picture is black |
| `frozen` | reached the last frame, but the last two pictures are identical |
| `crash` | the emulator exited before the last frame |
| `hang` | no new frame for `--stall` seconds (default 120) |
| `slow` | still presenting frames when `--timeout` ran out (default 900) |

The emulator is multithreaded and timed by the host clock, so the pictures
are not repeatable bit for bit, and only the status is compared with
`tests/canary/game_baseline.tsv`. A title whose status differs from the
baseline runs once more. If the second run matches the baseline, the title
is `unsteady` and does not fail the run; otherwise a title that was `ok` is a
`REGRESSION`, which fails the run, and any other change is reported as
`improved` or `changed`. `report.tsv` in `build/canary/game` also carries a
perceptual hash (dHash) of the last picture, to spot a different screen at a
glance.

The game canary needs the games, so it runs locally, before every pull
request that touches the CPU, the kernel or the GPU. Record a new baseline
with `run --update-baseline` only when a status changed on purpose, and say
why in the commit body.

### Known unsteady titles

| Title | Seen | Notes |
| ----- | ---- | ----- |
| Fable 2 (`4D5307F1`) | `hang` at frame 660, once in 59 boots (16/12/2026) | Only with other heavy titles booting at the same time; 1 boot alone, 8 in parallel and 4 rounds of 12 in parallel all reached frame 1200. The log ends after frame 600 with no error. Next time, attach gdb (`thread apply all bt`) before the process is killed. |

A title that shows up here as `unsteady` again is not a regression by
itself, but if it starts failing more often, look at it first.
