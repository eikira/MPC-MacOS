#!/usr/bin/env bash
# Prints the program version (single source of truth: APP_VERSION in src/mpc_macos.py). Works with macOS and GNU tools.
cd "$(dirname "$0")/.." && sed -n 's/^APP_VERSION = "\(.*\)"$/\1/p' src/mpc_macos.py | head -n 1
