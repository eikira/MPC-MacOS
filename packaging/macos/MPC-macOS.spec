# -*- mode: python ; coding: utf-8 -*-
# PyInstaller recipe for MPC-macOS.app.  Do not call directly: packaging/macos/build-macos.sh runs it.
import re
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent.parent          # noqa: F821  (SPECPATH is provided by PyInstaller)
SRC = ROOT / "src"
VERSION = re.search(r'APP_VERSION = "([^"]+)"', (SRC / "mpc_macos.py").read_text()).group(1)
BUNDLE_ID = "io.github.mpcmacos.MPC-macOS"             # replaced by scripts/set-github-user.sh

# Qt parts the player never loads
EXCLUDES = ["PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuick3D",
            "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtDesigner", "PySide6.QtHelp",
            "PySide6.QtTest", "PySide6.QtSql", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
            "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.Qt3DCore", "tkinter", "numpy"]

VIDEO_EXT = "mkv mp4 m4v avi mov wmv flv webm ts m2ts mts mpg mpeg vob ogv 3gp divx rm rmvb asf".split()
AUDIO_EXT = "mp3 flac ogg oga opus wav m4a aac wma ac3 dts mka ape wv aiff".split()

a = Analysis([str(SRC / "mpc_macos.py")], pathex=[str(SRC)], binaries=[],     # noqa: F821
             datas=[(str(SRC / "mpc-macos.svg"), ".")], hiddenimports=["mpv"], excludes=EXCLUDES)
pyz = PYZ(a.pure)                                                              # noqa: F821
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="MPC-macOS",         # noqa: F821
          console=False, argv_emulation=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MPC-macOS")   # noqa: F821
app = BUNDLE(coll, name="MPC-macOS.app", icon=str(ROOT / "assets" / "mpc-macos.icns"),   # noqa: F821
             bundle_identifier=BUNDLE_ID, version=VERSION, info_plist={
    "CFBundleName": "MPC-macOS",
    "CFBundleDisplayName": "MPC-macOS",
    "CFBundleShortVersionString": VERSION,
    "CFBundleVersion": VERSION,
    "LSMinimumSystemVersion": "14.0",
    "LSApplicationCategoryType": "public.app-category.video",
    "NSHighResolutionCapable": True,
    "NSHumanReadableCopyright": "GPL-3.0-or-later. Inspired by MPC-HC; contains no MPC-HC code.",
    "NSCameraUsageDescription": "MPC-macOS can play from a camera or capture device when you choose File > Open Device.",
    "NSMicrophoneUsageDescription": "MPC-macOS can play the sound of a capture device when you choose File > Open Device.",
    "NSDesktopFolderUsageDescription": "MPC-macOS opens the media files you choose.",
    "CFBundleDocumentTypes": [
        {"CFBundleTypeName": "Video", "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate",
         "LSItemContentTypes": ["public.movie", "public.mpeg-4", "com.apple.quicktime-movie", "public.avi"],
         "CFBundleTypeExtensions": VIDEO_EXT},
        {"CFBundleTypeName": "Audio", "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate",
         "LSItemContentTypes": ["public.audio", "public.mp3", "public.mpeg-4-audio"],
         "CFBundleTypeExtensions": AUDIO_EXT},
        {"CFBundleTypeName": "Playlist", "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate",
         "CFBundleTypeExtensions": ["m3u", "m3u8", "pls"]},
    ],
})
