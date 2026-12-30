"""Stand-in for every ap_* tool when taking screenshots: prints, sleeps, prompts.

Copied as ap_<tool>.py into a folder placed first on PYTHONPATH."""

import os
import sys
import time

tool = os.path.splitext(os.path.basename(sys.argv[0]))[0]
dry = "--dryrun" in sys.argv
print(f"{tool}: {' '.join(sys.argv[1:])}", flush=True)
for i in range(1, 4):
    time.sleep(0.4)
    print(f"  scanning {i}/3 ...", flush=True)
if tool == "ap_cull_light" and not dry:
    rig = [a for a in sys.argv if "@f" in a][0].split(os.sep)[-2]
    answer = input(f"Reject 3/40 (7.5%) from '{rig}/M31/DATE_2026-12-20'? (y/N) ")
    print("answered", answer)
print("done", flush=True)
