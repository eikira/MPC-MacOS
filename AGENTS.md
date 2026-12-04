# AGENTS.md — working on MPC-macOS

Facts a human or an AI agent needs to change, test and rebuild this project. Version: `APP_VERSION` in `src/mpc_macos.py` (single source of truth; `scripts/version.sh` reads it). MPC-macOS is the macOS sibling of MPC-Linux; the player code is shared in spirit but the two are separate repositories.

## What it is
PySide6 (Qt 6) front end on libmpv through `python-mpv`. Video is drawn by `MpvWidget` (a `QOpenGLWidget` + `MpvRenderContext`), the rest is plain Qt widgets. Python ≥ 3.10. No MPC-HC code; behaviour (menus, keys, mouse actions) mimics MPC-HC from public documentation. Target: Apple silicon, macOS 14+ (PySide6 6.12 wheels are `macosx_14_0_universal2`; libmpv from Homebrew is arm64).

## Layout
```
src/mpc_macos.py     MainWindow, MpvWidget (mouse/wheel/drag), Settings, DEFAULTS, themes, MacApplication, selftest, main()
src/mpc_platform.py  EVERYTHING OS-specific: config dir, libmpv lookup, PATH, power commands, caffeinate, Finder reveal, cameras
src/mpc_menus.py     class Menus: every QAction (self.A), menu bar, popup menus, dynamic track menus, macOS menu roles
src/mpc_commands.py  class Commands: what actions do (open, zoom, pan&scan, after-playback, favorites, playlist, trash …)
src/mpc_dialogs.py   Open, Go To, Favorites, Properties (MediaInfo), Thumbnails, Device, Text dialogs
src/mpc_options.py   Options dialog (tree + pages, ACTIONS list); the "Formats" page only explains Finder's "Change All"
src/mpc-macos.svg    window icon source; assets/ has the icon SVG, PNGs and mpc-macos.icns (made by scripts/make-icons.py)
packaging/macos/     MPC-macOS.spec (PyInstaller), build-macos.sh, finish-app.sh (rpaths, signing, selftest), make-dmg.sh, entitlements.plist; packaging/versions.env pins versions
scripts/             check.sh, make-source-tarball.sh, version.sh, set-github-user.sh, make-icons.py
tests/               test_app.py (player, 17 checks), test_mac_paths.py (macOS-only code, 20 checks)
.github/workflows/build-macos.yml   CI: checks (Linux) → app + dmg + smoke test (macos-14) → draft release on `v*` tags
```
`class MainWindow(Commands, Menus, QMainWindow)` — the mixins share state through `self`. mpc_menus/mpc_commands must not import mpc_macos (circular); they use `self.MEDIA_SUFFIXES` / `self.win.MEDIA_FILTER`. New OS-dependent behaviour goes into `mpc_platform.py`, not into scattered `if sys.platform` checks.

## Key mechanisms
* **Actions**: `Menus.mk(key, text, slot, shortcut, …)` creates one `QAction`, stores it in `self.A[key]`. The same object is reused in menu bar, popup menus and mouse actions (`run_mouse_action` → `self.A[name].trigger()`). On macOS `P.MAC_SHORTCUTS` overrides shortcuts that clash with the system (⌘Q = Quit) and `setMenuRole` moves About/Options/Exit into the application menu.
* **Cmd vs Ctrl**: Qt on macOS maps `Qt.ControlModifier` to ⌘ and `Qt.MetaModifier` to ⌃. All code and shortcut strings say "Ctrl"; users see ⌘. Do not add Meta shortcuts expecting the Ctrl key.
* **Settings**: `Settings` (JSON at `~/Library/Application Support/MPC-macOS/settings.json`; `MPC_CONFIG_DIR` overrides, used by tests). Add options to `DEFAULTS`; unknown keys are kept. Option dropdowns keep a saved value they do not know (`OptionsDialog.combo`) — before that fix, old values were silently reset to "None" on OK.
* **Finder file opening**: files arrive as `QFileOpenEvent`, not argv. `MacApplication.event` queues them until the window exists (`attach`). Command-line files still work via argparse; `parse_known_args` ignores extra arguments from Finder.
* **OpenGL**: macOS only offers a core profile; `main()` sets a 3.2 core `QSurfaceFormat` before `QApplication`. libmpv renders into the widget's FBO (`paintGL`, device-pixel-ratio aware).
* **libmpv lookup**: python-mpv calls `ctypes.util.find_library('mpv')`, which does not see the app bundle or `/opt/homebrew/lib`. `P.prefer_bundled_libmpv()` patches it to `Contents/Frameworks/mpv-deps/libmpv*.dylib`, then Homebrew paths.
* **PATH**: Finder starts apps with a minimal PATH. `P.setup_environment()` puts `Contents/MacOS` (bundled ffmpeg/mediainfo) first and appends Homebrew's bin dirs.
* **Menus**: popup menus (`player_menu`) are built once and cached. Never `deleteLater()` them — PySide transfers ownership of the shared QActions and they would die with the menu. `QMenu.addAction(action)` returns None. Lambdas on checkable actions receive the checked bool: use `lambda c, r=r: …`.
* **Mouse**: actions fire on button *release*; names are in `MOUSE_KEYS` and `mpc_options.ACTIONS`.
* **python-mpv** needs `LC_NUMERIC=C` (set before the first `MPV()`).
* **Native menu bar**: it cannot be hidden, so *Hide Menu* only toggles the title bar.
* **Self-test**: `MPC-macOS --selftest` loads libmpv through the real lookup, starts a headless mpv and reports ffmpeg/mediainfo; the build runs it, so a broken bundle fails the build.

