"""Entry point: python -m ap_app."""

import argparse
import logging
from pathlib import Path

from ap_app import __version__, config, dpi, log
from ap_app.settings import default_path, load_settings

logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="ap-app", description="checklist front end for the ap-* tools"
    )
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument(
        "--config",
        default=str(default_path()),
        help="settings file, created on first save (default: %(default)s)",
    )
    ap.add_argument("--debug", action="store_true", help="enable debug logging")
    ap.add_argument(
        "--quiet", "-q", action="store_true", help="suppress non-essential output"
    )
    ap.add_argument("--log-file", help="write log output to this file")
    ap.add_argument(
        "--scale", type=float, help="display scale factor, overrides auto-detection"
    )
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    a = parse_args(argv)
    log.setup_logging(
        debug=a.debug,
        quiet=a.quiet,
        log_file=str(Path(a.log_file).expanduser().resolve()) if a.log_file else None,
    )
    dpi.set_process_dpi_aware()
    from ap_app.controller import AppController  # after the arguments are accepted

    path = Path(a.config).expanduser().resolve()
    settings, warnings = load_settings(path)
    AppController(settings, warnings, settings_path=path, dpi_scale=a.scale).run()
    return config.EXIT_SUCCESS


if __name__ == "__main__":
    raise SystemExit(main())
