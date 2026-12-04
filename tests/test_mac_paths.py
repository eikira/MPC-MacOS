#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""macOS-specific code paths, exercised with MPC_PLATFORM=darwin on any system (no Mac needed):
   xvfb-run -a python3 tests/test_mac_paths.py"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
tmp = Path(tempfile.mkdtemp())
os.environ["MPC_CONFIG_DIR"] = str(tmp / "cfg")
os.environ["MPC_PLATFORM"] = "darwin"
os.environ.setdefault("QT_QPA_PLATFORM", "cocoa" if sys.platform == "darwin" else "xcb")
os.environ["HOME"] = str(tmp)                      # trash and caches go to the temp folder

import mpc_dialogs as D  # noqa: E402
import mpc_macos as m  # noqa: E402
import mpc_platform as P  # noqa: E402
from PySide6.QtCore import QFile, QUrl  # noqa: E402
from PySide6.QtGui import QFileOpenEvent  # noqa: E402

results = []


def check(name, cond):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name, flush=True)


check("platform switch is on", P.IS_MAC)
check("config dir override", P.config_dir() == tmp / "cfg")
for action in ("monitor_off", "lock", "standby", "hibernate", "shutdown", "logoff"):
    cmd = P.power_command(action)
    check(f"power command {action}", cmd and cmd[0] in ("pmset", "osascript"))
check("caffeinate follows our pid", P.keep_awake_command()[-1] == str(os.getpid()))
check("shortcut overrides avoid Cmd+Q clash", P.MAC_SHORTCUTS["quick_open"] != "Ctrl+Q")
P.setup_environment()
check("PATH gets Homebrew", "/opt/homebrew/bin" in os.environ["PATH"].split(os.pathsep))
P.prefer_bundled_libmpv()      # must not raise when no libmpv exists in the Mac locations

# --- Finder / Dock "open file" events
app = m.MacApplication([])
got = []


class FakeWin:
    def remote_open(self, data):
        got.append(data)


app.event(QFileOpenEvent("/tmp/early.mkv"))
check("early open event is queued", app.pending == ["/tmp/early.mkv"])
app.attach(FakeWin())
check("queued file handed over on attach", got and got[0]["files"] == ["/tmp/early.mkv"] and not got[0]["append"])
app.event(QFileOpenEvent(QUrl("file:///tmp/late.mkv")))
check("late open event goes straight to the window", len(got) == 2 and got[1]["files"][0].endswith("late.mkv"))

# --- trash
for sub in ("files", "info"):                       # Linux needs the trash folders to exist; macOS uses Finder's
    (tmp / ".local/share/Trash" / sub).mkdir(parents=True, exist_ok=True)
victim = tmp / "victim.txt"
victim.write_text("x")
moved = QFile.moveToTrash(str(victim))
check("QFile.moveToTrash works", (moved[0] if isinstance(moved, tuple) else moved) and not victim.exists())

# --- dialogs
dlg = D.OpenDeviceDialog(None)
dlg.combo.addItem("0: FaceTime HD Camera", "0")
dlg.combo.setCurrentIndex(0)
check("camera url from list", dlg.url() == "av://avfoundation:0")
dlg.combo.setEditText("Studio Display Camera")
check("camera url from typed name", dlg.url() == "av://avfoundation:Studio Display Camera")

# --- options dialog: builds, keeps unknown saved values
s = m.Settings()
s["mouse_right"] = "menu"          # value written by older versions
from mpv import MPV  # noqa: E402
w = m.MainWindow(MPV, [])
w.settings["mouse_right"] = "menu"
from mpc_options import OptionsDialog  # noqa: E402
o = OptionsDialog(w)
o._apply()
check("options keep an unknown saved value", w.settings["mouse_right"] == "menu")
check("menu roles set", w.A["exit"].menuRole().name == "QuitRole" and w.A["options"].menuRole().name == "PreferencesRole")
check("Cmd+Q is Quit, quick open moved", w.A["exit"].shortcut().toString() == "Ctrl+Q"
      and w.A["quick_open"].shortcut().toString() == "Ctrl+Alt+O")
w.close()
print("RESULT:", "ALL PASSED" if all(results) else "FAILURES", f"({sum(results)}/{len(results)})")
sys.exit(0 if all(results) else 1)
