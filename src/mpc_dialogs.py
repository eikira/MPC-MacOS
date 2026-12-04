# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 MPC-macOS contributors
"""Dialogs of the player: Open, Go To, Favorites, Properties (MediaInfo), Thumbnails, Device."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QColor, QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QMessageBox, QPlainTextEdit, QProgressDialog,
                               QPushButton, QRadioButton, QSpinBox, QTabWidget, QVBoxLayout,
                               QWidget, QApplication)

import mpc_platform as P


def fmt_hms(t, ms=False):
    t = max(0.0, float(t or 0))
    h, m, s = int(t // 3600), int(t // 60 % 60), t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}" if ms else f"{h:02d}:{m:02d}:{int(s):02d}"


def parse_hms(text):
    try:
        parts = [float(p) for p in text.strip().split(":")]
    except ValueError:
        return None
    t = 0.0
    for p in parts:
        t = t * 60 + p
    return t


def _mono():
    f = QFont("monospace")
    f.setStyleHint(QFont.Monospace)
    return f


# ----------------------------------------------------------------------------
class OpenDialog(QDialog):
    """File > Open File/URL... (the classic 'Open' box with Dub field)."""

    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle("Open")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Type the address of a movie or audio file (local or Internet) or a "
                           "playlist and the player will open it for you."))
        g = QGridLayout()
        v.addLayout(g)
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.addItems(win.settings["recent"][:20])
        self.combo.setCurrentText("")
        self.combo.setMinimumWidth(380)
        b1 = QPushButton("Browse…")
        b1.clicked.connect(lambda: self._browse(self.combo, False))
        self.dub = QComboBox()
        self.dub.setEditable(True)
        self.dub.setCurrentText("")
        b2 = QPushButton("Browse…")
        b2.clicked.connect(lambda: self._browse(self.dub, True))
        g.addWidget(QLabel("Open:"), 0, 0)
        g.addWidget(self.combo, 0, 1)
        g.addWidget(b1, 0, 2)
        g.addWidget(QLabel("Dub:"), 1, 0)
        g.addWidget(self.dub, 1, 1)
        g.addWidget(b2, 1, 2)
        self.add_only = QCheckBox("Add to playlist without opening")
        v.addWidget(self.add_only)
        self.win = win
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _browse(self, combo, audio):
        MEDIA_FILTER = self.win.MEDIA_FILTER
        flt = "Audio files (*.mka *.ac3 *.dts *.mp3 *.flac *.aac);;All files (*)" if audio else MEDIA_FILTER
        f, _ = QFileDialog.getOpenFileName(self, "Open", self.win.settings["last_dir"], flt)
        if f:
            combo.setCurrentText(f)
            self.win.settings["last_dir"] = os.path.dirname(f)

    def result_values(self):
        return self.combo.currentText().strip(), self.dub.currentText().strip(), self.add_only.isChecked()


# ----------------------------------------------------------------------------
class GoToDialog(QDialog):
    """Navigate > Go To...  (time or frame number)."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Go To...")
        v = QVBoxLayout(self)
        g = QGridLayout()
        v.addLayout(g)
        self.r_time = QRadioButton("Time")
        self.r_frame = QRadioButton("Frame")
        self.r_time.setChecked(True)
        self.e_time = QLineEdit(fmt_hms(win.pos, True))
        fps = float(win.prop_get("container-fps", 0) or 0)
        self.fps = fps
        cur = int(win.pos * fps) if fps else 0
        self.e_frame = QLineEdit(str(cur))
        g.addWidget(self.r_time, 0, 0)
        g.addWidget(self.e_time, 0, 1)
        g.addWidget(QLabel("hh:mm:ss.ms"), 0, 2)
        g.addWidget(self.r_frame, 1, 0)
        g.addWidget(self.e_frame, 1, 1)
        g.addWidget(QLabel(f"{fps:.3f} fps" if fps else "unknown fps"), 1, 2)
        self.e_time.textEdited.connect(lambda: self.r_time.setChecked(True))
        self.e_frame.textEdited.connect(lambda: self.r_frame.setChecked(True))
        self.r_frame.setEnabled(bool(fps))
        self.e_frame.setEnabled(bool(fps))
        bb = QDialogButtonBox()
        go = bb.addButton("Go!", QDialogButtonBox.AcceptRole)
        go.setDefault(True)
        bb.addButton(QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def target(self):
        if self.r_frame.isChecked() and self.fps:
            try:
                return int(self.e_frame.text()) / self.fps
            except ValueError:
                return None
        return parse_hms(self.e_time.text())


# ----------------------------------------------------------------------------
class AddFavoriteDialog(QDialog):
    def __init__(self, win, default_name):
        super().__init__(win)
        self.setWindowTitle("Add Favorite")
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Name:"))
        self.name = QLineEdit(default_name)
        v.addWidget(self.name)
        self.remember = QCheckBox("Remember position")
        self.remember.setChecked(True)
        v.addWidget(self.remember)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)


class OrganizeFavoritesDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Organize Favorites")
        self.resize(480, 360)
        self.favs = [dict(f) for f in win.settings["favorites"]]
        h = QHBoxLayout(self)
        self.list = QListWidget()
        h.addWidget(self.list, 1)
        col = QVBoxLayout()
        h.addLayout(col)
        for text, slot in (("Rename", self.rename), ("Up", lambda: self.move(-1)),
                           ("Down", lambda: self.move(1)), ("Delete", self.delete)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            col.addWidget(b)
        col.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        col.addWidget(bb)
        self.refresh()

    def refresh(self, row=0):
        self.list.clear()
        for f in self.favs:
            name = f.get("name") or os.path.basename(f["path"])
            pos = f" [{fmt_hms(f['pos'])}]" if f.get("pos") else ""
            self.list.addItem(name + pos)
        if self.favs:
            self.list.setCurrentRow(max(0, min(row, len(self.favs) - 1)))

    def rename(self):
        r = self.list.currentRow()
        if r < 0:
            return
        from PySide6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(self, "Rename", "Name:", text=self.favs[r].get("name")
                                        or os.path.basename(self.favs[r]["path"]))
        if ok and text.strip():
            self.favs[r]["name"] = text.strip()
            self.refresh(r)

    def move(self, d):
        r = self.list.currentRow()
        n = r + d
        if 0 <= r < len(self.favs) and 0 <= n < len(self.favs):
            self.favs[r], self.favs[n] = self.favs[n], self.favs[r]
            self.refresh(n)

    def delete(self):
        r = self.list.currentRow()
        if 0 <= r < len(self.favs):
            del self.favs[r]
            self.refresh(r)

    def _ok(self):
        self.win.settings["favorites"] = self.favs
        self.win.settings.save()
        self.accept()


# ----------------------------------------------------------------------------
class PropertiesDialog(QDialog):
    """File > Properties: Details / Clip / Media Info."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        g = win.prop_get
        self.setWindowTitle("Properties")
        self.resize(580, 460)
        v = QVBoxLayout(self)
        tabs = QTabWidget()
        v.addWidget(tabs, 1)

        tracks = win.tracks
        vt = next((t for t in tracks if t.get("type") == "video"), {})
        at = next((t for t in tracks if t.get("type") == "audio"), {})
        size = g("file-size", 0) or 0
        details = [
            ("Clip", win._title()),
            ("Location", win.path or ""),
            ("Format", g("file-format", "")),
            ("Duration", fmt_hms(win.dur)),
            ("Size", f"{size / 1048576:.2f} MiB ({size:,} bytes)"),
            ("Video", f"{vt.get('codec', '-')}  {vt.get('demux-w', '?')}x{vt.get('demux-h', '?')}  "
                      f"{vt.get('demux-fps', 0) or 0:.3f} fps"),
            ("Audio", f"{at.get('codec', '-')}  {at.get('demux-channel-count', '?')} ch  "
                      f"{at.get('demux-samplerate', '?')} Hz"),
            ("Decoder", f"{g('video-codec', '-')}  (hwdec: {g('hwdec-current', 'no')})"),
        ]
        t1 = QWidget()
        f = QFormLayout(t1)
        for k, val in details:
            lab = QLabel(str(val))
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lab.setWordWrap(True)
            f.addRow(k + ":", lab)
        tabs.addTab(t1, "Details")

        meta = g("metadata", {}) or {}
        t2 = QWidget()
        f2 = QFormLayout(t2)
        wanted = ("title", "artist", "author", "copyright", "comment", "description", "date", "album",
                  "genre", "encoder")
        shown = set()
        for k in wanted:
            for mk, mv in meta.items():
                if mk.lower() == k and mk not in shown:
                    shown.add(mk)
                    lab = QLabel(str(mv))
                    lab.setWordWrap(True)
                    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
                    f2.addRow(mk.capitalize() + ":", lab)
        for mk, mv in meta.items():
            if mk not in shown:
                lab = QLabel(str(mv))
                lab.setWordWrap(True)
                lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
                f2.addRow(mk + ":", lab)
        if not meta:
            f2.addRow(QLabel("No metadata in this file."))
        tabs.addTab(t2, "Clip")

        mi = QWidget()
        mv = QVBoxLayout(mi)
        bar = QHBoxLayout()
        self.mi_mode = QComboBox()
        self.mi_mode.addItems(["Standard", "Full (all parameters)"])
        self.mi_mode.currentIndexChanged.connect(self._load_mediainfo)
        self.mi_note = QLabel("")
        bar.addWidget(QLabel("Detail:"))
        bar.addWidget(self.mi_mode)
        bar.addWidget(self.mi_note, 1)
        mv.addLayout(bar)
        self.info = QPlainTextEdit(readOnly=True)
        self.info.setFont(_mono())
        self.info.setLineWrapMode(QPlainTextEdit.NoWrap)
        mv.addWidget(self.info)
        tabs.addTab(mi, "Media Info")
        self._tracks, self._g = tracks, g
        self._load_mediainfo()

        bb = QDialogButtonBox(QDialogButtonBox.Close)
        save = bb.addButton("Save As…", QDialogButtonBox.ActionRole)
        save.clicked.connect(self._save)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _load_mediainfo(self):
        """Real MediaInfo output (the same tool MPC-HC embeds); falls back to mpv's own track data."""
        w = self.win
        exe = shutil.which("mediainfo")
        local = bool(w.path) and "://" not in w.path and os.path.isfile(w.path)
        if exe and local:
            cmd = [exe] + (["--Full"] if self.mi_mode.currentIndex() == 1 else []) + [w.path]
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                if r.stdout.strip():
                    self.mi_note.setText("MediaInfo " + self._mi_version(exe))
                    self.info.setPlainText(r.stdout)
                    return
            except Exception as e:
                self.mi_note.setText(f"MediaInfo failed: {e}")
        elif not exe:
            self.mi_note.setText("MediaInfo is not installed (brew install mediainfo) - showing basic data")
        else:
            self.mi_note.setText("MediaInfo needs a local file - showing basic data")
        self.info.setPlainText(self._mediainfo(self._tracks, self._g))

    @staticmethod
    def _mi_version(exe):
        try:
            out = subprocess.run([exe, "--Version"], capture_output=True, text=True, timeout=5).stdout
            return out.strip().splitlines()[-1].replace("MediaInfoLib - ", "")
        except Exception:
            return ""

    @staticmethod
    def _mediainfo(tracks, g):
        lines = ["General", f"  Format       : {g('file-format', '')}",
                 f"  Duration     : {fmt_hms(g('duration', 0))}",
                 f"  File size    : {(g('file-size', 0) or 0) / 1048576:.2f} MiB", ""]
        for t in tracks:
            kind = t.get("type", "?").capitalize()
            lines.append(f"{kind} #{t.get('id')}")
            for key, label in (("codec", "Codec"), ("title", "Title"), ("lang", "Language"),
                               ("demux-w", "Width"), ("demux-h", "Height"), ("demux-fps", "Frame rate"),
                               ("demux-channel-count", "Channels"), ("demux-samplerate", "Sample rate"),
                               ("demux-bitrate", "Bit rate"), ("default", "Default"), ("forced", "Forced"),
                               ("external", "External")):
                if key in t and t[key] not in (None, "", False):
                    lines.append(f"  {label:13}: {t[key]}")
            lines.append("")
        return "\n".join(lines)

    def _save(self):
        f, _ = QFileDialog.getSaveFileName(self, "Save media info", "mediainfo.txt", "Text (*.txt)")
        if f:
            Path(f).write_text(self.info.toPlainText())


# ----------------------------------------------------------------------------
class ThumbnailsDialog(QDialog):
    """File > Save Thumbnails...  (contact sheet made with ffmpeg)."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Save Thumbnails")
        f = QFormLayout(self)
        self.rows = QSpinBox(); self.rows.setRange(1, 20); self.rows.setValue(4)
        self.cols = QSpinBox(); self.cols.setRange(1, 20); self.cols.setValue(4)
        self.width = QSpinBox(); self.width.setRange(320, 8000); self.width.setValue(1280)
        self.width.setSuffix(" px")
        self.fmt = QComboBox(); self.fmt.addItems(["jpg", "png"])
        f.addRow("Rows:", self.rows)
        f.addRow("Columns:", self.cols)
        f.addRow("Image width:", self.width)
        f.addRow("Format:", self.fmt)
        if not shutil.which("ffmpeg"):
            f.addRow(QLabel("ffmpeg is not installed (brew install ffmpeg)."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._make)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _make(self):
        w = self.win
        if not w.path or "://" in w.path or not shutil.which("ffmpeg"):
            QMessageBox.warning(self, "Save Thumbnails",
                                "This needs a local file and ffmpeg.")
            return
        rows, cols, width, ext = self.rows.value(), self.cols.value(), self.width.value(), self.fmt.currentText()
        default = str(Path(w.path).with_name(Path(w.path).stem + f"_thumbs.{ext}"))
        target, _ = QFileDialog.getSaveFileName(self, "Save Thumbnails", default, f"*.{ext}")
        if not target:
            return
        n = rows * cols
        tw = width // cols
        dur = w.dur or 1
        prog = QProgressDialog("Creating thumbnails…", "Cancel", 0, n, self)
        prog.setWindowModality(Qt.WindowModal)
        tmp = tempfile.mkdtemp()
        imgs = []
        try:
            for i in range(n):
                prog.setValue(i)
                QApplication.processEvents()
                if prog.wasCanceled():
                    return
                t = dur * (i + 0.5) / n
                out = os.path.join(tmp, f"{i:03d}.png")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", w.path,
                                "-frames:v", "1", "-vf", f"scale={tw}:-2", out],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
                if os.path.exists(out):
                    imgs.append((t, QImage(out)))
            prog.setValue(n)
            if not imgs:
                QMessageBox.warning(self, "Save Thumbnails", "Could not extract frames.")
                return
            th = imgs[0][1].height()
            head = 70
            sheet = QImage(tw * cols, th * rows + head, QImage.Format_RGB32)
            sheet.fill(QColor("#202020"))
            p = QPainter(sheet)
            p.setPen(QColor("#e0e0e0"))
            f = QFont(); f.setPixelSize(14); p.setFont(f)
            size = (w.prop_get("file-size", 0) or 0) / 1048576
            p.drawText(8, 22, f"File: {os.path.basename(w.path)}")
            p.drawText(8, 42, f"Size: {size:.1f} MiB   Duration: {fmt_hms(dur)}")
            p.drawText(8, 62, "Created with MPC-macOS")
            for i, (t, img) in enumerate(imgs):
                x, y = (i % cols) * tw, head + (i // cols) * th
                p.drawImage(x, y, img)
                p.drawText(x + 4, y + th - 6, fmt_hms(t))
            p.end()
            sheet.save(target)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.accept()
        w.osd(f"Saved {os.path.basename(target)}", 2000)


# ----------------------------------------------------------------------------
class OpenDeviceDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.setWindowTitle("Open Device")
        v = QVBoxLayout(self)
        v.addWidget(QLabel("Video device (camera, capture card):"))
        self.combo = QComboBox()
        if P.IS_MAC:
            devs = P.camera_devices()
            for i, name in devs:
                self.combo.addItem(f"{i}: {name}", str(i))
            hint = "No cameras were found. Type a device number or name (AVFoundation)."
        else:
            devs = sorted(str(p) for p in Path("/dev").glob("video*"))
            self.combo.addItems(devs)
            hint = "No /dev/video* devices were found."
        self.combo.setEditable(True)
        v.addWidget(self.combo)
        if not devs:
            v.addWidget(QLabel(hint))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def device(self):
        return self.combo.currentText().strip()

    def url(self):
        """mpv input for the chosen device."""
        text = self.device()
        if not P.IS_MAC:
            return f"av://v4l2:{text}"
        i = self.combo.currentIndex()
        if i >= 0 and self.combo.itemText(i) == text:
            text = self.combo.itemData(i)
        return f"av://avfoundation:{text}"


class TextDialog(QDialog):
    def __init__(self, parent, title, text, size=(620, 420)):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(*size)
        v = QVBoxLayout(self)
        te = QPlainTextEdit(text, readOnly=True)
        te.setFont(_mono())
        v.addWidget(te)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
