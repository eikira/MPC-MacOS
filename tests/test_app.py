#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end smoke test. Run headless:  xvfb-run -a python3 tests/test_app.py
Needs: ffmpeg (makes a 6 s test clip), libmpv, PySide6, python-mpv.  Exit code 0 = all good."""
import locale
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
tmp = Path(tempfile.mkdtemp())
os.environ["MPC_CONFIG_DIR"] = str(tmp / "cfg")
os.environ.setdefault("QT_QPA_PLATFORM", "cocoa" if sys.platform == "darwin" else "xcb")

clip = tmp / "clip.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=6",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-shortest", "-pix_fmt", "yuv420p", str(clip)],
               check=True)
clips = []
for n in "ab":
    p = tmp / f"{n}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=25:duration=1",
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    clips.append(str(p))

import mpc_macos as m  # noqa: E402
from mpv import MPV  # noqa: E402
from PySide6.QtCore import QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
locale.setlocale(locale.LC_NUMERIC, "C")
m.apply_theme(app, "dark")
w = m.MainWindow(MPV, [str(clip)])
w.show()
results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name, flush=True)


def popup_actions():
    pop = app.activePopupWidget()
    names = [a.text() for a in pop.actions() if not a.isSeparator()] if pop else []
    if pop:
        pop.close()
    return names


def right_click():
    QTest.mouseClick(w.video, Qt.RightButton, Qt.NoModifier, QPoint(100, 80))


steps = []


def step(delay):
    def deco(fn):
        steps.append((delay, fn))
        return fn
    return deco


@step(3000)
def _():
    check("file plays", w.state == "playing" and w.dur > 5)
    check("icon loaded", not w.windowIcon().isNull())
    check("decoder badge shows HW or SW while video plays",
          w.lbl_hw.isVisibleTo(w) and w.lbl_hw.text() in ("HW", "SW"))
    check("badge text helper", m.hwdec_badge("videotoolbox-copy", "h264")[:2] == ("HW", True)
          and m.hwdec_badge("no")[:2] == ("SW", False) and m.hwdec_badge(None)[:2] == ("SW", False)
          and m.hwdec_badge("")[:2] == ("SW", False))
    w.settings["show_hwdec_badge"] = False
    w._update_hw_badge()
    check("badge can be switched off", not w.lbl_hw.isVisibleTo(w))
    w.settings["show_hwdec_badge"] = True
    w._update_hw_badge()
    # regression: an unknown saved dropdown value must survive opening and applying Options
    import mpc_options as O
    w.settings["mouse_right"] = "legacy_value"
    dlg = O.OptionsDialog(w)
    kept = [getter() for key, getter in dlg.bound if key == "mouse_right"]
    check("Options keeps unknown saved dropdown value", kept == ["legacy_value"])
    dlg.deleteLater()
    w.settings["mouse_right"] = "menu_short"
    QTest.mouseClick(w.video, Qt.LeftButton, Qt.NoModifier, QPoint(100, 80))


@step(3400)
def _():
    check("left click pauses on release", w.state == "paused")
    w.toggle_pause()
    w.seek_to(2.0)
    right_click()


@step(3900)
def _():
    names = popup_actions()
    check("short right-click menu opens", "Play/Pause" in names and "Properties" in names)
    w.A["playlist"].trigger()
    w.dock_pl.close()
    right_click()


@step(4400)
def _():
    check("right-click works after playlist closed", len(popup_actions()) > 5)
    w.settings["mouse_right"] = "menu_long"
    right_click()


@step(4900)
def _():
    check("long right-click menu opens", len(popup_actions()) == 6)
    w.pns("inc_size")
    w.pns("rot_cw")
    check("pan&scan zoom/rotate", w.prop_get("video-zoom") > 0 and w.prop_get("video-rotate") == 90)
    w.pns("reset")
    check("pan&scan reset", w.prop_get("video-rotate") == 0)
    w.A["rate_1.5"].trigger()
    check("playback rate", abs(w.prop_get("speed") - 1.5) < 0.01)
    w.set_speed(1.0)
    w.set_after("exit")
    check("after-playback per file", w.effective_after() == "exit")
    w.set_after("nothing")
    w.set_volume(40)
    check("volume", int(w.prop_get("volume")) == 40)
    import mpc_dialogs as D
    d = D.PropertiesDialog(w)
    check("properties dialog builds", d.info.toPlainText() != "")
    check("favorites quick add", (w.quick_add_favorite(), len(w.settings["favorites"]))[1] == 1)
    w.open_files(clips)
    w.set_shuffle(True)
    w.mpv.speed = 8


@step(9000)
def _():
    w.close()
    ok = all(r for _n, r in results)
    print("RESULT:", "ALL PASSED" if ok else "FAILURES", f"({sum(r for _n, r in results)}/{len(results)})")
    app.exit(0 if ok else 1)


for delay, fn in steps:
    QTimer.singleShot(delay, fn)
sys.exit(app.exec())
