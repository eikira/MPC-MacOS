#!/usr/bin/env bash
# Second half of the app build: removes duplicate rpaths, signs every Mach-O file, runs the self-test.
# usage: packaging/macos/finish-app.sh [path/to/MPC-macOS.app]        (default: build/dist-mac/MPC-macOS.app)
# Optional:  CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"  (otherwise ad-hoc signing)
set -euo pipefail
cd "$(dirname "$0")/../.."
APP="${1:-build/dist-mac/MPC-macOS.app}"
[ -d "$APP" ] || { echo "no app at $APP"; exit 1; }
MACOS="$APP/Contents/MacOS"

echo "== 4/6 removing duplicate rpaths (dylibbundler can add the same one twice; macOS then refuses to load the library)"
find "$APP" -type f -print0 | xargs -0 file | grep -E "Mach-O" | cut -d: -f1 | while IFS= read -r f; do
    otool -l "$f" | awk '/cmd LC_RPATH/ { getline; getline; if ($1 == "path") print $2 }' | sort | uniq -c |
    while read -r count rp; do
        while [ "$count" -gt 1 ]; do
            install_name_tool -delete_rpath "$rp" "$f"
            count=$((count - 1))
        done
    done
done

echo "== 5/6 code signing"
IDENTITY="${CODESIGN_IDENTITY:--}"
SIGN=(codesign --force --sign "$IDENTITY")
[ "$IDENTITY" != "-" ] && SIGN+=(--options runtime --timestamp --entitlements packaging/macos/entitlements.plist)
# every Mach-O file first (changing load paths invalidated the old signatures), the bundle last
find "$APP" -type f -print0 | xargs -0 file | grep -E "Mach-O" | cut -d: -f1 | while IFS= read -r f; do
    "${SIGN[@]}" "$f"
done
"${SIGN[@]}" "$APP"
codesign --verify --deep --strict "$APP"

echo "== 6/6 self-test of the packaged app (Qt, libmpv, helper tools)"
"$MACOS/MPC-macOS" --selftest
echo "built: $APP"
