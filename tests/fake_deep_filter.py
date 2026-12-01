#!/usr/bin/env python3
"""Stand-in for deep-filter in tests (the real one runs in CI only).

Same command line and output as the real tool: writes OUT_DIR/<input name> as 16-bit WAV,
dropping the last partial 480-sample hop like the real tool, and with -D the output is DELAY
samples shorter (the real tool cuts its own delay from the start, so the content stays in
time and the end comes up short). Changes nothing else.
FAKE_DF_FAIL=1 makes it fail like a crash.
"""

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HOP = 480
DELAY = 1440  # DeepFilterNet 3 at 48 kHz: (fft 960 - hop 480) + lookahead 2 * 480


def frames(wav: Path) -> int:
    data = wav.read_bytes()
    pos, channels, bits, size = 12, 1, 16, 0
    while pos + 8 <= len(data):
        cid, csize = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        if cid == b"fmt ":
            channels, bits = struct.unpack("<H", data[pos + 10:pos + 12])[0], struct.unpack("<H", data[pos + 22:pos + 24])[0]
        if cid == b"data":
            size = min(csize, len(data) - pos - 8)
            break
        pos += 8 + csize + (csize & 1)
    return size // (channels * bits // 8)


def main(argv):
    if os.environ.get("FAKE_DF_FAIL") == "1":
        sys.stderr.write("thread 'main' panicked\n")
        return 7
    if os.environ.get("FAKE_DF_LOG"):  # lets tests check which options were passed
        Path(os.environ["FAKE_DF_LOG"]).write_text(" ".join(argv[:argv.index("-o") + 1]))
    out_dir = Path(argv[argv.index("-o") + 1])
    src = Path(argv[-1])
    out_dir.mkdir(parents=True, exist_ok=True)
    keep = frames(src) // HOP * HOP
    if "-D" in argv:
        keep = max(keep - DELAY, 0)
    subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-i", src, "-af", f"atrim=end_sample={keep}",
                    "-c:a", "pcm_s16le", out_dir / src.name], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
