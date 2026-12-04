# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 MPC-macOS contributors
"""
Options dialog for MPC-macOS, modelled on the tree-style options window of MPC-HC.

The dialog only talks to the main window through:
    win.settings   (dict-like Settings object)
    win.registry   (action text -> (QAction, default shortcut))
    win.mpv        (for the audio device list)
    win.apply_settings()
"""
import json
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor, QFont, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog,
    QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFontComboBox, QFormLayout, QGroupBox,
    QHBoxLayout, QKeySequenceEdit, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QSlider, QSpinBox,
    QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

ACTIONS = [("None", "none"), ("Play/Pause", "playpause"), ("Stop", "stop"),
           ("Fullscreen", "fullscreen"), ("Fullscreen (secondary monitor)", "fs_secondary"),
           ("Mute", "mute"), ("Player menu (short)", "menu_short"), ("Player menu (long)", "menu_long"),
           ("Next (chapter / file)", "next"), ("Previous (chapter / file)", "prev"),
           ("Next file", "file_next"), ("Previous file", "file_prev"), ("Step one frame", "step"),
           ("Seek forward", "seek_fwd"), ("Seek backward", "seek_back"),
           ("Volume up", "vol_up"), ("Volume down", "vol_down"),
           ("Next audio track", "next_audio"), ("Next subtitle", "next_sub"),
           ("Subtitles on/off", "toggle_subs"), ("Save image", "save_image"),
           ("Always on top", "ontop"), ("Quick open file", "quick_open"),
           ("Properties", "properties"), ("Options", "options"), ("Close file", "close")]


class Header(QLabel):
    def __init__(self):
        super().__init__("")
        self.setFixedHeight(24)
        self.setStyleSheet(
            "QLabel{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #6f93c0,stop:1 #262626);"
            "color:white;font-weight:bold;font-size:13px;padding-left:6px;}")


class ColorButton(QPushButton):
    changed = Signal()

    def __init__(self, value, alpha=False):
        super().__init__()
        self.alpha = alpha
        self.value = value
        self.setFixedWidth(110)
        self.clicked.connect(self._pick)
        self._show()

    def _show(self):
        c = QColor(self.value)
        text = c.name(QColor.HexArgb if self.alpha else QColor.HexRgb).upper()
        lum = 0.3 * c.red() + 0.59 * c.green() + 0.11 * c.blue()
        self.setText(text)
        self.setStyleSheet(f"QPushButton{{background:{c.name()};color:{'black' if lum > 128 else 'white'};}}")

    def _pick(self):
        opts = QColorDialog.ShowAlphaChannel if self.alpha else QColorDialog.ColorDialogOption(0)
        c = QColorDialog.getColor(QColor(self.value), self, "Colour", opts)
        if c.isValid():
            self.value = c.name(QColor.HexArgb if self.alpha else QColor.HexRgb).upper()
            self._show()
            self.changed.emit()


