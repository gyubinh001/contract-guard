#!/usr/bin/env python3
"""Capture PNG screenshots of the static demo pages (docs/demo/*.html).

Needs Playwright + a Chromium/headless-shell binary. Point CHROME_PATH at the
browser executable and, if the system lacks the usual shared libraries, put
them on LD_LIBRARY_PATH.

    python tools/screenshot_demo.py
"""
from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "demo"
OUT = ROOT / "docs" / "screenshots"
CHROME = os.environ.get(
    "CHROME_PATH",
    "/workspace/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell",
)

PAGES = [
    ("index.html", "index.png", 900),
    ("report_ko_employment.html", "report_ko_employment.png", 1500),
    ("report_ko_lease.html", "report_ko_lease.png", 1500),
    ("report_en_employment.html", "report_en_employment.png", 1500),
    ("trace_en_employment.html", "trace_en_employment.png", 1700),
    ("trace_ko_employment.html", "trace_ko_employment.png", 1400),
    ("verifier_suite.html", "verifier_suite.png", 1700),
    ("baseline.html", "baseline.png", 1200),
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1360, "height": 900}, device_scale_factor=1)
        for src, dst, height in PAGES:
            page.set_viewport_size({"width": 1360, "height": height})
            page.goto(f"file://{DEMO / src}")
            page.wait_for_timeout(350)
            page.screenshot(path=str(OUT / dst), full_page=False)
            print(dst, page.evaluate("[document.documentElement.scrollWidth, document.documentElement.scrollHeight]"))
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
