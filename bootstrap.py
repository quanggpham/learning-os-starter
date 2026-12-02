#!/usr/bin/env python3
"""One-command setup for Learning OS Starter (Windows, macOS, Linux).

    python bootstrap.py            # install the runtime, build the portal and SDK, check the workspace
    python bootstrap.py --serve    # ...then start the portal at http://127.0.0.1:8765

Needs Python 3.11+ and Node.js 20+. Uses only the standard library; everything is installed locally
(.venv and node_modules), nothing globally.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def run(*cmd: str | Path) -> None:
    print("$", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=ROOT, check=True, shell=sys.platform == "win32" and str(cmd[0]) == "npm")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--serve", action="store_true", help="start the runtime when setup is done")
    ap.add_argument("--skip-node", action="store_true", help="skip npm install/build (portal must already be built)")
    a = ap.parse_args()

    if sys.version_info < (3, 11):
        print("Learning OS needs Python 3.11 or newer.", file=sys.stderr)
        return 1
    if not PY.exists():
        print("Creating virtual environment in .venv")
        venv.create(VENV, with_pip=True)
    run(PY, "-m", "pip", "install", "--quiet", "--upgrade", "pip")
    run(PY, "-m", "pip", "install", "--quiet", "-e", "runtime/server[test]")

    if not a.skip_node:
        if not shutil.which("npm"):
            print("Node.js (npm) was not found. Install Node.js 20+ from https://nodejs.org and run this again.", file=sys.stderr)
            return 1
        run("npm", "ci" if (ROOT / "package-lock.json").exists() else "install")
        run("npm", "run", "build")

    run(PY, "-m", "learning_os", "adapters", "sync")
    run(PY, "-m", "learning_os", "doctor")
    los = VENV / ("Scripts/los.exe" if sys.platform == "win32" else "bin/los")
    print(f"\nReady. Start the portal with:\n  {los} serve --open\nThen open your coding agent in this folder and say what you want to learn.")
    if a.serve:
        run(PY, "-m", "learning_os", "serve", "--open")
    return 0


if __name__ == "__main__":
    sys.exit(main())
