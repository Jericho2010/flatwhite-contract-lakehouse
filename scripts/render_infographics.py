#!/usr/bin/env python3
"""Render docs/infographics/*.html to crisp 2x HiDPI PNGs via headless Chrome.

Usage:
  python scripts/render_infographics.py
  python scripts/render_infographics.py --only kowhai_hero_banner

Viewport defaults to 1600×900 at deviceScaleFactor=2 → 3200×1800 PNG.
Requires google-chrome / google-chrome-stable / chromium on PATH.
"""

from __future__ import annotations

import argparse
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INFO_DIR = ROOT / "docs" / "infographics"

# (stem, viewport_width, viewport_height)
BOARDS: list[tuple[str, int, int]] = [
    ("kowhai_hero_banner", 1600, 900),
    ("linkml_mechanics_explained", 1600, 900),
    ("sensor_glitch_vs_warm_milk", 1600, 900),
    ("notebooks_to_wheels_dab", 1600, 900),
    ("pure_databricks_one_pager", 1600, 900),
    ("glass_box_yaml_trace", 1600, 900),
]

MIN_BYTES = 50_000
DPR = 2


def find_chrome() -> str:
    for name in ("google-chrome-stable", "google-chrome", "chromium-browser", "chromium"):
        path = shutil.which(name)
        if path:
            return path
    raise RuntimeError(
        "No Chrome/Chromium found. Install google-chrome or chromium to render infographics."
    )


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path.name} is not a PNG")
    w, h = struct.unpack(">II", data[16:24])
    return int(w), int(h)


def render_one(chrome: str, stem: str, width: int, height: int) -> Path:
    html = INFO_DIR / f"{stem}.html"
    png = INFO_DIR / f"{stem}.png"
    if not html.exists():
        raise FileNotFoundError(html)

    # Write screenshot to a temp name in the same dir, then replace — Chrome
    # --screenshot path is respected when given an absolute path.
    tmp = INFO_DIR / f".{stem}.render.tmp.png"
    if tmp.exists():
        tmp.unlink()

    url = html.resolve().as_uri()
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-pdf-header-footer",
        f"--force-device-scale-factor={DPR}",
        f"--window-size={width},{height}",
        # Give webfonts a moment to settle before the capture.
        "--virtual-time-budget=10000",
        f"--screenshot={tmp}",
        url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not tmp.exists():
        raise RuntimeError(
            f"Chrome failed for {stem} (rc={proc.returncode})\n"
            f"stdout: {proc.stdout[-500:]}\nstderr: {proc.stderr[-800:]}"
        )

    # Brief settle; then promote.
    time.sleep(0.05)
    tmp.replace(png)
    return png


def verify(png: Path, width: int, height: int) -> None:
    size = png.stat().st_size
    w, h = png_size(png)
    expect_w, expect_h = width * DPR, height * DPR
    if size < MIN_BYTES:
        raise AssertionError(f"{png.name}: {size} bytes < {MIN_BYTES} minimum")
    if (w, h) != (expect_w, expect_h):
        raise AssertionError(f"{png.name}: got {w}x{h}, expected {expect_w}x{expect_h}")
    print(f"  ✓ {png.name}: {w}x{h}, {size:,} bytes")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        help="Render only this stem (repeatable).",
    )
    args = parser.parse_args(argv)

    chrome = find_chrome()
    INFO_DIR.mkdir(parents=True, exist_ok=True)
    selected = set(args.only) if args.only else {stem for stem, _, _ in BOARDS}

    print(f"[render] chrome={chrome}")
    print(f"[render] out={INFO_DIR}  dpr={DPR}  min_bytes={MIN_BYTES}")

    rendered = 0
    for stem, width, height in BOARDS:
        if stem not in selected:
            continue
        print(f"[render] {stem}.html → {stem}.png ({width}x{height} @{DPR}x)")
        png = render_one(chrome, stem, width, height)
        verify(png, width, height)
        rendered += 1

    if rendered == 0:
        print("No boards selected.", file=sys.stderr)
        return 2
    print(f"[render] Done — {rendered} PNG(s) verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
