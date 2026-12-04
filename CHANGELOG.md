# Changelog

## 0.6 — 2026-12-04
* Fixed: saved dropdown values unknown to the Options dialog (for example a mouse action written by an older version) are kept instead of silently being reset to "None". This is what broke the right mouse button after visiting Options.
* New: HW / SW badge in the status bar shows whether hardware decoding is in use for the playing file (tooltip names the method and codec); can be switched off under Options → Interface.
* Cleanup: removed unused code (an unused time parser, an unused setting, a dead parameter and variable).
* `scripts/check.sh` exits non-zero on any problem.
* Updated bundled components: PySide6 6.12.1, newer GitHub Actions.

## 0.5 — first macOS release
Port of MPC-Linux 0.5 to macOS (Apple silicon, macOS 14+).

* Native app bundle (`MPC-macOS.app`) in a `.dmg`, with libmpv, ffmpeg and MediaInfo inside.
* Finder / Dock / *Open With* file opening; macOS menu roles (About, Settings, Quit).
* macOS shortcut adjustments (⌘Q quits, Quick Open is ⌥⌘O); settings in `~/Library/Application Support/MPC-macOS`.
* Trash via the Finder, *Show in Finder*, sleep prevention (`caffeinate`), power actions via `pmset`/System Events, cameras via AVFoundation.
* Options: saved values unknown to a dropdown are kept instead of being reset to "None".
* New icon.
