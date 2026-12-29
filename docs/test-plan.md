# Test plan

Gate: `make check` (black, flake8, mypy, pytest, coverage at least 80 percent).
GUI tests build the real windows withdrawn on a shared root; without a display they
skip locally and fail in CI (`AP_APP_REQUIRE_DISPLAY=1`, Linux with xvfb).
Tool commands are stubbed: `tests/conftest.py` puts stub modules named like the real
ones first on `PYTHONPATH`.

| ID | Feature | Steps | Expected | Automated test | Evidence |
|---|---|---|---|---|---|
| CL-01 | Step order and kinds | list `STEPS` | 2a..2g sorted; 2b and 2d manual | `test_steps.py::test_steps_are_sorted_like_the_scripts` | |
| CL-02 | 2a mirrors script | build 2a with two enabled rigs | preserve, move, 2 cull passes per rig, disabled rig skipped | `test_2a_mirrors_the_script` | |
| CL-03 | 2c mirrors script | build 2c | order and arguments as `2c.bat` | `test_2c_order_and_arguments` | |
| CL-04 | 2e, 2f, 2g | build | per-rig copy with `--flat-state`; `\.keep`; blink to data | `test_2e_*`, `test_2f_*`, `test_2g_*` | |
| CL-05 | Preview is dry-run | every tool step, preview and run | `--dryrun` on every preview command, never on a run | `test_preview_is_dryrun_on_every_command_and_run_is_not` | |
| CL-06 | Preview changes no files | every tool, empty folder tree | tree identical before and after | manual check below | |
| CL-07 | Blocked step | unset or unknown path, no rig | step cannot run, reason shown | `test_unset_or_unknown_path_*`, `test_cannot_start_*` | |
| RN-01 | Output and exit codes | run a stub | output shown, exit code per command | `test_runner.py::test_output_and_exit_codes` | |
| RN-02 | Failure policy | exit 3 then ok | Run stops, Preview continues | `test_run_stops_at_first_failure_preview_goes_on` | |
| RN-03 | Prompt | stub calls `input()` | prompt visible before the answer, answer reaches the tool | `test_prompt_is_shown_before_it_is_answered`, `test_answer_box_sends_to_the_tool` | |
| RN-04 | Stop | stop a tool that spawned a child | whole tree dies, rest skipped | `test_stop_kills_the_whole_process_tree_and_skips_the_rest`, `test_stop_ends_the_run` | |
| ST-01 | Settings load and save | missing, corrupt, newer, dropped entries, failed write | per standards/python/settings-persistence.md | `test_settings.py` | |
| RG-01 | Rig scan and Sync | folders incl. `_Rejects` | only rig-shaped folders; new added enabled; gone forgotten | `test_paths.py`, `test_gui.py::test_sync_*` | |
| UI-01 | Windows and keys | build all tabs | four tabs, shortcuts bound | `test_gui.py::test_window_has_the_four_tabs_and_keys` | |
| UI-02 | Config save | bad number, valid values, OSError | message and nothing written; valid saved; failure keeps memory | `test_save_*` | |
| UI-03 | Screens | drive the real app on Windows | screenshots match this plan | manual, `docs/screenshots/` | checklist, rigs, sync, config, layout, running |

## Manual checks

- Dry-run purity against the real tools (run once after changing a tool version): make
  a temp tree with empty folders, run each tool step with `--dryrun`, diff the tree
  before and after. Result at build time (tools from `main`, 2026-12-29): no tool changed
  the tree. A stale local checkout of `ap-create-master` did create `master/` and `logs/`
  under `--dryrun`; `main` has the guard (`if not dryrun`), so the app has no workaround.
- Real PixInsight run of 2c and the picker of 2e need the owner's machine and data;
  not run here.
