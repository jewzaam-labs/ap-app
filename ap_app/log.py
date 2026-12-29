"""Logging setup for the command line: --debug, --quiet, --log-file."""

import logging
import logging.handlers
import sys
import types
from pathlib import Path

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def _install_excepthook(logger: logging.Logger) -> None:
    def hook(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_tb: types.TracebackType | None,
    ) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("uncaught exception", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = hook


def setup_logging(
    *, debug: bool = False, quiet: bool = False, log_file: str | None = None
) -> None:
    """Log to stderr, or to a rotating file (2 MB, one backup) with --log-file."""
    level = logging.DEBUG if debug else logging.WARNING if quiet else logging.INFO
    failure = None
    if log_file:
        try:
            Path(log_file).parent.mkdir(parents=True, exist_ok=True)
            handler: logging.Handler = logging.handlers.RotatingFileHandler(
                log_file, maxBytes=2 * 1024 * 1024, backupCount=1, encoding="utf-8"
            )
            handler.setFormatter(logging.Formatter(LOG_FORMAT))
            logging.basicConfig(level=level, handlers=[handler], force=True)
        except OSError as exc:
            failure = exc
    if not log_file or failure:
        logging.basicConfig(
            level=level, format=LOG_FORMAT, stream=sys.stderr, force=True
        )
    if failure:
        logging.getLogger("ap_app").warning(
            "cannot write log file %s (%s); logging to stderr", log_file, failure
        )
    _install_excepthook(logging.getLogger("ap_app"))
