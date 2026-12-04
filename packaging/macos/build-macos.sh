#!/usr/bin/env bash
# Builds  build/dist-mac/MPC-macOS.app  on an Apple Silicon Mac (macOS 14+).
#   packaging/macos/build-macos.sh
# Needs Homebrew with:  brew install mpv ffmpeg mediainfo dylibbundler     and Python 3.10+ (python3).
# Optional:  CODESIGN_IDENTITY="Developer ID Application: Your Name (TEAMID)"  for a signed build
#            (without it the app is signed ad-hoc, which is enough to run on Apple Silicon).
set -euo pipefail
cd "$(dirname "$0")/../.."
. packaging/versions.env

[ "$(uname -s)" = Darwin ] || { echo "This script must run on a Mac."; exit 1; }
[ "$(uname -m)" = arm64 ] || { echo "Apple Silicon (arm64) only."; exit 1; }
for tool in brew dylibbundler ffmpeg mediainfo; do
    command -v "$tool" >/dev/null || { echo "Missing '$tool': brew install mpv ffmpeg mediainfo dylibbundler"; exit 1; }
done
PREFIX="$(brew --prefix)"
LIBMPV="$(brew --prefix mpv)/lib/libmpv.2.dylib"
[ -f "$LIBMPV" ] || { echo "libmpv not found at $LIBMPV (brew install mpv)"; exit 1; }

VENV=build/venv-mac
PY="${PYTHON:-python3}"
echo "== 1/6 Python environment ($($PY --version))"
"$PY" -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q "PySide6-Essentials==$PYSIDE_VERSION" "python-mpv==$PYTHON_MPV_VERSION" \
    "pyinstaller==$PYINSTALLER_VERSION"

echo "== 2/6 PyInstaller"
"$VENV/bin/pyinstaller" --noconfirm --clean --distpath build/dist-mac --workpath build/work-mac \
    packaging/macos/MPC-macOS.spec
APP=build/dist-mac/MPC-macOS.app
[ -d "$APP" ] || { echo "PyInstaller did not produce $APP"; exit 1; }
MACOS="$APP/Contents/MacOS"
DEPS="$APP/Contents/Frameworks/mpv-deps"

echo "== 3/6 libmpv, ffmpeg and mediainfo with all their libraries"
mkdir -p "$DEPS"
cp -L "$LIBMPV" "$DEPS/libmpv.2.dylib"
cp -L "$(command -v ffmpeg)" "$MACOS/ffmpeg"
cp -L "$(command -v mediainfo)" "$MACOS/mediainfo"
chmod u+w "$DEPS/libmpv.2.dylib" "$MACOS/ffmpeg" "$MACOS/mediainfo"
# dylibbundler copies every dependency into $DEPS and rewrites the load paths to point there
dylibbundler -cd -of -b \
    -x "$DEPS/libmpv.2.dylib" -x "$MACOS/ffmpeg" -x "$MACOS/mediainfo" \
    -d "$DEPS" -p "@executable_path/../Frameworks/mpv-deps/" \
    -s "$PREFIX/lib" -s "$PREFIX/opt/ffmpeg/lib" -s "$PREFIX/opt/mpv/lib"

# licence texts and the exact versions of the bundled Homebrew software (source-code obligations)
RES="$APP/Contents/Resources"
mkdir -p "$RES"
cp LICENSE THIRD_PARTY_NOTICES.md "$RES/"
{
    echo "Bundled from Homebrew on $(date -u +%Y-%m-%d), macOS $(sw_vers -productVersion):"
    brew list --versions mpv ffmpeg mediainfo
    brew deps --union --formula mpv ffmpeg mediainfo | sort -u | xargs brew list --versions
} > "$RES/third-party-versions.txt"

bash packaging/macos/finish-app.sh "$APP"
