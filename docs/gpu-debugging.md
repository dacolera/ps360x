# Finding the draw behind a rendering bug

A frame with a rendering bug can be recorded in the emulator with F4
(GPU > Trace Frame), which writes an `.xtr` file. Replaying it with
`xenia-gpu-vulkan-trace-dump` draws the same frame again, without the game,
and writes it as a PNG, so the bug can be studied on any host, lavapipe
included.

Three options in the GPU.Debug section help to narrow the bug down:

| Option | What it does |
| --- | --- |
| `--debug_count_draws=true` | Logs how many draws each frame has. |
| `--debug_skip_draws=A-B` | Skips the draws A to B of each frame (one index also works). |
| `--debug_log_draw=N` | Logs the shaders, their disassembly and the texture fetch constants of draw N, and writes the first 64 KiB of each texture's memory next to the log. |

Draws are counted from 0 after each frame swap. The trace dump keeps a log
only when `--log_file` is given, and the options that log need it.

## Bisecting

1. Replay the trace once and find a measure that tells the bug apart, such
   as the variation between rows of the region where it shows.
2. Replay it with half of the draws skipped and see whether the bug is gone.
   Keep halving the range that clears it until one draw is left.
3. Replay with `--debug_log_draw` set to that draw to see what it uses.

Skipping a draw can also take away what it draws, so the last step tells
whether the bug is in that draw or only in what it puts on screen.

Each replay of a busy frame takes about 20 seconds on lavapipe.
