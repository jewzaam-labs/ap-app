# ap-app

Windows desktop app (Python, tkinter) that drives the ap-* astrophotography tools
as one ordered checklist: the steps `2a` to `2g` of the owner's `.bat` workflow
(copies in [docs/reference-scripts](docs/reference-scripts/)). Run a step,
preview it first, watch the live output, stop it, tick it off.

![Checklist](docs/screenshots/checklist.jpg)

## Install

One package installs the app and every tool it runs:

```text
pipx install git+https://github.com/jewzaam-labs/ap-app.git
ap-app
```

or from a clone: `make install` (into `.venv`), then `.venv\Scripts\python -m ap_app`.

Needs Python 3.14 or newer. The package depends on `ap-common`, `ap-preserve-header`,
`ap-move-raw-light-to-blink`, `ap-cull-light`, `ap-create-master`,
`ap-move-master-to-library`, `ap-copy-master-to-blink`, `ap-move-light-to-data`,
`ap-empty-directory` and `ap-discover-targetname` (git dependencies). The app runs
them as `python -m <module>` with its own interpreter, never through `PATH`.
PixInsight must be installed for step 2c.

A Windows `.exe` installer is a later item.

## What it does

| Tab | What |
|---|---|
| Checklist | Steps 2a..2g. Preview, Run, Stop, live output, tick off. |
| Rigs | Rig folders under DATA_ROOT: enable, cull thresholds, Sync. |
| Config | Paths, header keys, optional target-name discovery. |
| Data layout | The folder layout the tools assume (read only). |

Keys: `Ctrl+1..4` tabs, `Ctrl+P` preview, `Ctrl+R` run, `Ctrl+.` stop, `Space`
ticks the selected step, `Ctrl+S` save, `F5` sync rigs.

Settings live in `%APPDATA%\ap-app\settings.json` (`~/.config/ap-app/settings.json` off Windows; override with `--config`).
Paths may use `%NAME%` (an environment variable such as `%Dropbox%`, or another
Config path such as `%DATA_ROOT%`).

## Docs

- [User guide](docs/user-guide.md)
- [How it works](docs/how-it-works.md)
- [Test plan](docs/test-plan.md)

## Develop

```text
make check        # format, lint, types, tests, coverage (the gate)
make run          # start the app from the local venv
```

Out of scope in v1: the Dropbox scripts of `2g.bat` (`database-update.py`,
`scheduledb-update-accepted.py`, `summary.py`, `report.py`), arbitrary command
chaining, flexible folder layouts, the Windows installer.
