"""
refresh_pipeline.py
===================
Clears stale pre-refinement caches and reruns analysis + dashboard prep.

Run this ONCE after the pipeline refinements to regenerate all results
with the corrected signal analysis code:

    python refresh_pipeline.py

What it does:
  1. Deletes analysis_data/*.json  (old WRI / phase-lag / natural-period values)
  2. Deletes processed_data/*.csv  (old nearest-neighbour rainfall alignment)
  3. Reruns src/main_pipeline.py   (uses cached raw_data → regenerates ARDs + analysis)
  4. Reruns prepare_dashboard_data.py  (regenerates dashboard JSON bundles)

raw_data/ (Sentinel-1, CHIRPS, SRTM CSVs) is NOT deleted — GEE is not called again.
"""

import os
import glob
import subprocess
import sys

base = os.path.dirname(os.path.abspath(__file__))
python = sys.executable


def delete_glob(pattern: str):
    files = glob.glob(os.path.join(base, pattern))
    for f in files:
        os.remove(f)
        print(f"  deleted: {os.path.relpath(f, base)}")
    return len(files)


def run(script: str):
    print(f"\n{'='*60}")
    print(f"  Running: {script}")
    print(f"{'='*60}")
    # Use -m for src packages (handles relative imports) and direct path for root scripts
    if script.startswith("src/") or script.startswith("src\\"):
        module = script.replace("/", ".").replace("\\", ".").removesuffix(".py")
        result = subprocess.run([python, "-m", module], cwd=base)
    else:
        result = subprocess.run([python, os.path.join(base, script)], cwd=base)
    if result.returncode != 0:
        print(f"[ERROR] {script} exited with code {result.returncode}")
        sys.exit(result.returncode)


if __name__ == "__main__":
    print("\n=== WetPulse Cache Refresh ===\n")

    print("[1] Clearing stale analysis cache (old WRI / phase-lag / natural-period)...")
    n = delete_glob("analysis_data/*.json")
    print(f"    {n} analysis JSON files removed.\n")

    print("[2] Clearing stale processed ARDs (old nearest-neighbour rainfall alignment)...")
    n = delete_glob("processed_data/*.csv")
    print(f"    {n} ARD CSV files removed.\n")

    print("[3] Clearing stale generated output files...")
    n = 0
    for pattern in ("outputs/*.png", "outputs/*.csv", "outputs/*.html"):
        n += delete_glob(pattern)
    print(f"    {n} output files removed.\n")

    run("src/main_pipeline.py")
    run("prepare_dashboard_data.py")

    print("\nRefresh complete.")
    print("   Restart the HTTP server and hard-refresh the browser (Ctrl+Shift+R).")
