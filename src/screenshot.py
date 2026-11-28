"""Screenshot of the HTML dashboard (first tab, light theme) for the README: site/assets/dashboard_service_levels.png.
Uses Microsoft Edge headless. Run: python src/screenshot.py
"""
from __future__ import annotations

import subprocess

from common import SITE
from pdf_kit import _edge

out = SITE / "assets" / "dashboard_service_levels.png"
out.parent.mkdir(parents=True, exist_ok=True)
page = (SITE / "dashboard" / "index.html").resolve()
subprocess.run([_edge(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-prefers-reduced-motion",
                "--blink-settings=preferredColorScheme=1", "--window-size=1300,1000", "--virtual-time-budget=6000",
                f"--screenshot={out}", "file:///" + str(page).replace("\\", "/")], check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(f"saved {out.relative_to(SITE.parent)}")
