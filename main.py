#!/usr/bin/env python3
"""Hand the 8-still sheet of video.mp4 to the make.fun judge.

Copies keyframes.jpg (the sheet built from video.mp4 with the exact
ffmpeg/ffprobe commands in the competition rules) to
/output/entry.png and prints that path.
"""

import os
import shutil
import sys

MAX_BYTES = 1_048_576  # the judge gate's 1 MiB cap


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = os.path.join(here, "keyframes.jpg")
    if not os.path.isfile(src):
        sys.exit(f"keyframes.jpg not found next to main.py: {src}")
    size = os.path.getsize(src)
    if size == 0 or size > MAX_BYTES:
        sys.exit(f"keyframes.jpg is {size} bytes, outside the gate's 1 MiB cap")
    with open(src, "rb") as fh:
        magic = fh.read(3)
    if magic[:2] != b"\xff\xd8":  # JPEG start-of-image marker
        sys.exit("keyframes.jpg is not a JPEG file")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "entry.png")
    shutil.copyfile(src, out)
    if os.path.getsize(out) != size:
        sys.exit("copied sheet does not match keyframes.jpg in size")
    print(out)


if __name__ == "__main__":
    main()
