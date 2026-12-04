# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 MPC-macOS contributors
"""Commands behind the MPC-HC style menus (mixed into MainWindow)."""
import os
import random
import re
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QFile, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QMessageBox

import mpc_dialogs as D
import mpc_platform as P


def natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


AFTER_LABELS = {
    "nothing": "Do nothing", "next_in_folder": "Play next file in the folder",
    "monitor_off": "Turn off the monitor", "exit": "Exit", "standby": "Stand by",
    "hibernate": "Hibernate", "shutdown": "Shut down", "logoff": "Log off", "lock": "Lock",
    "close": "Close file"}
RATES = [0.25, 0.5, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 3.0, 4.0, 6.0, 8.0]


class Commands:
    # ------------------------------------------------------------------ file
    def open_file_url(self):
        dlg = D.OpenDialog(self)
        if not dlg.exec():
            return
        target, dub, add_only = dlg.result_values()
        if not target:
            return
        if add_only:
            self.open_files([target], replace=False, play=False)
        else:
            self._pending_dub = dub or None
            self.open_files([target])

    def reopen(self):
        if self.index >= 0:
            self.play_index(self.index)

    def close_file(self):
        self.stop_and_clear()

    def _local(self):
        return bool(self.path) and "://" not in self.path and os.path.isfile(self.path)

    def save_copy(self):
        if not self._local():
            QMessageBox.information(self, "Save As", "Only local files can be copied.")
            return
        dst, _ = QFileDialog.getSaveFileName(self, "Save As", os.path.basename(self.path))
        if dst:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                shutil.copy2(self.path, dst)
            except Exception as e:
                QMessageBox.warning(self, "Save As", str(e))
            finally:
                QApplication.restoreOverrideCursor()

    def save_thumbnails(self):
        if self.state == "stopped":
            return
        D.ThumbnailsDialog(self).exec()

    def save_subtitle(self):
        ext = [t for t in self.tracks if t.get("type") == "sub" and t.get("selected")
               and t.get("external-filename")]
        if not ext:
            QMessageBox.information(self, "Save Subtitle", "No external subtitle file is active.")
            return
        src = ext[0]["external-filename"]
        dst, _ = QFileDialog.getSaveFileName(self, "Save Subtitle", os.path.basename(src))
        if dst:
            try:
                shutil.copy2(src, dst)
            except Exception as e:
                QMessageBox.warning(self, "Save Subtitle", str(e))

    def open_location(self):
        if self._local():
            self._reveal(self.path)

    def _reveal(self, path):
        if not P.reveal_in_file_manager(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def move_to_trash(self):
        if not self._local():
            return
        path = self.path
        if QMessageBox.question(self, "Move to Trash", f"Move this file to the trash?\n\n{path}") \
                != QMessageBox.Yes:
            return
        i = self.index
        self.stop()
        moved = QFile.moveToTrash(path)             # Finder's Trash on macOS
        ok = moved[0] if isinstance(moved, tuple) else bool(moved)
        if not ok:
            QMessageBox.warning(self, "Move to Trash", "Could not move the file to the trash.")
            return
        if 0 <= i < len(self.playlist) and self.playlist[i] == path:
            self.list.takeItem(i)
            del self.playlist[i]
            self.index = -1

    def open_device(self):
        dlg = D.OpenDeviceDialog(self)
        if dlg.exec() and dlg.device():
            self.open_files([dlg.url()])

    def open_directory(self):
        d = QFileDialog.getExistingDirectory(self, "Open Directory", self.settings["last_dir"])
        if d:
            self.settings["last_dir"] = d
            self.open_files([d])

    def open_iso(self):
        f, _ = QFileDialog.getOpenFileName(self, "Open Disc Image", self.settings["last_dir"],
                                           "Disc images (*.iso *.img *.udf);;All files (*)")
        if f:
            self.open_disc_path(f, "dvd://")

    def open_disc_path(self, path, kind=None):
        p = Path(path)
        if kind is None:
            kind = "bd://" if ((p / "BDMV").exists() or p.name == "BDMV") else "dvd://"
        opt = {"bd://": "bluray-device", "dvd://": "dvd-device", "cdda://": "cdrom-device"}[kind]
        try:
            self.mpv.command("set", opt, str(path))
        except Exception as e:
            QMessageBox.warning(self, "Open Disc", str(e))
            return
        self.disc_dir = str(path)
        self.playlist, self.index = [kind], -1
        self.list.clear()
        self.list.addItem(os.path.basename(str(path)) or str(path))
        self.play_index(0)

    def fill_disc_menu(self, m):
        m.clear()
        for dev in sorted(str(p) for p in Path("/dev").glob("sr*")):
            m.addAction(f"DVD / Blu-ray in {dev}", lambda d=dev: self.open_disc_path(d, "dvd://"))
            m.addAction(f"Audio CD in {dev}", lambda d=dev: self.open_disc_path(d, "cdda://"))
        if m.actions():
            m.addSeparator()
        m.addAction("Open ISO image…", self.open_iso)
        m.addAction("Open VIDEO_TS / BDMV folder…", self.open_disc)

    # ------------------------------------------------------------------ view
    def toggle_caption_menu(self):
        """Ctrl+0: menu + title bar -> no menu -> no menu and no title bar."""
        self._caption_state = (self._caption_state + 1) % 3
        s = self._caption_state
        self.menuBar().setVisible(s == 0 and self.view_mode == "normal")
        frameless = s == 2
        if not self.fs and frameless != bool(self.windowFlags() & Qt.FramelessWindowHint):
            geo = self.geometry()
            self.setWindowFlag(Qt.FramelessWindowHint, frameless)
            self.show()
            self.setGeometry(geo)
        self.video.drag_enabled = frameless
        self.osd(["Title bar and menu", "Title bar only", "Borderless"][s])

    def set_dark_theme(self, on):
        self.settings["theme"] = "dark" if on else "light"
        self.apply_settings()

    def zoom_autofit(self, larger_only=False):
        vp = self.prop_get("video-params") or {}
        if not vp.get("dw"):
            return
        w, h = vp["dw"], vp["dh"]
        scr = self.screen().availableGeometry()
        fit = min(scr.width() * 0.85 / w, scr.height() * 0.80 / h)
        f = min(1.0, fit) if larger_only else min(self.settings["autofit_percent"] / 100, fit)
        self.zoom_window(f)

    def vf_mode(self, mode):
        self.mpv.keepaspect = "no" if mode == "stretch" else "yes"
        self.mpv.panscan = {"stretch": 0.0, "inside": 0.0, "zoom1": 0.5, "zoom2": 0.75, "outside": 1.0}[mode]
        self.osd({"stretch": "Stretch to window", "inside": "Touch window from inside",
                  "zoom1": "Zoom 1", "zoom2": "Zoom 2", "outside": "Touch window from outside"}[mode])

    def ar_next(self):
        acts = self.ar_actions
        cur = next((i for i, a in enumerate(acts) if a.isChecked()), 0)
        acts[(cur + 1) % len(acts)].setChecked(True)

    def pns(self, op):
        m = self.mpv

        def fnum(name, d=0.0):
            try:
                return float(self.prop_get(name, d))
            except (TypeError, ValueError):
                return d

        def aspect():
            ov = fnum("video-aspect-override", -1)
            if ov > 0:
                return ov
            vp = self.prop_get("video-params") or {}
            return float(vp.get("aspect") or 1.7778)
        try:
            if op == "inc_size":
                m.video_zoom = fnum("video-zoom") + 0.05
            elif op == "dec_size":
                m.video_zoom = fnum("video-zoom") - 0.05
            elif op == "inc_width":
                m.video_aspect_override = aspect() * 1.02
            elif op == "dec_width":
                m.video_aspect_override = aspect() / 1.02
            elif op == "inc_height":
                m.video_aspect_override = aspect() / 1.02
            elif op == "dec_height":
                m.video_aspect_override = aspect() * 1.02
            elif op in ("left", "right", "up", "down"):
                axis, sign = {"left": ("video-pan-x", 1), "right": ("video-pan-x", -1),
                              "up": ("video-pan-y", 1), "down": ("video-pan-y", -1)}[op]
                m[axis] = fnum(axis) + 0.01 * sign
            elif op == "center":
                m.video_pan_x = 0
                m.video_pan_y = 0
            elif op in ("rot_cw", "rot_ccw"):
                m.video_rotate = int((fnum("video-rotate") + (90 if op == "rot_cw" else -90)) % 360)
            elif op == "flip":
                m.command("vf", "toggle", "vflip")
            elif op == "mirror":
                m.command("vf", "toggle", "hflip")
            elif op in ("scale_tv", "scale_wide", "scale_ultra"):
                m.video_aspect_override = {"scale_tv": 16 / 9, "scale_wide": 2.35, "scale_ultra": 2.39}[op]
                m.panscan = 1.0
            elif op == "reset":
                self.reset_pan()
                m.video_aspect_override = -1
                m.panscan = 0.0
                m.video_rotate = 0
                self.setp("vf", "")
                self.A["vf_inside"].setChecked(True)
                self.ar_actions[0].setChecked(True)
        except Exception as e:
            print("pan&scan:", e)

    def toggle_fullscreen_secondary(self):
        if self.fs:
            self.toggle_fullscreen()
            return
        screens = QApplication.screens()
        cur = self.screen()
        others = [i for i, s in enumerate(screens) if s is not cur]
        self._fs_mon_ovr = others[0] if others else None
        self.toggle_fullscreen()

    def osd_show_filename(self):
        self.osd(self._title() or "", 2000)

    def toggle_osd_time(self, on):
        self._osd_time = bool(on)
        self._osd_last = -1
        self._update_osd_time()

    def _update_osd_time(self):
        try:
            if self._osd_time and self.state != "stopped":
                t = f"{D.fmt_hms(self.pos)} / {D.fmt_hms(self.dur)}"
                self.mpv.command("osd-overlay", "5", "ass-events", "{\\an9\\fs34\\bord2}" + t)
            else:
                self.mpv.command("osd-overlay", "5", "none", "")
        except Exception:
            pass

    # ------------------------------------------------------------------ play
    def sync_rate(self, v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return
        for r, a in self.rate_actions:
            a.blockSignals(True)
            a.setChecked(abs(r - v) < 0.005)
            a.blockSignals(False)

    def filter_lines(self):
        g = self.prop_get
        vp = g("video-params") or {}
        return [("Source", g("file-format", "-")),
                ("Video decoder", f"{g('video-codec', '-')} (hwdec: {g('hwdec-current', 'no')})"),
                ("Video output", f"{g('current-vo', '-')}  {vp.get('pixelformat', '')}"),
                ("Audio decoder", g("audio-codec-name", "-")),
                ("Audio output", g("current-ao", "-"))]

    def copy_filters(self):
        QGuiApplication.clipboard().setText("\n".join(f"{k}: {v}" for k, v in self.filter_lines()))

    def fill_filters(self, m):
        m.clear()
        if self.state == "stopped":
            m.addAction("(nothing playing)").setEnabled(False)
        else:
            for k, v in self.filter_lines():
                m.addAction(f"{k}: {v}").setEnabled(False)
        m.addSeparator()
        m.addAction(self.A["filters_copy"])

    def shader_add(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add shaders", self.settings["last_dir"],
                                                "GLSL shaders (*.glsl *.hook *.frag);;All files (*)")
        if files:
            self.settings["shaders"] = list(self.settings["shaders"]) + files
            self.settings.save()
            self._apply_shaders()

    def shader_remove(self, path):
        self.settings["shaders"] = [p for p in self.settings["shaders"] if p != path]
        self.settings.save()
        self._apply_shaders()

    def shader_clear(self):
        self.settings["shaders"] = []
        self.settings.save()
        self._apply_shaders()

    def _apply_shaders(self):
        self.setp("glsl-shaders", ":".join(self.settings["shaders"]))
        self.osd(f"Shaders: {len(self.settings['shaders'])} active")

    def fill_shaders(self, m):
        m.clear()
        m.addAction(self.A["shader_add"])
        for p in self.settings["shaders"]:
            a = m.addAction(os.path.basename(p))
            a.setCheckable(True)
            a.setChecked(True)
            a.setToolTip("Click to remove")
            a.triggered.connect(lambda _c, p=p: self.shader_remove(p))
        if self.settings["shaders"]:
            m.addSeparator()
            m.addAction(self.A["shader_clear"])

    def audio_dub(self):
        if self.state == "stopped":
            return
        f, _ = QFileDialog.getOpenFileName(self, "Load audio file", self.settings["last_dir"],
                                           "Audio (*.mka *.ac3 *.dts *.mp3 *.flac *.aac *.ogg);;All files (*)")
        if f:
            self.mpv.command("audio-add", f, "select")

    def prev_audio(self):
        if self.state != "stopped":
            self.mpv.command("cycle", "audio", "down")
            QTimer.singleShot(150, lambda: self.osd(f"Audio: {self._sel_label('audio')}"))

    def prev_sub(self):
        if self.state != "stopped":
            self.mpv.command("cycle", "sub", "down")
            QTimer.singleShot(150, lambda: self.osd(f"Subtitle: {self._sel_label('sub')}"))

    def toggle_normalize(self, *_):
        self.settings["audio_normalize"] = not self.settings["audio_normalize"]
        self.setp("af", "lavfi=[dynaudnorm=f=250:g=15]" if self.settings["audio_normalize"] else "")
        self.osd("Normalize: " + ("on" if self.settings["audio_normalize"] else "off"))

    def set_secondary_sub(self, sid):
        self.setp("secondary-sid", sid)

    def sub_reload(self):
        try:
            self.mpv.command("sub-reload")
        except Exception:
            pass

    def sub_pos_step(self, d):
        v = max(0, min(100, int(float(self.prop_get("sub-pos", 100))) + d))
        self.setp("sub-pos", v)
        self.osd(f"Subtitle position: {v}")

    def sub_size_step(self, d):
        v = max(0.2, min(4.0, float(self.prop_get("sub-scale", 1.0)) + d))
        self.setp("sub-scale", v)
        self.osd(f"Subtitle size: {v:.1f}x")

    def toggle_override_style(self, on):
        self.settings["sub_override_ass"] = bool(on)
        self.setp("sub-ass-override", "force" if on else "no")

    def color_step(self, prop, d):
        v = max(-100, min(100, int(float(self.prop_get(prop, 0))) + d))
        self.setp(prop, v)
        self.settings[prop] = v
        self.osd(f"{prop.capitalize()}: {v}")

    def color_reset(self):
        for p in ("brightness", "contrast", "saturation", "gamma", "hue"):
            self.setp(p, 0)
            self.settings[p] = 0
        self.osd("Colour settings reset")

    # -------------------------------------------------------- after playback
    def set_after(self, key):
        self.after_override = (self.path, key)
        self.osd("After playback: " + AFTER_LABELS[key])

    def effective_after(self):
        ov = self.after_override
        if ov and ov[0] == self.path:
            return ov[1]
        a = self.settings["after_playback"]
        return {"suspend": "standby", "poweroff": "shutdown"}.get(a, a)

    def _after_playback(self):
        a = self.effective_after()
        self.after_override = None
        if a == "next_in_folder":
            nxt = self.folder_neighbor(1)
            if nxt:
                self.open_files([nxt], replace=False)
        elif a == "close":
            self.stop_and_clear()
        elif a == "exit":
            self.close()
        elif a in ("monitor_off", "lock"):
            try:
                subprocess.Popen(P.power_command(a))
            except Exception as e:
                QMessageBox.warning(self, "MPC-macOS", str(e))
        elif a in ("standby", "hibernate", "shutdown", "logoff"):
            label = {"standby": "Standing by", "hibernate": "Hibernating", "shutdown": "Shutting down",
                     "logoff": "Logging off"}[a]
            box = QMessageBox(QMessageBox.Question, "MPC-macOS", "", QMessageBox.Cancel, self)
            left = [30]
            timer = QTimer(box)

            def tick():
                left[0] -= 1
                box.setText(f"{label} in {left[0]} seconds.")
                if left[0] <= 0:
                    timer.stop()
                    box.done(QMessageBox.Ok)
            box.setText(f"{label} in 30 seconds.")
            timer.timeout.connect(tick)
            timer.start(1000)
            if box.exec() == QMessageBox.Ok:
                try:
                    subprocess.Popen(P.power_command(a))
                except Exception as e:
                    QMessageBox.warning(self, "MPC-macOS", str(e))

    # ------------------------------------------------------------- navigate
    def folder_neighbor(self, d):
        if not self.path or "://" in self.path:
            return None
        MEDIA_SUFFIXES = self.MEDIA_SUFFIXES
        dd = os.path.dirname(self.path)
        try:
            names = sorted((f for f in os.listdir(dd) if Path(f).suffix.lower() in MEDIA_SUFFIXES),
                           key=natural_key)
            j = names.index(os.path.basename(self.path)) + d
            return os.path.join(dd, names[j]) if 0 <= j < len(names) else None
        except Exception:
            return None

    def next_index(self):
        n = len(self.playlist)
        if self.shuffle and n > 1:
            self._played.add(self.index)
            left = [i for i in range(n) if i not in self._played]
            if not left:
                if self.settings["repeat"] != "playlist":
                    return None
                self._played = {self.index}
                left = [i for i in range(n) if i != self.index]
            return random.choice(left)
        return self.index + 1 if self.index + 1 < n else None

    def navigate_step(self, d):
        """PgUp/PgDn: chapter first, then playlist, then neighbouring file in the folder."""
        if self.state == "stopped" and self.playlist:
            self.play_index(max(0, self.index))
            return
        cur = self.prop_get("chapter", -1)
        cur = -1 if cur is None else cur
        if d > 0:
            if self.chapters and cur + 1 < len(self.chapters):
                self.mpv.command("set", "chapter", str(cur + 1))
                return
            n = self.next_index()
            if n is not None:
                self.play_index(n)
                return
            nxt = self.folder_neighbor(1)
            if nxt:
                self.open_files([nxt], replace=False)
        else:
            if self.chapters and cur > 0 and self.pos > 3:
                self.mpv.command("set", "chapter", str(cur - 1))
                return
            if self.index > 0:
                self.play_index(self.index - 1)
                return
            prv = self.folder_neighbor(-1)
            if prv:
                self.playlist.insert(0, prv)
                self.list.insertItem(0, os.path.basename(prv))
                self.index = 0
                self.play_index(0)
            elif self.state != "stopped":
                self.seek_to(0, True)

    def jump_keyframe(self, d):
        if self.state != "stopped":
            try:
                self.mpv.seek(d, "relative", "keyframes")
            except Exception:
                pass

    def goto_dialog(self):
        if self.state == "stopped":
            return
        dlg = D.GoToDialog(self)
        if dlg.exec():
            t = dlg.target()
            if t is not None:
                self.seek_to(t, True)

    def goto_sub(self, d):
        if self.state != "stopped":
            try:
                self.mpv.command("sub-seek", str(d))
            except Exception:
                pass

    def fill_chapters(self, m):
        m.clear()
        if not self.chapters:
            m.addAction("(none)").setEnabled(False)
            return
        cur = self.prop_get("chapter", -1)
        for i, c in enumerate(self.chapters):
            a = m.addAction(f"{i + 1}. {c.get('title') or 'Chapter'}   {D.fmt_hms(c.get('time', 0))}")
            a.setCheckable(True)
            a.setChecked(i == cur)
            a.triggered.connect(lambda _c, i=i: self.mpv.command("set", "chapter", str(i)))

    # ------------------------------------------------------------ favorites
    def _fav_entry(self, name, remember):
        return {"path": self.path, "pos": self.pos if remember else 0, "name": name,
                "disc": self.disc_dir}

    def add_favorite(self):
        if not self.path or self.state == "stopped":
            return
        dlg = D.AddFavoriteDialog(self, self._title() or os.path.basename(self.path))
        if dlg.exec():
            self.settings["favorites"].append(self._fav_entry(dlg.name.text().strip(), dlg.remember.isChecked()))
            self.settings.save()

    def quick_add_favorite(self):
        if self.path and self.state != "stopped":
            self.settings["favorites"].append(self._fav_entry(self._title() or os.path.basename(self.path), True))
            self.settings.save()
            self.osd("Added to favorites")

    def organize_favorites(self):
        D.OrganizeFavoritesDialog(self).exec()

    def fill_favorites(self, m):
        m.clear()
        self.A["fav_add"].setEnabled(self.state != "stopped")
        self.A["fav_quick"].setEnabled(self.state != "stopped")
        self.A["fav_organize"].setEnabled(bool(self.settings["favorites"]))
        for k in ("fav_add", "fav_quick", "fav_organize"):
            m.addAction(self.A[k])
        if self.settings["favorites"]:
            m.addSeparator()
        for f in self.settings["favorites"]:
            name = f.get("name") or os.path.basename(f["path"])
            pos = f"   [{D.fmt_hms(f['pos'])}]" if f.get("pos") else ""
            m.addAction(name.replace("&", "&&") + pos, lambda f=f: self._open_fav(f))

    def _open_fav(self, f):
        if f.get("disc"):
            self.settings["positions"][f"{f['path']}|{f['disc']}"] = f.get("pos", 0)
            prev = self.settings["remember_disc_position"]
            self.settings["remember_disc_position"] = True
            self.open_disc_path(f["disc"], f["path"] if f["path"].endswith("://") else None)
            self.settings["remember_disc_position"] = prev
            return
        if f.get("pos"):
            self.settings["positions"][f["path"]] = f["pos"]
        prev = self.settings["remember_position"]
        self.settings["remember_position"] = True
        self.open_files([f["path"]])
        self.settings["remember_position"] = prev

    # ---------------------------------------------------------------- recent
    def fill_recent(self, m):
        m.clear()
        items = self.settings["recent"][:int(self.settings["recent_count"])]
        if not items:
            m.addAction("(empty)").setEnabled(False)
            return
        for p in items:
            m.addAction((os.path.basename(p) if "://" not in p else p).replace("&", "&&"),
                        lambda p=p: self.open_files([p]))
        m.addSeparator()
        m.addAction("Clear List", lambda: self.settings.__setitem__("recent", []))

    # ----------------------------------------------------------------- help
    def cli_help(self):
        D.TextDialog(self, "Command Line Switches", (
            "mpc-macos [options] [files, folders, playlists or URLs]\n\n"
            "  -f, --fullscreen     start in fullscreen\n"
            "  --new-instance       do not hand the files to a running player\n"
            "  -h, --help           show this help\n\n"
            "Several files are added to the playlist in the order given.\n"
            "Depending on Options > Player, files are opened in the running player\n"
            "(replace or append) or in a new one."), (520, 260)).exec()

    # -------------------------------------------------------------- playlist
    def playlist_context(self, pos):
        m = QMenu(self)
        r = self.list.currentRow()
        a = m.addAction("Open", lambda: self.play_index(r))
        a.setEnabled(r >= 0)
        m.addSeparator()
        m.addAction("Add…", self.add_files_dialog)
        m.addAction("Add Directory…", self._playlist_add_dir)
        m.addAction("Remove", self._playlist_remove).setEnabled(r >= 0)
        m.addAction("Clear", self._playlist_clear)
        m.addSeparator()
        sh = m.addAction("Shuffle")
        sh.setCheckable(True)
        sh.setChecked(self.shuffle)
        sh.toggled.connect(self.set_shuffle)
        sort = m.addMenu("Sort")
        sort.addAction("By name", lambda: self._playlist_sort(lambda p: natural_key(os.path.basename(p))))
        sort.addAction("By name, reversed", lambda: self._playlist_sort(lambda p: natural_key(os.path.basename(p)), True))
        sort.addAction("By date modified", lambda: self._playlist_sort(
            lambda p: os.path.getmtime(p) if os.path.exists(p) else 0))
        m.addSeparator()
        m.addAction("Save As…", self.playlist_save)
        m.addAction("Copy to Clipboard", lambda: QGuiApplication.clipboard().setText("\n".join(self.playlist)))
        loc = m.addAction("Show in Finder" if P.IS_MAC else "Open Containing Folder",
                          lambda: self._reveal(self.playlist[r]))
        loc.setEnabled(0 <= r < len(self.playlist) and "://" not in self.playlist[r])
        m.exec(pos)

    def _playlist_add_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Add directory", self.settings["last_dir"])
        if d:
            self.open_files([d], replace=False, play=self.index < 0)

    def _playlist_sort(self, key, reverse=False):
        cur = self.path
        self.playlist.sort(key=key, reverse=reverse)
        self.list.clear()
        for p in self.playlist:
            self.list.addItem(os.path.basename(p) if "://" not in p else p)
        self.index = self.playlist.index(cur) if cur in self.playlist else -1
        self._refresh_playlist_marks()

    def playlist_save(self):
        f, _ = QFileDialog.getSaveFileName(self, "Save playlist", "playlist.m3u", "M3U playlist (*.m3u)")
        if f:
            Path(f).write_text("#EXTM3U\n" + "\n".join(self.playlist) + "\n")

    def set_shuffle(self, on):
        self.shuffle = bool(on)
        self._played = set()
        self.A["shuffle"].blockSignals(True)
        self.A["shuffle"].setChecked(self.shuffle)
        self.A["shuffle"].blockSignals(False)
        self.osd("Shuffle: " + ("on" if on else "off"))

    # ----------------------------------------------------------------- misc
