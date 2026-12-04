# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 MPC-macOS contributors
"""Everything that depends on the operating system lives here (paths, libmpv lookup, power actions ...)."""
import ctypes.util
import glob
import os
import re
import subprocess
import sys
from pathlib import Path

# MPC_PLATFORM=darwin lets the macOS code paths be exercised on another system (tests only).
IS_MAC = os.environ.get("MPC_PLATFORM", sys.platform) == "darwin"
FROZEN = bool(getattr(sys, "frozen", False))

# Shortcuts that would collide with macOS system shortcuts (Cmd+Q is always "Quit").
MAC_SHORTCUTS = {"quick_open": "Ctrl+Alt+O", "exit": "Ctrl+Q"}

BREW_DIRS = ("/opt/homebrew", "/usr/local")


def config_dir():
    if os.environ.get("MPC_CONFIG_DIR"):           # tests and portable setups
        return Path(os.environ["MPC_CONFIG_DIR"])
    if IS_MAC:
        return Path.home() / "Library" / "Application Support" / "MPC-macOS"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "mpc-macos"   # dev runs elsewhere


def contents_dir():
    """<App>.app/Contents when running from the packaged app, else None."""
    if FROZEN:
        return Path(sys.executable).resolve().parent.parent
    return None


def setup_environment():
    """Finder starts apps with a minimal PATH: add the bundled tools (ffmpeg, mediainfo) and Homebrew."""
    cur = os.environ.get("PATH", "")
    parts = cur.split(os.pathsep) if cur else []
    front = [str(Path(sys.executable).resolve().parent)] if FROZEN else []
    back = [d + "/bin" for d in BREW_DIRS if IS_MAC]
    os.environ["PATH"] = os.pathsep.join(
        front + parts + [d for d in back if d not in parts])


def prefer_bundled_libmpv():
    """python-mpv uses ctypes.util.find_library('mpv'), which does not look inside the app bundle
    or in /opt/homebrew/lib: point it at the bundled (or Homebrew) libmpv."""
    found = []
    c = contents_dir()
    if c is not None:
        found += sorted(glob.glob(str(c / "Frameworks" / "mpv-deps" / "libmpv*.dylib")))
    found += [f"{d}/lib/libmpv.dylib" for d in BREW_DIRS if os.path.exists(f"{d}/lib/libmpv.dylib")]
    if not found:
        return
    original = ctypes.util.find_library
    ctypes.util.find_library = lambda name, _o=original: found[0] if name == "mpv" else _o(name)


def power_command(action):
    """argv for an after-playback action, or None when it is not available."""
    if not IS_MAC:
        return None
    system_events = 'tell application "System Events" to '
    return {
        "monitor_off": ["pmset", "displaysleepnow"],
        "lock": ["pmset", "displaysleepnow"],          # locks if "require password immediately" is on
        "standby": ["pmset", "sleepnow"],
        "hibernate": ["pmset", "sleepnow"],            # macOS decides about hibernation itself
        "shutdown": ["osascript", "-e", system_events + "shut down"],
        "logoff": ["osascript", "-e", system_events + "log out"],
    }.get(action)


def keep_awake_command():
    """Command that prevents display and idle sleep for as long as this process lives."""
    return ["caffeinate", "-d", "-i", "-w", str(os.getpid())] if IS_MAC else None


def reveal_in_file_manager(path):
    """Show the file in Finder (selected). Returns False when the platform has no such command."""
    if not IS_MAC:
        return False
    subprocess.Popen(["open", "-R", path])
    return True


def camera_devices():
    """[(index, name)] of video capture devices (AVFoundation), best effort."""
    try:
        out = subprocess.run(["ffmpeg", "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                             capture_output=True, text=True, timeout=10).stderr
    except Exception:
        return []
    devs, in_video = [], False
    for line in out.splitlines():
        if "AVFoundation video devices" in line:
            in_video = True
        elif "AVFoundation audio devices" in line:
            in_video = False
        elif in_video:
            m = re.search(r"\[(\d+)\]\s+(.+)$", line)
            if m:
                devs.append((int(m.group(1)), m.group(2).strip()))
    return devs
