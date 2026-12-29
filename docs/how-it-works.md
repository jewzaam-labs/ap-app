# How it works

```mermaid
flowchart TB
    UI[tkinter views] --> C[AppController]
    C --> S[settings.json]
    C --> P[steps: build commands]
    P --> R[Runner thread]
    R --> T[python -m ap_tool]
```

## Layers

The model modules never import tkinter (standards/python/tkinter/architecture.md).

| Module | Role |
|---|---|
| `config.py` | constants, defaults copied from the reference scripts, the Data layout text |
| `settings.py` | `Settings` dataclass, atomic JSON save, safe load (backup, version) |
| `paths.py` | `%NAME%` expansion, rig scan, sync plan |
| `steps.py` | the fixed checklist as data; builders turn settings into `Command`s |
| `runner.py` | subprocess runner on a background thread, Stop, prompt answers |
| `controller.py` | hidden `tk.Tk` root, state, dialogs, thread to UI hand-off |
| `main_window.py`, `checklist_view.py`, `config_view.py`, `sync_window.py` | views |

## Steps are data

`steps.STEPS` mirrors `docs/reference-scripts/` one to one (ids, order, arguments).
The `.bat` files are not parsed at run time. Each builder reads `Settings` and
returns `Command(label, module, args)`. `Command.argv(dryrun)` is
`[python, "-m", module, *args]` plus `--dryrun` for a preview. The interpreter is
`sys.executable` (the app's own; `python.exe` when started as `pythonw.exe`), so the
tool versions are the ones installed with the app. There is no shell and no `PATH`
lookup.

## Preview never modifies files

Every ap-* tool takes `--dryrun`, and a preview passes it to every command (tested).
The app adds no protection of its own: it relies on the tools. Checked at build time
by diffing a folder tree before and after each tool's `--dryrun` (see the test plan).
An older `ap-create-master` created its output folders under `--dryrun`; the version
on `main` does not, and the app installs from `main`.

## Running

`Runner.start()` starts one daemon thread named `ap-runner`. For each command it
starts the process with stdout and stderr merged, `PYTHONUNBUFFERED=1` and UTF-8, and
forwards output in chunks (not lines: a prompt has no newline). Progress bars that
end lines with a lone `\r` are shown one update per line. Events (`start`, `output`,
`end`, `done`) go to the controller, which hands them to the UI thread with
`root.after(0, ...)`. The worker never touches a widget.

- Run: stop at the first non-zero exit. Preview: run all.
- Stop: `taskkill /T /F` on Windows (process group kill elsewhere), then the rest of
  the queue is skipped. A non-zero `taskkill`, or a failed kill with its error text, is
  logged and shown in the output pane (the tool may still run). A failed command also
  logs its last 200 output lines at WARNING. PixInsight, started by `ap_create_master`, is in that tree.
- stdin is a pipe, so the answer box can feed `input()` prompts.
- `needs_console` commands (2e) use `CREATE_NEW_CONSOLE` on Windows because the
  questionary picker needs a real console.
- PixInsight starting minimized is handled inside ap-create-master, not here.

## Settings

`%APPDATA%\ap-app\settings.json` (`~/.config/ap-app/settings.json` off Windows), versioned (`version: 1`). Loading follows
standards/python/settings-persistence.md for user-authored content: missing file means
defaults; unusable or newer-version file is copied to `.bad-<time>` and reported;
dropped entries are listed. Saving is atomic (temp file, replace). Save is explicit
(Save button, `Ctrl+S`); ticking a step also saves because that progress is work done.

## Deviations from the reference scripts

- 2f: the script passes `--exclude-regex '\.keep'`; `cmd` keeps the single quotes, so the
  tool sees quotes in the pattern. The app passes `\.keep` without quotes.
- 2g: only the `ap_move_light_to_data` part. The Dropbox scripts are out of scope.
- 2a and 2g reject folder: `%DATA_ROOT%\_Rejects\00_Reject_ap-cull-light` (the 2a value).
- The `.txt` steps are empty files; the reminder text is the file name.

## Later items

- Windows `.exe` installer.
- Flexible folder layouts (see the Data layout tab).
- Arbitrary command chaining.
