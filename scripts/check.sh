#!/usr/bin/env bash
# Static checks (no display needed): syntax, undefined names/unused imports, plist/yaml/shell validation.
# Exits non-zero on the first problem.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m py_compile src/*.py tests/*.py packaging/macos/MPC-macOS.spec
echo "syntax ok"
python3 -m pyflakes src/*.py tests/*.py
echo "pyflakes ok"
bash -n packaging/macos/*.sh scripts/*.sh
echo "shell syntax ok"
python3 - <<'PY'
import glob
import plistlib
import yaml
for f in glob.glob(".github/workflows/*.yml"):
    yaml.safe_load(open(f))
for f in glob.glob("packaging/macos/*.plist"):
    plistlib.load(open(f, "rb"))
print("yaml and plist ok")
PY