class SubPreview(QWidget):
    """Shows the default subtitle style on a sample background."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(110)
        self.style = {}

    def set_style(self, **kw):
        self.style = kw
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor("#3d5a73"))
        g.setColorAt(1, QColor("#7a8e5a"))
        p.fillRect(self.rect(), g)
        st = self.style
        if not st:
            return
        k = self.height() / 360.0
        f = QFont(st["font"])
        f.setPixelSize(max(6, int(st["size"] * k * 1.25)))
        f.setBold(st["bold"])
        f.setItalic(st["italic"])
        text = "The quick brown fox jumps over the lazy dog"
        path = QPainterPath()
        path.addText(0, 0, f, text)
        br = path.boundingRect()
        x = (self.width() - br.width()) / 2 if st["align_x"] == "center" else (
            12 if st["align_x"] == "left" else self.width() - br.width() - 12)
        ymargin = st["margin_y"] * k
        if st["align_y"] == "bottom":
            y = self.height() - ymargin - 4
        elif st["align_y"] == "top":
            y = br.height() + ymargin
        else:
            y = self.height() / 2 + br.height() / 2
        path.translate(x - br.x(), y)
        if QColor(st["back"]).alpha() > 0:
            p.fillRect(QRectF(x - 6, y - br.height() - 2, br.width() + 12, br.height() + 12), QColor(st["back"]))
        if st["shadow"] > 0:
            sh = QPainterPath(path)
            sh.translate(st["shadow"] * k * 2, st["shadow"] * k * 2)
            p.fillPath(sh, QColor(st["shadow_color"]))
        if st["border"] > 0:
            pen = QPen(QColor(st["border_color"]), st["border"] * k * 2)
            pen.setJoinStyle(Qt.RoundJoin)
            p.strokePath(path, pen)
        p.fillPath(path, QColor(st["color"]))


class KeyDialog(QDialog):
    def __init__(self, parent, command, current):
        super().__init__(parent)
        self.setWindowTitle("Change shortcut")
        v = QVBoxLayout(self)
        v.addWidget(QLabel(f"Press the new key combination for:\n<b>{command}</b>"))
        self.edit = QKeySequenceEdit(QKeySequence(current))
        self.edit.setMaximumSequenceLength(1)
        v.addWidget(self.edit)
        h = QHBoxLayout()
        clear = QPushButton("Clear")
        clear.clicked.connect(self.edit.clear)
        h.addWidget(clear)
        h.addStretch(1)
        v.addLayout(h)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def value(self):
        return self.edit.keySequence().toString()


class KeysPage(QWidget):
    changed = Signal()

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.map = dict(win.settings["shortcuts"])
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        h = QHBoxLayout()
        h.addWidget(QLabel("Find:"))
        self.find = QLineEdit()
        self.find.setPlaceholderText("filter commands or keys")
        self.find.textChanged.connect(self.refresh)
        h.addWidget(self.find)
        v.addLayout(h)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Command", "Key", "Default"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setColumnWidth(0, 280)
        self.tree.setColumnWidth(1, 110)
        self.tree.itemDoubleClicked.connect(lambda *_: self.change())
        v.addWidget(self.tree, 1)
        h = QHBoxLayout()
        for text, slot in (("Change…", self.change), ("Reset selected", self.reset_one),
                           ("Reset all", self.reset_all)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        self.refresh()

    def current(self, text, default):
        return self.map.get(text, default)

    def refresh(self, *_):
        flt = self.find.text().lower()
        self.tree.clear()
        for text, (_a, default) in self.win.registry.items():
            cur = self.current(text, default)
            if _a.actionGroup() is not None and not default:
                continue
            if flt and flt not in text.lower() and flt not in cur.lower():
                continue
            it = QTreeWidgetItem([text.replace("&&", "&"), cur, default])
            it.setData(0, Qt.UserRole, text)
            if cur != default:
                f = it.font(0)
                f.setBold(True)
                it.setFont(0, f)
                it.setFont(1, f)
            self.tree.addTopLevelItem(it)

    def change(self):
        it = self.tree.currentItem()
        if not it:
            return
        key = it.data(0, Qt.UserRole)
        default = self.win.registry[key][1]
        dlg = KeyDialog(self, it.text(0), self.current(key, default))
        if dlg.exec() != QDialog.Accepted:
            return
        new = dlg.value()
        if new:
            for other, (_a, d) in self.win.registry.items():
                if other != key and self.current(other, d) == new:
                    if QMessageBox.question(self, "Shortcut in use",
                                            f"'{new}' is already used by '{other}'.\nReassign it?") \
                            != QMessageBox.Yes:
                        return
                    self.map[other] = ""
        self.map[key] = new
        self.changed.emit()
        self.refresh()

    def reset_one(self):
        it = self.tree.currentItem()
        if it:
            self.map.pop(it.data(0, Qt.UserRole), None)
            self.changed.emit()
            self.refresh()

    def reset_all(self):
        self.map.clear()
        self.changed.emit()
        self.refresh()

    def apply(self, s):
        out = {}
        for text, (_a, d) in self.win.registry.items():
            cur = self.map.get(text, d)
            if cur != d:
                out[text] = cur
        s["shortcuts"] = out


# ------------------------------------------------------------------ the dialog
class OptionsDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.s = win.settings
        self.bound = []      # (key, getter)
        self.custom = []     # objects with apply(settings)
        self.dirty = False
        self.setWindowTitle("Options")
        self.resize(830, 650)
        self.setStyleSheet(
            "QGroupBox{border:1px solid palette(mid);margin-top:9px;padding:10px 6px 6px 6px;}"
            "QGroupBox::title{subcontrol-origin:margin;subcontrol-position:top left;left:8px;padding:0 3px;}"
            "QTreeWidget#nav{font-size:13px;} QTreeWidget#nav::item{padding:2px 0;}"
            "QListWidget::indicator{width:13px;height:13px;border:1px solid palette(mid);background:palette(base);}"
            "QListWidget::indicator:checked{background:palette(highlight);}")

        outer = QVBoxLayout(self)
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        self.nav = QTreeWidget()
        self.nav.setObjectName("nav")
        self.nav.setHeaderHidden(True)
        self.nav.setFixedWidth(220)
        self.nav.setIndentation(14)
        self.nav.setUniformRowHeights(True)
        body.addWidget(self.nav)
        right = QVBoxLayout()
        right.setSpacing(6)
        body.addLayout(right, 1)
        self.header = Header()
        right.addWidget(self.header)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        self.nav.currentItemChanged.connect(self._nav_changed)

        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Apply)
        self.bb.accepted.connect(self._ok)
        self.bb.rejected.connect(self.reject)
        self.btn_apply = self.bb.button(QDialogButtonBox.Apply)
        self.btn_apply.clicked.connect(self._apply)
        self.btn_apply.setEnabled(False)
        outer.addWidget(self.bb)

        self._build()
        last = self.s["options_page"]
        target = None
        for i in range(self.nav.topLevelItemCount()):
            top = self.nav.topLevelItem(i)
            for it in [top] + [top.child(j) for j in range(top.childCount())]:
                if it.text(0) == last:
                    target = it
        self.nav.setCurrentItem(target or self.nav.topLevelItem(0))

    # ---------------------------------------------------------- plumbing
    def _mark(self, *_):
        self.dirty = True
        self.btn_apply.setEnabled(True)

    def _nav_changed(self, cur, _prev):
        if cur is None:
            return
        idx = cur.data(0, Qt.UserRole)
        if idx is None and cur.childCount():
            self.nav.setCurrentItem(cur.child(0))
            return
        self.stack.setCurrentIndex(idx)
        self.header.setText(cur.text(0))
        self.s["options_page"] = cur.text(0)
        if cur.parent() is not None:
            cur.parent().setExpanded(True)
        elif cur.childCount():
            cur.setExpanded(True)

    def add_page(self, title, widget, parent=None):
        idx = self.stack.addWidget(widget)
        it = QTreeWidgetItem([title])
        it.setData(0, Qt.UserRole, idx)
        (parent or self.nav.invisibleRootItem()).addChild(it)
        return it

    def _apply(self):
        for key, getter in self.bound:
            self.s[key] = getter()
        for c in self.custom:
            c.apply(self.s)
        self.s.save()
        self.win.apply_settings()
        self.dirty = False
        self.btn_apply.setEnabled(False)

    def _ok(self):
        if self.dirty:
            self._apply()
        self.s.save()
        self.accept()

    # ---------------------------------------------------------- bound widgets
    def chk(self, key, text):
        w = QCheckBox(text)
        w.setChecked(bool(self.s[key]))
        w.toggled.connect(self._mark)
        self.bound.append((key, w.isChecked))
        return w

    def spin(self, key, lo, hi, suffix="", step=1):
        w = QSpinBox()
        w.setRange(lo, hi)
        w.setSingleStep(step)
        if suffix:
            w.setSuffix(suffix)
        w.setValue(int(self.s[key]))
        w.valueChanged.connect(self._mark)
        self.bound.append((key, w.value))
        return w

    def dspin(self, key, lo, hi, step=0.1, dec=2, suffix=""):
        w = QDoubleSpinBox()
        w.setRange(lo, hi)
        w.setSingleStep(step)
        w.setDecimals(dec)
        if suffix:
            w.setSuffix(suffix)
        w.setValue(float(self.s[key]))
        w.valueChanged.connect(self._mark)
        self.bound.append((key, w.value))
        return w

    def combo(self, key, items):
        w = QComboBox()
        for label, val in items:
            w.addItem(label, val)
        i = w.findData(self.s[key])
        if i < 0:       # a saved value this list does not know: keep it instead of silently resetting it
            w.addItem(f"{self.s[key]} (saved value)", self.s[key])
            i = w.count() - 1
        w.setCurrentIndex(i)
        w.currentIndexChanged.connect(self._mark)
        self.bound.append((key, w.currentData))
        return w

    def line(self, key, placeholder=""):
        w = QLineEdit(str(self.s[key]))
        w.setPlaceholderText(placeholder)
        w.textChanged.connect(self._mark)
        self.bound.append((key, lambda: w.text().strip()))
        return w

    def color(self, key, alpha=False):
        w = ColorButton(self.s[key], alpha)
        w.changed.connect(self._mark)
        self.bound.append((key, lambda: w.value))
        return w

    def radios(self, key, items):
        grp = QButtonGroup(self)
        ws = []
        cur = self.s[key]
        for i, (label, val) in enumerate(items):
            r = QRadioButton(label)
            r.setChecked(val == cur)
            grp.addButton(r, i)
            r.toggled.connect(self._mark)
            ws.append(r)
        if not any(r.isChecked() for r in ws):
            ws[0].setChecked(True)
        self.bound.append((key, lambda: items[grp.checkedId()][1]))
        return ws

    def checklist(self, key, items, height=110):
        lw = QListWidget()
        lw.setFixedHeight(height)
        cur = set(self.s[key])
        for label, val in items:
            it = QListWidgetItem(label)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if val in cur else Qt.Unchecked)
            it.setData(Qt.UserRole, val)
            lw.addItem(it)
        lw.itemChanged.connect(self._mark)
        self.bound.append((key, lambda: [lw.item(i).data(Qt.UserRole) for i in range(lw.count())
                                         if lw.item(i).checkState() == Qt.Checked]))
        return lw

    def slider(self, key, lo=-100, hi=100):
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(int(self.s[key]))
        lab = QLabel(str(sl.value()))
        lab.setFixedWidth(32)
        sl.valueChanged.connect(lambda v: (lab.setText(str(v)), self._mark()))
        h.addWidget(sl, 1)
        h.addWidget(lab)
        self.bound.append((key, sl.value))
        box.slider = sl
        return box

    def browse_line(self, key, folder=True, placeholder=""):
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        le = self.line(key, placeholder)
        b = QPushButton("…")
        b.setFixedWidth(30)

        def pick():
            p = QFileDialog.getExistingDirectory(self, "Folder", le.text()) if folder \
                else QFileDialog.getOpenFileName(self, "File", le.text())[0]
            if p:
                le.setText(p)
        b.clicked.connect(pick)
        h.addWidget(le, 1)
        h.addWidget(b)
        return box

    @staticmethod
    def group(title, *rows):
        g = QGroupBox(title)
        f = QFormLayout(g)
        f.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        f.setLabelAlignment(Qt.AlignLeft)
        for r in rows:
            if isinstance(r, tuple):
                f.addRow(*r)
            elif isinstance(r, list):
                for w in r:
                    f.addRow(w)
            elif r is not None:
                f.addRow(r)
        return g

    @staticmethod
    def label(text, wrap=True, dim=True):
        l = QLabel(text)
        l.setWordWrap(wrap)
        if dim:
            l.setStyleSheet("color:palette(mid);")
        return l

    @staticmethod
    def cols(*columns):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        for col in columns:
            v = QVBoxLayout()
            for item in col:
                v.addWidget(item)
            v.addStretch(1)
            h.addLayout(v, 1)
        return w

    @staticmethod
    def column(*items):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        for it in items:
            v.addWidget(it)
        v.addStretch(1)
        return w

    # ---------------------------------------------------------- pages
    def _build(self):
        self.p_player = self.add_page("Player", self._page_player())
        self.add_page("Formats", self._page_formats(), self.p_player)
        self.add_page("Keys", self._page_keys(), self.p_player)
        self.add_page("Mouse", self._page_mouse(), self.p_player)
        self.add_page("Interface", self._page_interface())
        p = self.add_page("Playback", self._page_playback())
        self.add_page("Fullscreen", self._page_fullscreen(), p)
        p = self.add_page("Video", self._page_video())
        self.add_page("Renderer", self._page_renderer(), p)
        self.add_page("Audio", self._page_audio())
        p = self.add_page("Subtitles", self._page_subtitles())
        self.add_page("Default Style", self._page_substyle(), p)
        self.add_page("Misc", self._page_submisc(), p)
        self.add_page("Decoders", self._page_decoders())
        self.add_page("External Tools", self._page_tools())
        self.add_page("Miscellaneous", self._page_misc())

    def _page_player(self):
        left = [
            self.group("Opening media", self.radios("instance_mode", [
                ("Open files in the existing player", "existing"),
                ("Open each file in a new player", "new"),
                ("Add files to the playlist of the existing player", "append")])),
            self.group("Title bar", self.combo("title_mode", [
                ("File name (alt. media title or URL)", "filename"),
                ("Media title (alt. file name or URL)", "title"),
                ("Full path", "path"),
                ("File name without extension", "stem")])),
            self.group("Settings storage", self.radios("storage", [
                ("User profile (~/Library/Application Support/MPC-macOS)", "profile"),
                ("Program folder (portable)", "portable")]),
                self.label("Takes effect after restarting the player.")),
        ]
        right = [
            self.group("History and position",
                       self.chk("history_enabled", "Keep history"),
                       ("Maximum number of entries:", self.spin("history_max", 1, 1000)),
                       ("Entries in 'Recent files':", self.spin("recent_count", 1, 100)),
                       self.chk("remember_disc_position", "Remember DVD/BD playback position"),
                       self.chk("remember_position", "Remember file playback position"),
                       self.chk("remember_panzoom", "Remember last Pan && Scan zoom"),
                       self.chk("save_playlist", "Save the main playlist")),
            self.group("Other settings",
                       self.chk("tray", "Show tray icon"),
                       self.chk("minimize_to_tray", "Minimize to tray"),
                       self.chk("disable_disc", "Disable disc playback"),
                       self.chk("inhibit_screensaver", "Prevent screensaver and suspend while playing")),
            self.group("Network timeouts",
                       ("Connection:", self.spin("net_timeout", 1, 300, " s"))),
        ]
        return self.cols(left, right)

    def _page_formats(self):
        """macOS keeps file associations in Finder, so this page only explains how to set them."""
        w = QWidget()
        v = QVBoxLayout(w)
        text = QLabel(
            "macOS decides which app opens a file type, not the player.\n\n"
            "To open all videos of one kind with MPC-macOS:\n"
            "1. In Finder, select a video file (for example an .mkv).\n"
            "2. Press Cmd+I (Get Info).\n"
            "3. Under \"Open with\", choose MPC-macOS.\n"
            "4. Click \"Change All…\" and confirm.\n\n"
            "Repeat for each file type you want (mp4, mkv, mp3, flac …).")
        text.setWordWrap(True)
        text.setTextFormat(Qt.PlainText)
        v.addWidget(text)
        v.addStretch(1)
        return w

    def _page_keys(self):
        self.keys = KeysPage(self.win)
        self.keys.changed.connect(self._mark)
        self.custom.append(self.keys)
        return self.keys

    def _page_mouse(self):
        g = self.group(
            "Mouse button actions",
            ("Left click:", self.combo("mouse_left", ACTIONS)),
            ("Left double click:", self.combo("mouse_double", ACTIONS)),
            ("Middle click:", self.combo("mouse_middle", ACTIONS)),
            ("Right click:", self.combo("mouse_right", ACTIONS)),
            ("Back button (X1):", self.combo("mouse_x1", ACTIONS)),
            ("Forward button (X2):", self.combo("mouse_x2", ACTIONS)))
        g2 = self.group(
            "Mouse wheel",
            ("Wheel action:", self.combo("mouse_wheel", [("Change volume", "volume"),
                                                          ("Seek (small jump)", "seek"),
                                                          ("Nothing", "none")])),
            ("Ctrl + wheel:", self.combo("mouse_ctrl_wheel", [("Seek (small jump)", "seek"),
                                                               ("Change volume", "volume"),
                                                               ("Zoom video", "zoom"),
                                                               ("Nothing", "none")])))
        return self.column(g, g2)

    def _page_interface(self):
        look = self.group(
            "Look",
            ("Theme:", self.combo("theme", [("Dark", "dark"), ("Light", "light"), ("System", "system")])),
            self.chk("show_tooltip", "Show time tooltip on the seek bar"),
            self.chk("time_remaining", "Show remaining time instead of total time"),
            self.chk("show_osd", "Show on-screen display (OSD) messages"),
            self.chk("show_hwdec_badge", "Show HW / SW decoding badge in the status bar"),
            ("OSD font size:", self.spin("osd_size", 10, 80)))
        win = self.group(
            "Window",
            self.chk("autofit", "Resize window to video size when opening a file"),
            ("Auto-fit zoom:", self.combo("autofit_percent", [(f"{p}%", p) for p in (50, 75, 100, 150, 200)])),
            self.chk("center_on_open", "Center window after resizing"),
            self.chk("remember_window_size", "Remember window size and position"),
            ("Start in view:", self.combo("start_view", [("Normal", "normal"), ("Compact", "compact"),
                                                         ("Minimal", "minimal")])),
            ("Keep window on top:", self.combo("ontop_mode", [("Never", "never"), ("Always", "always"),
                                                              ("While playing", "playing"),
                                                              ("While playing video", "video")])))
        show = self.group(
            "Show at startup",
            self.chk("ui_seekbar", "Seek bar"),
            self.chk("ui_controls", "Controls"),
            self.chk("ui_status", "Status bar"))
        return self.cols([look, show], [win])

    def _page_playback(self):
        pb = self.group(
            "Playback",
            self.chk("remember_volume", "Remember last volume"),
            ("Default volume:", self.spin("default_volume", 0, 100, " %")),
            ("Default speed:", self.dspin("default_speed", 0.25, 4.0, 0.05, 2, "x")),
            self.chk("start_paused", "Start paused after opening a file"))
        rep = self.group("Repeat", self.radios("repeat", [("Off", "off"), ("Repeat file", "file"),
                                                          ("Repeat playlist", "playlist")]))
        after = self.group(
            "After playback",
            self.combo("after_playback", [
                ("Do nothing", "nothing"), ("Play next file in the folder", "next_in_folder"),
                ("Turn off the monitor", "monitor_off"), ("Close file", "close"), ("Exit player", "exit"),
                ("Stand by", "standby"), ("Hibernate", "hibernate"), ("Shut down", "shutdown"),
                ("Log off", "logoff"), ("Lock", "lock")]))
        jump = self.group(
            "Steps",
            ("Jump distance, small:", self.spin("jump_small", 1, 600, " s")),
            ("Jump distance, medium:", self.spin("jump_medium", 1, 1800, " s")),
            ("Jump distance, large:", self.spin("jump_large", 1, 3600, " s")),
            ("Volume step:", self.spin("volume_step", 1, 25)),
            ("Speed step:", self.dspin("speed_step", 0.05, 2.0, 0.05)),
            ("Audio delay step:", self.spin("audio_delay_step", 1, 1000, " ms")),
            ("Subtitle delay step:", self.spin("sub_delay_step", 10, 5000, " ms")))
        return self.cols([pb, rep, after], [jump])

    def _page_fullscreen(self):
        mons = [("Current monitor", -1)] + [
            (f"{i + 1}: {s.name()} ({s.geometry().width()}x{s.geometry().height()})", i)
            for i, s in enumerate(QApplication.screens())]
        g = self.group(
            "Fullscreen",
            self.chk("fs_on_open", "Launch files in fullscreen"),
            self.chk("fs_exit_end", "Exit fullscreen at the end of playback"),
            ("Fullscreen monitor:", self.combo("fs_monitor", mons)),
            ("Hide controls after:", self.dspin("fs_hide_delay", 0.5, 30, 0.5, 1, " s")),
            self.chk("hide_cursor_fullscreen", "Hide the mouse cursor together with the controls"))
        return self.column(g)

    def _page_video(self):
        scal = ["bilinear", "bicubic_fast", "mitchell", "catmull_rom", "spline36", "lanczos",
                "ewa_lanczos", "ewa_lanczossharp"]
        items = [(n, n) for n in scal]
        sc = self.group(
            "Scaling",
            ("Upscaling:", self.combo("scale", items)),
            ("Chroma scaling:", self.combo("cscale", items)),
            ("Downscaling:", self.combo("dscale", items)))
        pic = self.group(
            "Picture",
            self.chk("deinterlace", "Deinterlace"),
            self.chk("deband", "Remove banding (deband)"),
            ("Dithering:", self.combo("dither_depth", [("Automatic", "auto"), ("Off", "no"),
                                                       ("8 bit", "8"), ("10 bit", "10")])))
        names = (("brightness", "Brightness"), ("contrast", "Contrast"), ("saturation", "Saturation"),
                 ("gamma", "Gamma"), ("hue", "Hue"))
        self._color_sliders = [(k, self.slider(k)) for k, _n in names]
        rows = [(n + ":", dict(self._color_sliders)[k]) for k, n in names]
        reset = QPushButton("Reset colours")
        reset.clicked.connect(lambda: [s.slider.setValue(0) for _k, s in self._color_sliders])
        col = self.group("Colour adjustments", *rows, reset)
        return self.cols([sc, pic], [col])

    def _page_renderer(self):
        sync = self.group(
            "Output",
            ("Frame timing:", self.combo("video_sync", [
                ("Sync to audio", "audio"), ("Sync to display (resample)", "display-resample"),
                ("Sync to display (resample, drop frames)", "display-resample-vdrop"),
                ("Sync to display (desync)", "display-desync")])),
            ("Frame dropping:", self.combo("framedrop", [
                ("Output (default)", "vo"), ("Decoder", "decoder"), ("Both", "decoder+vo"), ("Never", "no")])),
            self.chk("interpolation", "Smooth motion (frame interpolation)"),
            ("Interpolation filter:", self.combo("tscale", [
                ("Oversample", "oversample"), ("Linear", "linear"), ("Mitchell", "mitchell"),
                ("Catmull-Rom", "catmull_rom")])))
        hdr = self.group(
            "HDR",
            ("Tone mapping:", self.combo("tone_mapping", [
                ("Automatic", "auto"), ("BT.2390", "bt.2390"), ("Mobius", "mobius"),
                ("Reinhard", "reinhard"), ("Hable", "hable"), ("Clip", "clip")])),
            ("Peak detection:", self.combo("hdr_peak", [("Automatic", "auto"), ("On", "yes"), ("Off", "no")])))
        return self.column(sync, hdr)

    def _page_audio(self):
        devs = [("Default (automatic)", "auto")]
        try:
            for d in self.win.mpv._get_property("audio-device-list") or []:
                devs.append((d.get("description", d["name"]), d["name"]))
        except Exception:
            pass
        out = self.group(
            "Output",
            ("Device:", self.combo("audio_device", devs)),
            ("Channels:", self.combo("audio_channels", [
                ("Automatic", "auto"), ("Mono", "mono"), ("Stereo", "stereo"), ("5.1", "5.1"), ("7.1", "7.1")])),
            self.chk("audio_exclusive", "Exclusive mode (bypass the sound server mixer if possible)"),
            self.label("Passthrough (needs a compatible receiver):"),
            self.checklist("audio_spdif", [("AC-3", "ac3"), ("E-AC-3", "eac3"), ("DTS", "dts"),
                                           ("DTS-HD", "dts-hd"), ("TrueHD", "truehd")], 112))
        proc = self.group(
            "Processing",
            self.chk("audio_normalize", "Normalize volume (dynamic)"),
            self.chk("audio_normalize_downmix", "Normalize volume when downmixing to stereo"),
            ("ReplayGain:", self.combo("replaygain", [("Off", "no"), ("Track", "track"), ("Album", "album")])),
            self.chk("pitch_correction", "Keep pitch when changing speed"))
        lang = self.group(
            "Preferred audio languages",
            self.label("Priority list of ISO language codes, comma separated (for example: en, de)."),
            self.line("alang", "en, de"))
        return self.cols([out], [proc, lang])

    def _page_subtitles(self):
        lang = self.group(
            "Preferred subtitle languages",
            self.label("Priority list of ISO language codes, comma separated (for example: en, de)."),
            self.line("slang", "en, de"))
        auto = self.group(
            "Loading external subtitle files",
            ("Load:", self.combo("sub_auto", [
                ("Don't load external files", "no"), ("Exact file name match", "exact"),
                ("File name starts with the video name", "fuzzy"), ("All subtitles in the folder", "all")])),
            ("Also search folders:", self.line("sub_paths", "subs; Subs; Subtitles")))
        beh = self.group(
            "Behaviour",
            self.chk("sub_default_on", "Show subtitles by default"),
            self.chk("subs_matching_audio", "Show subtitles even if the audio is in a preferred subtitle language"),
            self.chk("subs_fallback_default", "Use the file's default subtitle track when no language matches"),
            self.chk("sub_override_ass", "Override the styles of ASS/SSA subtitles with the default style"),
            ("Position (0 = top, 100 = bottom):", self.spin("sub_pos", 0, 100)))
        return self.cols([lang, auto], [beh])

    def _page_substyle(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        prev = SubPreview()
        v.addWidget(prev)
        font = QFontComboBox()
        font.setCurrentFont(QFont(self.s["sub_font"]))
        font.currentFontChanged.connect(self._mark)
        self.bound.append(("sub_font", lambda: font.currentFont().family()))
        size = self.spin("sub_size", 10, 150)
        bold, ital = self.chk("sub_bold", "Bold"), self.chk("sub_italic", "Italic")
        col, bcol = self.color("sub_color"), self.color("sub_border_color")
        bsize = self.dspin("sub_border_size", 0, 10, 0.5, 1)
        shcol, shdepth = self.color("sub_shadow_color"), self.dspin("sub_shadow_offset", 0, 10, 0.5, 1)
        back = self.color("sub_back_color", alpha=True)
        my, mx = self.spin("sub_margin_y", 0, 200), self.spin("sub_margin_x", 0, 200)
        ax = self.combo("sub_align_x", [("Left", "left"), ("Center", "center"), ("Right", "right")])
        ay = self.combo("sub_align_y", [("Top", "top"), ("Center", "center"), ("Bottom", "bottom")])
        scale = self.dspin("sub_scale", 0.2, 4.0, 0.1, 1)
        sbw = self.chk("sub_scale_by_window", "Scale subtitles with the window size")

        def upd(*_):
            prev.set_style(font=font.currentFont().family(), size=size.value(), bold=bold.isChecked(),
                           italic=ital.isChecked(), color=col.value, border_color=bcol.value,
                           border=bsize.value(), shadow_color=shcol.value, shadow=shdepth.value(),
                           back=back.value, margin_y=my.value(), align_x=ax.currentData(),
                           align_y=ay.currentData())
        for sig in (font.currentFontChanged, size.valueChanged, bold.toggled, ital.toggled, col.changed,
                    bcol.changed, bsize.valueChanged, shcol.changed, shdepth.valueChanged, back.changed,
                    my.valueChanged, ax.currentIndexChanged, ay.currentIndexChanged):
            sig.connect(upd)
        upd()
        text = self.group("Font", ("Font:", font), ("Size:", size), bold, ital,
                          ("Text colour:", col), ("Scale:", scale))
        edge = self.group("Outline, shadow and background", ("Outline colour:", bcol),
                          ("Outline width:", bsize), ("Shadow colour:", shcol),
                          ("Shadow depth:", shdepth), ("Background:", back))
        pos = self.group("Placement", ("Horizontal alignment:", ax), ("Vertical alignment:", ay),
                         ("Vertical margin:", my), ("Horizontal margin:", mx), sbw)
        v.addWidget(self.cols([text], [edge, pos]))
        self.label("")
        v.addWidget(self.label("These settings apply to text subtitles (SRT, WebVTT …). "
                               "ASS/SSA files keep their own style unless overriding is enabled "
                               "under Subtitles."))
        return w

    def _page_submisc(self):
        enc = self.group(
            "Text encoding",
            ("Default encoding:", self.combo("sub_codepage", [
                ("Auto-detect", "auto"), ("UTF-8", "utf-8"),
                ("UTF-8, fall back to Western (CP1252)", "utf-8:cp1252"),
                ("Central European (CP1250)", "cp1250"), ("Cyrillic (CP1251)", "cp1251"),
                ("Greek (CP1253)", "cp1253"), ("Turkish (CP1254)", "cp1254"),
                ("Hebrew (CP1255)", "cp1255"), ("Arabic (CP1256)", "cp1256"),
                ("Japanese (Shift-JIS)", "shift-jis"), ("Chinese, simplified (GBK)", "gbk"),
                ("Chinese, traditional (Big5)", "big5"), ("Korean (EUC-KR)", "euc-kr")])))
        misc = self.group(
            "Timing",
            self.chk("sub_fix_timing", "Fix overlapping subtitle timing"),
            self.chk("sub_ass", "Render ASS/SSA subtitles with all their effects"))
        return self.column(enc, misc)

    def _page_decoders(self):
        hw = self.group(
            "Hardware decoding",
            ("Method:", self.combo("hwdec", [
                ("Automatic, copy-back (safe)", "auto-copy-safe"), ("Automatic (safe)", "auto-safe"),
                ("Automatic", "auto"), ("VA-API", "vaapi"), ("VA-API, copy-back", "vaapi-copy"),
                ("NVIDIA NVDEC", "nvdec"), ("NVIDIA NVDEC, copy-back", "nvdec-copy"),
                ("Off (software only)", "no")])),
            self.label("Use hardware decoding for these codecs:"),
            self.checklist("hwdec_codecs", [("H.264 / AVC", "h264"), ("H.265 / HEVC", "hevc"),
                                            ("VP9", "vp9"), ("AV1", "av1"), ("MPEG-2", "mpeg2video"),
                                            ("MPEG-4", "mpeg4"), ("VC-1 / WMV", "vc1")], 150))
        sw = self.group(
            "Software decoding",
            ("Decoder threads (0 = auto):", self.spin("vd_threads", 0, 64)),
            ("Loop filter skipping:", self.combo("vd_skiploop", [
                ("None (best quality)", "default"), ("Non-reference frames", "nonref"),
                ("Non-key frames", "nonkey"), ("All frames (fastest)", "all")])),
            self.chk("vd_fast", "Allow fast, non-spec-compliant decoding"))
        return self.cols([hw], [sw])

    def _page_tools(self):
        g = self.group(
            "Online video (yt-dlp)",
            self.chk("ytdl", "Enable playback of web video URLs"),
            ("yt-dlp executable:", self.browse_line("ytdl_path", folder=False, placeholder="automatic")),
            ("Maximum quality:", self.combo("ytdl_quality", [
                ("Best available", "best"), ("2160p", "2160"), ("1440p", "1440"), ("1080p", "1080"),
                ("720p", "720"), ("480p", "480")])))
        return self.column(g, self.label("Requires yt-dlp to be installed. "
                                         "Use Open URL/Stream… in the File menu."))

    def _page_misc(self):
        shots = self.group(
            "Screenshots",
            ("Folder:", self.browse_line("screenshot_dir")),
            ("Format:", self.combo("screenshot_format", [("PNG", "png"), ("JPEG", "jpg"), ("WebP", "webp")])),
            ("JPEG quality:", self.spin("screenshot_quality", 10, 100)),
            ("Capture:", self.combo("screenshot_mode", [
                ("Video only", "video"), ("Video with subtitles", "subtitles"),
                ("Video with subtitles and OSD", "window")])))
        adv = QPlainTextEdit(self.s["mpv_options"])
        adv.setPlaceholderText("one mpv option per line, e.g.\ncache-secs=60\nvo-crop=no")
        adv.setFixedHeight(90)
        adv.textChanged.connect(self._mark)
        self.bound.append(("mpv_options", adv.toPlainText))
        advg = self.group("Advanced: extra mpv options", self.label(
            "Passed straight to libmpv when you press Apply. Use with care."), adv)
        hist = QWidget()
        h = QHBoxLayout(hist)
        h.setContentsMargins(0, 0, 0, 0)
        for text, slot in (("Clear recent files", lambda: self._clear("recent", [])),
                           ("Forget positions", lambda: self._clear("positions", {})),
                           ("Clear favorites", lambda: self._clear("favorites", []))):
            b = QPushButton(text)
            b.clicked.connect(slot)
            h.addWidget(b)
        histg = self.group("History", hist)
        io = QWidget()
        h = QHBoxLayout(io)
        h.setContentsMargins(0, 0, 0, 0)
        for text, slot in (("Export…", self._export), ("Import…", self._import),
                           ("Open folder", self._open_folder), ("Reset all…", self._reset)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            h.addWidget(b)
        iog = self.group("Settings", io)
        return self.column(shots, advg, histg, iog)

    # ---------------------------------------------------------- misc actions
    def _clear(self, key, empty):
        self.s[key] = empty
        self.s.save()
        QMessageBox.information(self, "Options", "Done.")

    def _export(self):
        f, _ = QFileDialog.getSaveFileName(self, "Export settings", "mpc-macos-settings.json", "JSON (*.json)")
        if f:
            Path(f).write_text(json.dumps(self.s.data, indent=1))

    def _import(self):
        f, _ = QFileDialog.getOpenFileName(self, "Import settings", "", "JSON (*.json)")
        if not f:
            return
        try:
            data = json.loads(Path(f).read_text())
            assert isinstance(data, dict)
        except Exception as e:
            QMessageBox.warning(self, "Import", f"Not a valid settings file:\n{e}")
            return
        self.s.data.update(data)
        self.s.save()
        self.win.apply_settings()
        QMessageBox.information(self, "Import", "Settings imported. Reopen the Options window to see them.")
        self.reject()

    def _open_folder(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.s.path.parent)))

    def _reset(self):
        if QMessageBox.question(self, "Reset", "Reset ALL settings to their defaults?") == QMessageBox.Yes:
            self.s.reset()
            self.win.apply_settings()
            self.reject()
