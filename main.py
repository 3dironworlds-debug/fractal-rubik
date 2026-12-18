"""Entrypoint for Fractal Rubik Stage 04.2."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import traceback
import unittest

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Fractal Rubik - Stage 04")
    parser.add_argument("--backend", choices=["auto", "vulkan", "d3d12"], default="auto")
    parser.add_argument("--self-test", action="store_true", help="Run CPU-only unit tests")
    args = parser.parse_args()
    if args.self_test:
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
        )
        return 0 if result.wasSuccessful() else 1
    if args.backend != "auto":
        # WGPU reads this environment variable when its native backend is initialized.
        os.environ["WGPU_BACKEND_TYPE"] = {"vulkan": "Vulkan", "d3d12": "D3D12"}[args.backend]
    try:
        from rubik.view import start
        start()
        return 0
    except Exception:
        log_dir = ROOT / "logs"
        log_dir.mkdir(exist_ok=True)
        report = traceback.format_exc()
        (log_dir / "last_error.log").write_text(report, encoding="utf-8")
        print("\nERROR: Could not start the graphical game.\n" + report)
        print("Error log saved in logs/last_error.log")
        print("Try run.bat (automatic backend) or update GPU drivers.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
