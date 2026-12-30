# Decisions

## Dependency: sv-ttk 2.6.1 (blank-start UI theme)

- Why: the owner wants a modern tkinter look; Sun Valley gives light and dark
  themes, rounded `Card.TFrame` and `Accent.TButton` with no code of our own.
- Checked on PyPI (2026-12-29): owner `rdbende`, MIT, pure Python, no
  dependencies; 2.6.1 released 2025-06-08 (about 6 months old); about 64k downloads
  in the last month (pypistats). Pinned `==2.6.1` in `pyproject.toml`.
- Installed with `pip install --no-deps`; no install scripts run.
