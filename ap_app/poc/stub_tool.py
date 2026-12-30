"""Stand-in for every ap_* tool in the POCs: echoes its arguments, draws tqdm-like
bars on stderr, exits 0. Copied as ap_<tool>.py into a folder on PYTHONPATH.

Environment: AP_STUB_DELAY seconds per item (default 0.01);
AP_STUB_FAIL=<module>[:<text in the arguments>] makes that call exit 2."""

import os
import sys
import time

BARS = {"ap_create_master": ("Calibrating", "Integrating")}  # others: one bar
ITEMS = 20


def main() -> int:  # pragma: no cover - runs as a subprocess
    tool = os.path.splitext(os.path.basename(sys.argv[0]))[0]
    args = sys.argv[1:]
    print(f"{tool} {' '.join(args)}", flush=True)
    delay = float(os.environ.get("AP_STUB_DELAY", "0.01"))
    fail_module, _, fail_text = os.environ.get("AP_STUB_FAIL", "").partition(":")
    failing = fail_module == tool and fail_text in " ".join(args)
    for desc in BARS.get(tool, ("Processing",)):
        start = time.time()
        for n in range(ITEMS + 1):
            if failing and n == ITEMS // 2:
                print(f"{tool}: cannot read file 'IMG_{n:04d}.fits'", file=sys.stderr)
                return 2
            spent = time.time() - start
            left = spent / n * (ITEMS - n) if n else 0.0
            rate = n / spent if spent else 0.0
            bar = "#" * (n * 10 // ITEMS)
            sys.stderr.write(
                f"\r{desc}: {n * 100 // ITEMS:3d}%|{bar:<10}| {n}/{ITEMS} "
                f"[{int(spent) // 60:02d}:{int(spent) % 60:02d}<"
                f"{int(left) // 60:02d}:{int(left) % 60:02d}, {rate:5.1f}it/s]"
            )
            sys.stderr.flush()
            time.sleep(delay)
        sys.stderr.write("\n")
    print("done", flush=True)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
