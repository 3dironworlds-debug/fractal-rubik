"""Non-destructive, idempotent bootstrap: creates venv and installs only if needed."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = ROOT / "requirements.txt"
STAMP = VENV / ".fractal-rubik-dependencies.json"
PIP_CACHE = ROOT / ".cache" / "pip"


def _check_installed():
    """Call from the project's interpreter to avoid accepting a stale stamp."""
    import importlib.metadata as md

    packages = {
        "pygfx": "0.17.0", "wgpu": "0.32.0", "rendercanvas": "2.7.2",
        "glfw": "2.11.0", "pylinalg": "0.6.8",
    }
    try:
        return all(md.version(name) == version for name, version in packages.items())
    except md.PackageNotFoundError:
        return False


def run() -> int:
    if sys.version_info < (3, 11) or sys.version_info >= (3, 14):
        print("ERROR: Python 3.11, 3.12 or 3.13 (64-bit) is required.")
        return 1
    if sys.maxsize <= 2**32:
        print("ERROR: Use 64-bit Python.")
        return 1

    if not PYTHON.is_file():
        print("[1/3] Creating local virtual environment (.venv).")
        VENV.mkdir(parents=True, exist_ok=True)
        venv.EnvBuilder(with_pip=True).create(VENV)
    else:
        print("[1/3] Existing .venv preserved.")

    digest = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()
    stamp_ok = False
    if STAMP.exists():
        try:
            stamp_ok = json.loads(STAMP.read_text(encoding="utf-8")).get("sha256") == digest
        except (ValueError, OSError):
            pass

    check_code = (
        "from scripts.bootstrap import _check_installed; "
        "import sys; sys.exit(0 if _check_installed() else 1)"
    )
    if stamp_ok and subprocess.run([str(PYTHON), "-c", check_code], cwd=ROOT).returncode == 0:
        print("[2/3] Dependencies already installed. Skipping downloads.")
    else:
        print("[2/3] Installing missing or changed dependencies.")
        print("      First setup requires Internet. Pip cache is preserved for later runs.")
        PIP_CACHE.mkdir(parents=True, exist_ok=True)
        result = subprocess.run([
            str(PYTHON), "-m", "pip", "install",
            "--disable-pip-version-check", "--no-input",
            "--cache-dir", str(PIP_CACHE), "-r", str(REQUIREMENTS)
        ], cwd=ROOT)
        if result.returncode:
            print("ERROR: Package install failed. No project files were deleted.")
            return result.returncode
        if subprocess.run([str(PYTHON), "-c", check_code], cwd=ROOT).returncode:
            print("ERROR: Installed versions do not match requirements.")
            return 1
        STAMP.write_text(json.dumps({"sha256": digest, "python": sys.version}), encoding="utf-8")

    print("[3/3] Ready. Projects, caches, saves and settings have not been removed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
