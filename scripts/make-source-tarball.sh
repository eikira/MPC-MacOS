#!/usr/bin/env bash
# Complete source archive of everything the release is built from  ->  dist/mpc-macos-<ver>-source.tar.gz
# (uses Python's tarfile, so it behaves the same on macOS and Linux)
set -euo pipefail
cd "$(dirname "$0")/.."
VER=$(bash scripts/version.sh); mkdir -p dist
python3 - "$VER" <<'PY'
import sys
import tarfile
from pathlib import Path

ver = sys.argv[1]
top = f"mpc-macos-{ver}"
items = ["README.md", "AGENTS.md", "CHANGELOG.md", "LICENSE", "THIRD_PARTY_NOTICES.md", ".gitignore",
         "src", "assets", "packaging", "scripts", "tests", ".github"]
skip = {"__pycache__", ".DS_Store"}


def keep(path):
    return not (set(path.parts) & skip) and path.suffix != ".pyc"


with tarfile.open(f"dist/{top}-source.tar.gz", "w:gz") as tar:
    for item in items:
        root = Path(item)
        for path in sorted([root] + list(root.rglob("*")) if root.is_dir() else [root]):
            if keep(path):
                tar.add(path, arcname=f"{top}/{path}", recursive=False)
print(f"dist/{top}-source.tar.gz")
PY
ls -la "dist/mpc-macos-$VER-source.tar.gz"
