# MPC-macOS

A Media Player Classic–style video player for the Mac: the familiar compact window, menus, keyboard shortcuts and mouse actions, running on top of [mpv](https://mpv.io) (libmpv) with a Qt 6 interface.

> **Status: 0.6, first macOS release.** Expect rough edges and please report bugs under *Issues*.
>
> *Inspired by Media Player Classic – Home Cinema. MPC-macOS is an independent project written from scratch; it contains no code from MPC-HC (a Windows/DirectShow program) and is not affiliated with it.*

## Download and install

1. Download `MPC-macOS-0.6-arm64.dmg` from the [Releases page](../../releases/latest).
2. Open it and drag **MPC-macOS** onto **Applications**.
3. First start: the app is not signed by an Apple-registered developer, so macOS blocks it once.
   * **macOS 15 and newer:** open the app (it is refused), then **System Settings → Privacy & Security**, scroll down to the message about MPC-macOS and click **Open Anyway**.
   * **macOS 14:** right-click the app → **Open** → **Open**.
   * Terminal alternative: `xattr -dr com.apple.quarantine /Applications/MPC-macOS.app`

**Requirements:** a Mac with Apple silicon (M1 or newer) and **macOS 14 Sonoma or newer**. Intel Macs are not supported. Everything the player needs (libmpv, ffmpeg, MediaInfo) is inside the app; nothing else has to be installed.

**Make it the default player:** in Finder select a video, press **Cmd+I**, choose MPC-macOS under *Open with*, click **Change All…**. Repeat for other file types.

**Uninstall:** drag the app to the Trash. Settings live in `~/Library/Application Support/MPC-macOS/` and can be deleted by hand.

## Features

* Classic MPC layout: menu bar, seek bar, transport buttons, status bar, always-on-top, borderless and fullscreen modes, playlist panel.
* Menus follow MPC-HC: File, View, Play, Navigate, Favorites, Help, plus the short and long right-click menus (two-finger click or Control-click).
* MPC-HC style key bindings, with **Ctrl shown as Cmd (⌘)** as usual on the Mac: ⌘O open, ⌘←/→ frame step, ⌘↑/↓ playback rate, `[` / `]` A-B points, ⌘B A-B loop … all re-assignable in *View → Options → Player → Keys*. The two keys that clash with macOS differ from MPC-HC: ⌘Q quits (as on every Mac app) and Quick Open is ⌥⌘O.
* Mouse actions per button (left, middle, right, extra buttons, wheel, ⌘+wheel, double-click), configurable.
* Tree-style Options dialog (*View → Options*, also reachable from the application menu).
* Audio/subtitle/video track menus, external subtitles, dubbing (separate audio file), A-B loop, frame stepping, keyframe jumps, go-to-time, playback rate, aspect presets, pan & scan, rotate/flip, custom shaders.
* After-playback actions (nothing, next in folder, close, quit, sleep, shut down, log out, display off, lock), per file or global. *Hibernate* is the same as sleep on macOS.
* Playlist with shuffle, repeat modes, drag & drop, sort, save as `.m3u`; favorites, recent files, resume position, screenshots, thumbnail contact sheets.
* Properties dialog with full **MediaInfo** output.
* Opening files from Finder, the Dock icon and *Open With*; URL/stream playback; disc images and `VIDEO_TS`/`BDMV` folders; cameras and capture devices (File → Open Device).
* Dark and light themes. Hardware decoding through VideoToolbox is handled by mpv.

Differences from the Windows original and the Linux version: the menu bar is the native Mac menu bar (so *Hide Menu* cannot hide it), file associations are set in Finder (see above), and there is no optical-drive access.

## Usage

```
open -a MPC-macOS --args [--fullscreen] [--new-instance] [file | folder | playlist | URL …]
```
or simply open files from Finder, drop them on the window or the Dock icon, or use *File → Open File* (⌘O).

## Building

Everything is driven from the repository root on an Apple-silicon Mac. Details, pitfalls and the rebuild recipe are in [AGENTS.md](AGENTS.md).

```bash
brew install mpv ffmpeg mediainfo dylibbundler
packaging/macos/build-macos.sh      # → build/dist-mac/MPC-macOS.app
packaging/macos/make-dmg.sh         # → dist/MPC-macOS-0.6-arm64.dmg
scripts/make-source-tarball.sh      # → dist/mpc-macos-0.6-source.tar.gz
```

Run from a checkout without building an app: `brew install mpv`, `pip install PySide6-Essentials python-mpv`, then `python3 src/mpc_macos.py`.

## License

GPL-3.0-or-later, see [LICENSE](LICENSE). The app bundles Qt for Python (LGPL-3.0), python-mpv, mpv/libmpv and FFmpeg (GPL), MediaInfo (BSD-2) and further libraries; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The corresponding source of every release is attached to it as `mpc-macos-<version>-source.tar.gz`; the exact versions of the bundled Homebrew software are listed inside the app in `Contents/Resources/third-party-versions.txt`.
