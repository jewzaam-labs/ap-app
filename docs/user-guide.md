# User guide

## First start

1. Open the **Config** tab. Check every path. A grey `= ...` line under a path shows
   what its `%NAME%` expands to; red means the name is unknown or blank.
2. Press **Save** (`Ctrl+S`).
3. Open the **Rigs** tab and press **Sync** (`F5`). Every rig folder found directly
   under DATA_ROOT is listed (name shape `<optic>@f<ratio>+<camera>`). Apply the
   ticked ones: new rigs are added enabled.
4. Set the cull thresholds per rig, then **Save**.

## The checklist

Steps are fixed and sorted like the scripts: 2a, 2b, ... 2g.

| Step | Kind | Does |
|---|---|---|
| 2a PREPARE move and cull | tool | (optional discover target names), preserve headers on RAW lights, move them to each rig's `10_Blink`, cull enabled rigs (RMS pass, then HFR pass) |
| 2b MANUAL blink all the FLATS | manual | tick when done |
| 2c INTEGRATE & STASH bias, dark, and flats | tool | preserve headers, create masters in PixInsight, strip OBJECT/RA/DEC, copy to the library |
| 2d MANUAL blink all the LIGHTS | manual | tick when done |
| 2e PREPARE copy bias, darks and flats | tool, per rig | copy library masters into `10_Blink` of each enabled rig |
| 2f DELETE RAW and WBPP calibration | tool | empty RAW bias/dark/flat and the calibration output (`.keep` stays) |
| 2g PREPARE move BLINK to DATA | tool, per rig | move `10_Blink` to `20_Data` for each enabled rig |

Select a step: the pane under the list shows the exact commands it will run.

- **Preview** (`Ctrl+P`) runs every command with `--dryrun`. It changes no files.
  It goes on after a failing command so you see them all. In 2c later commands read
  masters a preview never builds, so some may report an error: that is expected.
- **Run** (`Ctrl+R`) runs the commands in order and stops at the first failure.
  A step that finished with exit 0 everywhere is ticked and the tick is saved.
  2f asks for confirmation first.
- **Stop** (`Ctrl+.`) kills the running tool and everything it started, and skips the
  rest of the step.
- The **Last result** column keeps the outcome of the last run or preview.
- **Space** ticks or unticks the selected step by hand (manual steps are ticked
  this way). **File > Reset checklist** clears all ticks for the next session.

### Prompts

`ap_cull_light` asks per folder "Reject n/m (x%) from '...'? (y/N)" unless the
folder is under the auto-accept percent. The prompt appears in the output; answer in
the box under it (`y`, `n`, **Send** or Enter). A preview answers yes by itself.

Step 2e (`ap_copy_master_to_blink`) can show a full-screen flat-date picker. It needs
a real console, so it opens in its own console window; its exit code still shows in
the list, its output does not appear in the pane.

## Rigs

A rig is a folder `<optic>@f<ratio>+<camera>` directly under DATA_ROOT, created by the
tools from image metadata (example `C9E@f10.0+ZWO ASI2600MM Pro`). Per rig:

- **Enabled**: per-rig steps (cull, copy masters, move to data) run for enabled rigs only.
- **Max RMS / Max HFR** and **auto-accept %**: the two cull passes
  (`--max-rms X --auto-accept-percent P`, then `--max-hfr Y --auto-accept-percent Q`).
  Leave a Max field empty to skip that pass.
- **On disk**: `missing` if the folder is gone (the settings stay).

**Sync** re-scans DATA_ROOT and lists the differences: new rigs (tick to add, enabled)
and rigs no longer on disk (tick to forget). Space toggles the highlighted row.

## Config

Path rows take a folder or file; **Browse...** picks one. Header keys are separated by
spaces or commas. "Optional: discover target names" runs `ap_discover_targetname`
first in 2a when both folders are set. Setting only one of the two blocks 2a with a
message.

A damaged `settings.json` is never overwritten silently: it is copied to
`settings.json.bad-<time>`, the app tells you, and starts with defaults.
