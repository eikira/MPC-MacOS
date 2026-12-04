#!/usr/bin/env bash
# Packs build/dist-mac/MPC-macOS.app into  dist/MPC-macOS-<version>-arm64.dmg   (run build-macos.sh first)
# Optional notarization (needs a Developer ID build and a stored notarytool profile):
#     NOTARY_PROFILE=my-profile packaging/macos/make-dmg.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
VER=$(bash scripts/version.sh)
APP=build/dist-mac/MPC-macOS.app
[ -d "$APP" ] || { echo "run packaging/macos/build-macos.sh first"; exit 1; }
STAGE="$(mktemp -d)"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
mkdir -p dist
OUT="dist/MPC-macOS-$VER-arm64.dmg"
hdiutil create -volname "MPC-macOS $VER" -srcfolder "$STAGE" -ov -format UDZO "$OUT"
if [ -n "${NOTARY_PROFILE:-}" ]; then
    xcrun notarytool submit "$OUT" --keychain-profile "$NOTARY_PROFILE" --wait
    xcrun stapler staple "$OUT"
fi
ls -la "$OUT"
