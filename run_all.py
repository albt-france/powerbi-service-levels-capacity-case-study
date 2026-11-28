"""Rebuild everything from scratch: python run_all.py
1 public reference data (cached) · 2 simulated sources · 3 SQL (clean, KPIs, 18 tests) · 4 Power BI project (PBIP)
5 notebook · 6 dashboard · 7 PDF · 8 README screenshot. Stops at the first failing step.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ["src/fetch_reference.py", "src/simulate_content_ops.py", "src/run_sql.py", "tools/build_pbip.py",
         "src/build_notebook.py", "src/build_dashboard.py", "src/build_pdf.py", "src/screenshot.py"]

for s in STEPS:
    print(f"== {s}", flush=True)
    r = subprocess.run([sys.executable, str(ROOT / s)], cwd=ROOT)
    if r.returncode:
        sys.exit(f"step failed: {s}")
print("done: site/report/*.pdf, site/dashboard/index.html, powerbi/ContentOps.pbip, notebooks/*.ipynb")
