# Third-party software

MPC-macOS itself is GPL-3.0-or-later (see `LICENSE`). The app bundle contains the following; their licenses apply to them. The exact versions bundled in a release are listed in `MPC-macOS.app/Contents/Resources/third-party-versions.txt`; pinned Python versions are in `packaging/versions.env`.

| Component | Used as | License | Source |
|---|---|---|---|
| Qt 6 / PySide6 (Qt for Python) | UI toolkit, shipped as separate dynamic libraries inside the app | LGPL-3.0 (Qt Essentials modules) | https://code.qt.io/cgit/pyside/pyside-setup.git · https://download.qt.io/official_releases/QtForPython/ |
| python-mpv | Python binding for libmpv | GPL-2.0-or-later / LGPL-2.1-or-later | https://github.com/jaseg/python-mpv |
| mpv / libmpv | playback engine, from Homebrew | GPL-2.0-or-later | https://github.com/mpv-player/mpv · https://formulae.brew.sh/formula/mpv |
| FFmpeg | decoding (inside libmpv) and the `ffmpeg` tool for thumbnails, from Homebrew | GPL-2.0-or-later or GPL-3.0-or-later (Homebrew builds enable GPL components such as x264/x265) | https://ffmpeg.org/download.html · https://formulae.brew.sh/formula/ffmpeg |
| libass, libplacebo, dav1d, x264, x265, … | libraries pulled in by mpv and FFmpeg, bundled by `dylibbundler` | ISC, LGPL, BSD, GPL (each library's own) | see `third-party-versions.txt` and https://formulae.brew.sh |
| MediaInfo | Properties → Media Info, from Homebrew | BSD-2-Clause | https://mediaarea.net/en/MediaInfo |
| CPython | Python runtime, packaged by PyInstaller | PSF-2.0 | https://www.python.org/downloads/source/ |
| PyInstaller | app bundler (its bootloader is part of the app) | GPL-2.0-or-later with the bootloader exception | https://github.com/pyinstaller/pyinstaller |

**LGPL note.** Qt and PySide6 are used unmodified as separate libraries in `MPC-macOS.app/Contents/Frameworks`, so they can be replaced by a modified build of the same version.
