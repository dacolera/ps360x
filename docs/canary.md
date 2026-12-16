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