## Test and check
```bash
scripts/check.sh                                     # py_compile, pyflakes, shell, yaml, plist  (exits non-zero on any problem)
xvfb-run -a python3 tests/test_app.py                # Linux/CI: player logic, expects "RESULT: ALL PASSED (17/17)"
xvfb-run -a python3 tests/test_mac_paths.py          # macOS-only code simulated with MPC_PLATFORM=darwin (20/20)
python3 tests/test_app.py                            # on a Mac (uses the cocoa platform)
```
The Linux/xvfb runs need `libmpv2 ffmpeg mediainfo xvfb libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-image0 libxcb-render-util0 libxcb-xinerama0 libegl1 libgl1` plus `pip install PySide6-Essentials python-mpv pyflakes pyyaml`. `MPC_PLATFORM=darwin` switches the macOS branches on any OS (used only by tests); never set it in production. Run Python with `-I` when handling untrusted files.

## Rebuilding
Pinned versions: `packaging/versions.env`. Version bump: change `APP_VERSION`, `CHANGELOG.md` and the release text.

```bash
brew install mpv ffmpeg mediainfo dylibbundler       # on an Apple-silicon Mac
packaging/macos/build-macos.sh                       # → build/dist-mac/MPC-macOS.app
packaging/macos/make-dmg.sh                          # → dist/MPC-macOS-<ver>-arm64.dmg
scripts/make-source-tarball.sh                       # → dist/mpc-macos-<ver>-source.tar.gz
```
What `build-macos.sh` does: (1) venv with the pinned PySide6, python-mpv, PyInstaller; (2) PyInstaller from `MPC-macOS.spec` (excludes unused Qt modules, writes Info.plist incl. document types, camera/microphone usage strings, macOS 14 minimum); (3) copies `libmpv.2.dylib`, `ffmpeg`, `mediainfo` from Homebrew into the app and lets `dylibbundler` copy their dependencies to `Contents/Frameworks/mpv-deps` and rewrite load paths to `@executable_path/../Frameworks/mpv-deps/`; (4) `finish-app.sh` removes **duplicate `LC_RPATH` entries** that dylibbundler writes (macOS 26 refuses to `dlopen` such a library: first real-Mac build failed with `duplicate LC_RPATH`); (5) signs every Mach-O file, then the bundle — **always re-sign after dylibbundler/install_name_tool**, Apple silicon refuses modified, unsigned code; ad-hoc (`-`) by default; (6) runs `--selftest`. `finish-app.sh [app]` can be run alone on an existing build.

Optional Developer-ID build (removes the Gatekeeper warning; needs a paid Apple Developer account): `CODESIGN_IDENTITY="Developer ID Application: Name (TEAMID)" packaging/macos/build-macos.sh`, then `NOTARY_PROFILE=<keychain profile> packaging/macos/make-dmg.sh` (notarizes and staples). Hardened-runtime entitlements are in `packaging/macos/entitlements.plist`.

Pitfalls: the Homebrew libmpv has many dependencies — if `dylibbundler` reports an unresolved `@rpath` library add its directory with another `-s` in `build-macos.sh`; PyInstaller may also collect a libmpv by itself, ours in `mpv-deps` wins through `prefer_bundled_libmpv`; Gatekeeper quarantine only applies to downloaded copies (`xattr -dr com.apple.quarantine <app>`); Intel Macs would need an x86_64 build host with its own Homebrew (not set up).

Replace the placeholder user `mpcmacos` (links, bundle id `io.github.mpcmacos.MPC-macOS`) with `scripts/set-github-user.sh <github-name>` before the first commit.

## Verification status of 0.6
Verified in a Linux sandbox (Python 3.13, PySide6 6.12.1): `scripts/check.sh` (exits non-zero on problems); `test_app.py` 17/17 (also with `MPC_PLATFORM=darwin`); `test_mac_paths.py` 20/20; the PyInstaller recipe collects all modules and the frozen app (Linux build of the same spec) passes `--selftest` at version 0.6 and starts the GUI. Verified on a real Mac (Mac mini M4, macOS 26) for 0.5: the build recipe (`build-macos.sh`, incl. `dylibbundler` and the duplicate-`LC_RPATH` fix in `finish-app.sh`) and installing/running the app. **Not re-verified on a Mac for 0.6:** the build with PySide6 6.12.1, the DMG, code signing, Finder/Dock file opening, VideoToolbox (the new HW badge should read `HW` with `videotoolbox-copy` in its tooltip), camera access. The first CI run on `macos-14` is the first real test of the DMG and signing steps.

## Conventions
SPDX header (`GPL-3.0-or-later`) on source files; no duplicate definitions (pyflakes is part of `check.sh`); user-visible strings in English; no code from GPL-incompatible sources.
