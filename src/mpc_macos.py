#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 MPC-macOS contributors
"""
MPC-macOS - a Media Player Classic - Home Cinema style player for macOS.

Qt (PySide6) front end + libmpv playback engine.
Inspired by Media Player Classic - Home Cinema; no code from MPC-HC is used and the
project is not affiliated with it. Licensed under GPL-3.0-or-later.
"""
import argparse
import copy
import json
import locale
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction, QActionGroup, QColor, QFont, QIcon, QKeySequence, QOpenGLContext, QPainter,
    QPainterPath, QPalette, QPen, QPixmap, QPolygonF, QSurfaceFormat)
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QDockWidget, QFileDialog, QHBoxLayout, QInputDialog,
    QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
    QPushButton, QStyleFactory, QSystemTrayIcon, QToolTip, QVBoxLayout, QWidget)
from PySide6.QtNetwork import QLocalServer, QLocalSocket

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mpc_dialogs as D  # noqa: E402
from mpc_commands import Commands  # noqa: E402
from mpc_menus import Menus  # noqa: E402
import mpc_platform as P  # noqa: E402
from mpc_options import OptionsDialog  # noqa: E402

APP_NAME = "MPC-macOS"
APP_VERSION = "0.6"

CONFIG_DIR = P.config_dir()
CONFIG_FILE = CONFIG_DIR / "settings.json"
HERE = Path(__file__).resolve().parent
PORTABLE_FILE = HERE / "mpc-macos.json"

VIDEO_EXT = "mkv mp4 m4v avi mov wmv flv webm ts m2ts mts mpg mpeg vob ogv 3gp divx rm rmvb asf"
AUDIO_EXT = "mp3 flac ogg oga opus wav m4a aac wma ac3 dts mka ape wv aiff"
SUB_EXT = "srt ass ssa sub vtt idx sup"


def _glob(exts):
    return " ".join("*." + e for e in exts.split())


MEDIA_FILTER = (f"Media files ({_glob(VIDEO_EXT)} {_glob(AUDIO_EXT)});;"
                f"Video files ({_glob(VIDEO_EXT)});;Audio files ({_glob(AUDIO_EXT)});;"
                "Playlists (*.m3u *.m3u8 *.pls);;All files (*)")
SUB_FILTER = f"Subtitles ({_glob(SUB_EXT)});;All files (*)"
MEDIA_SUFFIXES = {"." + e for e in (VIDEO_EXT + " " + AUDIO_EXT).split()}

# ----------------------------------------------------------------------------
# Colours (modelled on the MPC-HC dark theme)
# ----------------------------------------------------------------------------
C_BG = QColor("#1f1f1f")
C_BG_LIGHT = QColor("#2b2b2b")
C_BORDER = QColor("#3c3c3c")
C_TEXT = QColor("#e0e0e0")
C_DIM = QColor("#7a7a7a")
C_ACCENT = QColor("#3b8ee0")
C_HOVER = QColor("#3a3a3a")
C_PRESSED = QColor("#161616")

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
DEFAULTS = {
    # window state
    "geometry": None, "options_page": "Player",
    "volume": 100, "mute": False, "remember_volume": True, "default_volume": 100,
    "default_speed": 1.0, "start_paused": False,
    # player
    "instance_mode": "existing", "title_mode": "filename", "storage": "profile",
    "history_enabled": True, "history_max": 200, "recent_count": 20,
    "remember_disc_position": True, "remember_position": True, "remember_panzoom": True,
    "save_playlist": True, "tray": False, "minimize_to_tray": False, "disable_disc": False,
    "inhibit_screensaver": True, "net_timeout": 10,
    "positions": {}, "recent": [], "favorites": [], "last_dir": str(Path.home()),
    "playlist": [], "playlist_index": -1, "panzoom": {},
    # keys / mouse
    "shortcuts": {}, "mouse_left": "playpause", "mouse_double": "fullscreen",
    "mouse_middle": "none", "mouse_right": "menu_short", "mouse_wheel": "volume",
    "mouse_x1": "prev", "mouse_x2": "next", "mouse_ctrl_wheel": "seek", "shaders": [],
    # interface
    "theme": "dark", "show_tooltip": True, "show_hwdec_badge": True, "time_remaining": False, "show_osd": True, "osd_size": 40,
    "autofit": True, "autofit_percent": 100, "center_on_open": False, "remember_window_size": True,
    "start_view": "normal", "ontop_mode": "never",
    "ui_seekbar": True, "ui_controls": True, "ui_status": True,
    # playback
    "repeat": "off", "after_playback": "nothing",
    "jump_small": 5, "jump_medium": 20, "jump_large": 30, "volume_step": 5, "speed_step": 0.25,
    "audio_delay_step": 50, "sub_delay_step": 500,
    "fs_on_open": False, "fs_exit_end": False, "fs_monitor": -1, "fs_hide_delay": 2.0,
    "hide_cursor_fullscreen": True,
    # video
    "scale": "bilinear", "cscale": "bilinear", "dscale": "bilinear", "deinterlace": False,
    "deband": False, "dither_depth": "auto",
    "brightness": 0, "contrast": 0, "saturation": 0, "gamma": 0, "hue": 0,
    "video_sync": "audio", "framedrop": "vo", "interpolation": False, "tscale": "oversample",
    "tone_mapping": "auto", "hdr_peak": "auto",
    # decoders
    "hwdec": "auto-copy-safe",
    "hwdec_codecs": ["h264", "hevc", "vp9", "av1", "mpeg2video", "mpeg4", "vc1"],
    "vd_threads": 0, "vd_skiploop": "default", "vd_fast": False,
    # audio
    "audio_device": "auto", "audio_channels": "auto", "audio_exclusive": False, "audio_spdif": [],
    "audio_normalize": False, "audio_normalize_downmix": False, "replaygain": "no",
    "pitch_correction": True, "alang": "",
    # subtitles
    "slang": "", "sub_auto": "fuzzy", "sub_paths": "subs; Subs; Subtitles; subtitles",
    "sub_default_on": True, "subs_matching_audio": True, "subs_fallback_default": False,
    "sub_override_ass": False, "sub_pos": 100,
    "sub_font": "sans-serif", "sub_size": 55, "sub_bold": False, "sub_italic": False,
    "sub_color": "#FFFFFF", "sub_border_color": "#000000", "sub_border_size": 3.0,
    "sub_shadow_color": "#000000", "sub_shadow_offset": 0.0, "sub_back_color": "#00000000",
    "sub_margin_y": 22, "sub_margin_x": 25, "sub_align_x": "center", "sub_align_y": "bottom",
    "sub_scale": 1.0, "sub_scale_by_window": True, "sub_codepage": "auto",
    "sub_fix_timing": True, "sub_ass": True,
    # tools / misc
    "ytdl": True, "ytdl_path": "", "ytdl_quality": "best",
    "screenshot_dir": str(Path.home() / "Pictures"), "screenshot_format": "png",
    "screenshot_quality": 90, "screenshot_mode": "video", "mpv_options": "",
}


class Settings:
    def __init__(self):
        self.path = PORTABLE_FILE if PORTABLE_FILE.exists() else CONFIG_FILE
        self.data = copy.deepcopy(DEFAULTS)
        try:
            self.data.update(json.loads(self.path.read_text()))
        except Exception:
            pass
        self.data["storage"] = "portable" if self.path == PORTABLE_FILE else "profile"

    def __getitem__(self, k):
        return self.data.get(k, DEFAULTS.get(k))

    def __setitem__(self, k, v):
        self.data[k] = v

    def save(self):
        target = PORTABLE_FILE if self.data.get("storage") == "portable" else CONFIG_FILE
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(self.data, indent=1))
            if target != self.path and self.path == PORTABLE_FILE:
                self.path.unlink(missing_ok=True)
            self.path = target
        except Exception as e:
            print("settings save failed:", e, file=sys.stderr)

    def reset(self):
        self.data = copy.deepcopy(DEFAULTS)
        self.data["storage"] = "portable" if self.path == PORTABLE_FILE else "profile"
        self.save()


def fmt_time(t):
    try:
        t = max(0, int(t))
    except Exception:
        t = 0
    return f"{t // 3600:02d}:{t // 60 % 60:02d}:{t % 60:02d}"


def hwdec_badge(current, codec=""):
    """Status-bar badge for the decoder in use: (text, hardware_active, tooltip).

    `current` is mpv's `hwdec-current` ("" / "no" / None while software decoding)."""
    cur = (current or "").strip()
    if cur and cur != "no":
        extra = f" ({codec})" if codec else ""
        return "HW", True, f"Hardware decoding active: {cur}{extra}"
    return "SW", False, "Software decoding (hardware decoding is not in use for this file)"


# ----------------------------------------------------------------------------
# Icons (painted, so no image assets are needed)
# ----------------------------------------------------------------------------
def _tri(p, x, y, w, h, right=True):
    if right:
        poly = QPolygonF([QPointF(x, y), QPointF(x + w, y + h / 2), QPointF(x, y + h)])
    else:
        poly = QPolygonF([QPointF(x + w, y), QPointF(x, y + h / 2), QPointF(x + w, y + h)])
    p.drawPolygon(poly)


def paint_icon(p, kind, r, color):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    s = min(r.width(), r.height()) * 0.42
    cx, cy = r.center().x(), r.center().y()
    h = s * 2
    if kind == "play":
        _tri(p, cx - s * 0.7, cy - s, s * 1.8, h)
    elif kind == "pause":
        w = s * 0.7
        p.drawRect(QRectF(cx - s * 0.85, cy - s, w, h))
        p.drawRect(QRectF(cx + s * 0.15, cy - s, w, h))
    elif kind == "stop":
        p.drawRect(QRectF(cx - s * 0.9, cy - s * 0.9, s * 1.8, s * 1.8))
    elif kind == "prev":
        p.drawRect(QRectF(cx - s * 1.1, cy - s, s * 0.35, h))
        _tri(p, cx - s * 0.7, cy - s, s * 0.95, h, False)
        _tri(p, cx + s * 0.2, cy - s, s * 0.95, h, False)
    elif kind == "next":
        p.drawRect(QRectF(cx + s * 0.75, cy - s, s * 0.35, h))
        _tri(p, cx - s * 1.1, cy - s, s * 0.95, h)
        _tri(p, cx - s * 0.2, cy - s, s * 0.95, h)
    elif kind == "back":
        _tri(p, cx - s * 1.0, cy - s, s * 1.0, h, False)
        _tri(p, cx, cy - s, s * 1.0, h, False)
    elif kind == "fwd":
        _tri(p, cx - s * 1.0, cy - s, s * 1.0, h)
        _tri(p, cx, cy - s, s * 1.0, h)
    elif kind == "step":
        _tri(p, cx - s * 0.9, cy - s, s * 1.5, h)
        p.drawRect(QRectF(cx + s * 0.75, cy - s, s * 0.35, h))
    elif kind in ("speaker", "mute"):
        path = QPainterPath()
        path.moveTo(cx - s * 1.1, cy - s * 0.4)
        path.lineTo(cx - s * 0.5, cy - s * 0.4)
        path.lineTo(cx + s * 0.2, cy - s * 1.0)
        path.lineTo(cx + s * 0.2, cy + s * 1.0)
        path.lineTo(cx - s * 0.5, cy + s * 0.4)
        path.lineTo(cx - s * 1.1, cy + s * 0.4)
        path.closeSubpath()
        p.drawPath(path)
        p.setBrush(Qt.NoBrush)
        pen = QPen(color, 1.5)
        p.setPen(pen)
        if kind == "speaker":
            p.drawArc(QRectF(cx - s * 0.1, cy - s * 0.6, s * 1.0, s * 1.2), -60 * 16, 120 * 16)
            p.drawArc(QRectF(cx - s * 0.3, cy - s * 1.0, s * 1.6, s * 2.0), -60 * 16, 120 * 16)
        else:
            p.drawLine(QPointF(cx + s * 0.5, cy - s * 0.5), QPointF(cx + s * 1.3, cy + s * 0.5))
            p.drawLine(QPointF(cx + s * 1.3, cy - s * 0.5), QPointF(cx + s * 0.5, cy + s * 0.5))
    p.restore()


def make_app_icon():
    """Penguin + play-button icon from mpc-macos.svg (next to this file); painted fallback."""
    svg = Path(__file__).resolve().parent / "mpc-macos.svg"
    try:
        from PySide6.QtSvg import QSvgRenderer
        r = QSvgRenderer(str(svg))
        if r.isValid():
            icon = QIcon()
            for size in (16, 24, 32, 48, 64, 128, 256):
                pm = QPixmap(size, size)
                pm.fill(Qt.transparent)
                p = QPainter(pm)
                r.render(p)
                p.end()
                icon.addPixmap(pm)
            return icon
    except Exception:
        pass
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#2b2b2b"))
    p.setPen(QPen(QColor("#3b8ee0"), 4))
    p.drawRoundedRect(QRectF(4, 8, 56, 48), 6, 6)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#3b8ee0"))
    _tri(p, 25, 20, 20, 24)
    p.end()
    return QIcon(pm)


# ----------------------------------------------------------------------------
# Small custom widgets
# ----------------------------------------------------------------------------
class ToolBtn(QAbstractButton):
    def __init__(self, kind, tip="", parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setToolTip(tip)
        self.setFixedSize(30, 26)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.ArrowCursor)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        if self.isDown():
            p.fillRect(self.rect(), C_PRESSED)
        elif self._hover:
            p.fillRect(self.rect(), C_HOVER)
        paint_icon(p, self.kind, QRectF(self.rect()), C_TEXT if self.isEnabled() else C_DIM)


class ClickLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, e):
        self.clicked.emit()


class ScreenInhibit:
    """Keeps the display and the Mac awake while playing: `caffeinate` runs as long as playback does."""

    def __init__(self):
        self.proc = None

    def on(self):
        cmd = P.keep_awake_command()
        if self.proc is not None or not cmd:
            return
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            self.proc = None

    def off(self):
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                pass
            self.proc = None


class VSep(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(8, 26)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setPen(C_BORDER)
        p.drawLine(4, 4, 4, 22)


class SeekBar(QWidget):
    seekRequested = Signal(float)
    seekFinished = Signal(float)
    M = 8

    def __init__(self):
        super().__init__()
        self.setFixedHeight(18)
        self.setMouseTracking(True)
        self._dur = 0.0
        self._pos = 0.0
        self._drag = False
        self._hover = False
        self._chapters = []
        self.show_tooltip = True

    def set_state(self, pos, dur):
        self._dur = dur or 0.0
        if not self._drag:
            self._pos = pos or 0.0
        self.update()

    def set_chapters(self, times):
        self._chapters = times
        self.update()

    def _x_to_t(self, x):
        w = max(1, self.width() - 2 * self.M)
        return max(0.0, min(1.0, (x - self.M) / w)) * self._dur

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), C_BG)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width() - 2 * self.M
        cy = self.height() / 2
        track = QRectF(self.M, cy - 2, w, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(C_BG_LIGHT)
        p.drawRoundedRect(track, 2, 2)
        if self._dur > 0:
            frac = max(0.0, min(1.0, self._pos / self._dur))
            p.setBrush(C_ACCENT)
            p.drawRoundedRect(QRectF(self.M, cy - 2, w * frac, 4), 2, 2)
            p.setBrush(C_DIM)
            for t in self._chapters:
                x = self.M + w * t / self._dur
                p.drawRect(QRectF(x - 0.5, cy - 4, 1, 8))
            p.setBrush(QColor("#d8d8d8") if (self._hover or self._drag) else QColor("#b0b0b0"))
            p.drawRoundedRect(QRectF(self.M + w * frac - 3, cy - 7, 6, 14), 2, 2)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._dur > 0:
            self._drag = True
            self._pos = self._x_to_t(e.position().x())
            self.seekRequested.emit(self._pos)
            self.update()

    def mouseMoveEvent(self, e):
        if self._dur <= 0:
            return
        t = self._x_to_t(e.position().x())
        if self.show_tooltip:
            QToolTip.showText(e.globalPosition().toPoint() - QPoint(0, 30), fmt_time(t), self)
        if self._drag:
            self._pos = t
            self.seekRequested.emit(t)
            self.update()

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = False
            self.seekFinished.emit(self._x_to_t(e.position().x()))


class VolumeSlider(QWidget):
    valueChanged = Signal(int)

    def __init__(self):
        super().__init__()
        self.setFixedSize(84, 26)
        self._v = 100
        self._drag = False

    def value(self):
        return self._v

    def set_value(self, v):
        v = max(0, min(100, int(v)))
        if v != self._v:
            self._v = v
            self.update()

    def _set_from_x(self, x):
        v = round((x - 6) / (self.width() - 12) * 100)
        v = max(0, min(100, v))
        if v != self._v:
            self._v = v
            self.update()
            self.valueChanged.emit(v)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width() - 12
        cy = self.height() / 2
        p.setPen(Qt.NoPen)
        p.setBrush(C_BG_LIGHT)
        p.drawRoundedRect(QRectF(6, cy - 2, w, 4), 2, 2)
        p.setBrush(C_ACCENT)
        p.drawRoundedRect(QRectF(6, cy - 2, w * self._v / 100, 4), 2, 2)
        p.setBrush(QColor("#c8c8c8"))
        p.drawRoundedRect(QRectF(6 + w * self._v / 100 - 3, cy - 7, 6, 14), 2, 2)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = True
            self._set_from_x(e.position().x())

    def mouseMoveEvent(self, e):
        if self._drag:
            self._set_from_x(e.position().x())

    def mouseReleaseEvent(self, e):
        self._drag = False

    def wheelEvent(self, e):
        step = 5 if e.angleDelta().y() > 0 else -5
        self._set_from_x(6 + (self._v + step) / 100 * (self.width() - 12))
        e.accept()


class ControlsPanel(QWidget):
    """Seek bar + button row, the same arrangement as MPC-HC."""

    def __init__(self):
        super().__init__()
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(QPalette.Window, C_BG)
        self.setPalette(pal)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.seek = SeekBar()
        v.addWidget(self.seek)
        self.toolbar = QWidget()
        h = QHBoxLayout(self.toolbar)
        h.setContentsMargins(6, 0, 6, 2)
        h.setSpacing(0)
        self.b_play = ToolBtn("play", "Play")
        self.b_pause = ToolBtn("pause", "Pause")
        self.b_stop = ToolBtn("stop", "Stop")
        self.b_prev = ToolBtn("prev", "Previous")
        self.b_back = ToolBtn("back", "Jump backward")
        self.b_fwd = ToolBtn("fwd", "Jump forward")
        self.b_next = ToolBtn("next", "Next")
        self.b_step = ToolBtn("step", "Step forward (one frame)")
        self.b_mute = ToolBtn("speaker", "Mute")
        self.volume = VolumeSlider()
        for w in (self.b_play, self.b_pause, self.b_stop, VSep(), self.b_prev, self.b_back,
                  self.b_fwd, self.b_next, VSep(), self.b_step):
            h.addWidget(w)
        h.addStretch(1)
        h.addWidget(self.b_mute)
        h.addWidget(self.volume)
        v.addWidget(self.toolbar)

    def wanted_height(self):
        h = 0
        if self.seek.isVisibleTo(self):
            h += self.seek.height()
        if self.toolbar.isVisibleTo(self):
            h += 28
        return h


# ----------------------------------------------------------------------------
# libmpv video widget (renders through Qt's OpenGL context: a 3.2 core profile on macOS)
# ----------------------------------------------------------------------------
class MpvWidget(QOpenGLWidget):
    _need_update = Signal()
    glReady = Signal()
    mouseClicked = Signal(str, QPoint)
    mouseDouble = Signal(str)
    wheelMoved = Signal(int)

    def __init__(self, mpv, parent=None):
        super().__init__(parent)
        self.mpv = mpv
        self.ctx = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self._need_update.connect(self.update, Qt.QueuedConnection)

    def initializeGL(self):
        from mpv import MpvGlGetProcAddressFn, MpvRenderContext

        def get_proc(_ctx, name):
            gl = QOpenGLContext.currentContext()
            if gl is None:
                return 0
            addr = gl.getProcAddress(name)
            return int(addr) if addr else 0

        self._get_proc = MpvGlGetProcAddressFn(get_proc)  # keep a reference
        self.ctx = MpvRenderContext(
            self.mpv, "opengl", opengl_init_params={"get_proc_address": self._get_proc})
        self.ctx.update_cb = lambda: self._need_update.emit()
        self.frameSwapped.connect(self._swapped)
        self.glReady.emit()

    def _swapped(self):
        if self.ctx is not None:
            self.ctx.report_swap()

    def paintGL(self):
        if self.ctx is None:
            return
        dpr = self.devicePixelRatioF()
        self.ctx.render(
            flip_y=True,
            opengl_fbo={"w": int(self.width() * dpr), "h": int(self.height() * dpr),
                        "fbo": self.defaultFramebufferObject()})

    def shutdown(self):
        if self.ctx is not None:
            self.makeCurrent()
            try:
                self.ctx.free()
            except Exception:
                pass
            self.ctx = None
            self.doneCurrent()

    # --- input (MPC-HC style: buttons act on release) --------------------------
    _BUTTONS = {Qt.LeftButton: "left", Qt.MiddleButton: "middle", Qt.RightButton: "right",
                Qt.BackButton: "x1", Qt.ForwardButton: "x2"}
    drag_enabled = False        # borderless window: drag the video to move the window

    def mousePressEvent(self, e):
        self._press_pos = e.globalPosition().toPoint()
        self._dragged = False
        self._swallow = False
        self.setFocus()

    def mouseMoveEvent(self, e):
        if (self.drag_enabled and e.buttons() & Qt.LeftButton and not self._dragged
                and (e.globalPosition().toPoint() - getattr(self, "_press_pos", e.globalPosition().toPoint())
                     ).manhattanLength() > 6):
            self._dragged = True
            wh = self.window().windowHandle()
            if wh is not None:
                wh.startSystemMove()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        name = self._BUTTONS.get(e.button())
        if name and not getattr(self, "_dragged", False) and not getattr(self, "_swallow", False):
            self.mouseClicked.emit(name, e.globalPosition().toPoint())
        self._swallow = False

    def mouseDoubleClickEvent(self, e):
        name = self._BUTTONS.get(e.button())
        self._swallow = True
        if name:
            self.mouseDouble.emit(name)

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d:
            self.wheelMoved.emit(1 if d > 0 else -1)


class Central(QWidget):
    """Video fills the area; the controls panel sits below it (normal mode) or
    floats over the bottom edge of the video (fullscreen)."""

    def __init__(self):
        super().__init__()
        self.video = None
        self.panel = None
        self.overlay = False
        self.setMinimumSize(320, 200)
        self.setAutoFillBackground(True)
        pal = self.palette()
        pal.setColor(QPalette.Window, QColor("black"))
        self.setPalette(pal)

    def attach(self, video, panel):
        self.video, self.panel = video, panel
        video.setParent(self)
        panel.setParent(self)
        self.relayout()

    def relayout(self):
        if self.video is None:
            return
        ph = self.panel.wanted_height() if self.panel.isVisibleTo(self) else 0
        w, h = self.width(), self.height()
        if self.overlay:
            self.video.setGeometry(0, 0, w, h)
            self.panel.setGeometry(0, h - ph, w, ph)
            self.panel.raise_()
        else:
            self.video.setGeometry(0, 0, w, max(0, h - ph))
            self.panel.setGeometry(0, h - ph, w, ph)

    def resizeEvent(self, e):
        self.relayout()


# ----------------------------------------------------------------------------
# Main window
# ----------------------------------------------------------------------------
class MainWindow(Commands, Menus, QMainWindow):
    MEDIA_FILTER = MEDIA_FILTER
    MEDIA_SUFFIXES = MEDIA_SUFFIXES

    prop = Signal(str, object)
    fileLoaded = Signal()
    fileEnded = Signal(str)

    def __init__(self, mpv_cls, files=None, fullscreen=False):
        super().__init__()
        self.settings = Settings()
        self.registry = {}          # action text -> (QAction, default shortcut)
        self.tray = None
        self.inhibit = ScreenInhibit()
        self._click_action = "none"
        self._theme = self.settings["theme"]
        self.disc_dir = None
        self._server = None
        self.setWindowIcon(make_app_icon())
        self.setAcceptDrops(True)
        self.setWindowTitle(APP_NAME)

        # --- state ---
        self.state = "stopped"          # stopped / playing / paused
        self.pos = 0.0
        self.dur = 0.0
        self.path = None
        self.playlist = []
        self.index = -1
        self.tracks = []
        self.chapters = []
        self.fs = False
        self.view_mode = "normal"
        self._resumed = False
        self._autofit_done = False
        self._pre_fs = {}
        self._last_stats = ""
        self._ctx_open = False

        # --- mpv ---
        self.mpv = mpv_cls(
            vo="libmpv", idle="yes", keep_open="no", input_default_bindings=False,
            input_vo_keyboard=False, osc="no", hwdec=self.settings["hwdec"],
            sub_auto="fuzzy", screenshot_format="png", ytdl=True,
            volume_max=100, log_handler=lambda *a: None, loglevel="error")
        self.mpv.observe_property("time-pos", lambda n, v: self.prop.emit(n, v))
        for name in ("duration", "pause", "idle-active", "path", "volume", "mute", "track-list",
                     "chapter-list", "speed", "video-params", "media-title", "hwdec-current"):
            self.mpv.observe_property(name, lambda n, v: self.prop.emit(n, v))

        @self.mpv.event_callback("file-loaded")
        def _loaded(ev):
            self.fileLoaded.emit()

        @self.mpv.event_callback("end-file")
        def _end(ev):
            reason = "eof"
            try:
                d = ev.as_dict()
                data = d.get("event", d)
                reason = data.get("reason", "eof") if isinstance(data, dict) else d.get("reason", "eof")
                if isinstance(reason, bytes):
                    reason = reason.decode()
            except Exception:
                pass
            self.fileEnded.emit(str(reason))

        self.prop.connect(self._on_prop)
        self.fileLoaded.connect(self._on_file_loaded)
        self.fileEnded.connect(self._on_file_ended)

        # --- widgets ---
        self.video = MpvWidget(self.mpv)
        self.panel = ControlsPanel()
        self.central = Central()
        self.setCentralWidget(self.central)
        self.central.attach(self.video, self.panel)
        self.video.mouseClicked.connect(self._video_click)
        self.video.mouseDouble.connect(self._video_dblclick)
        self.video.wheelMoved.connect(self._wheel)
        self.video.glReady.connect(self._gl_ready)

        p = self.panel
        p.seek.seekRequested.connect(lambda t: self.seek_to(t, exact=False))
        p.seek.seekFinished.connect(lambda t: self.seek_to(t, exact=True))
        p.b_play.clicked.connect(self.play)
        p.b_pause.clicked.connect(self.pause)
        p.b_stop.clicked.connect(self.stop)
        p.b_prev.clicked.connect(self.prev_item)
        p.b_next.clicked.connect(self.next_item)
        p.b_back.clicked.connect(lambda: self.jump(-self.settings["jump_small"]))
        p.b_fwd.clicked.connect(lambda: self.jump(self.settings["jump_small"]))
        p.b_step.clicked.connect(self.frame_step)
        p.b_mute.clicked.connect(self.toggle_mute)
        p.volume.valueChanged.connect(self.set_volume)

        self._build_status_bar()
        self._build_playlist_dock()
        self._build_info_docks()
        self._build_menus()
        self.apply_shortcuts()

        self.hide_timer = QTimer(self, singleShot=True, interval=2000)
        self.hide_timer.timeout.connect(self._fs_hide_ui)
        self.stats_timer = QTimer(self, interval=700)
        self.stats_timer.timeout.connect(self._update_info)
        self.stats_timer.start()
        QApplication.instance().installEventFilter(self)

        st = self.settings
        self.apply_settings()
        self.set_volume(st["volume"] if st["remember_volume"] else st["default_volume"])
        self.mpv.mute = bool(st["mute"])
        self.panel.b_mute.kind = "mute" if st["mute"] else "speaker"
        self._set_state("stopped")

        geo = st["geometry"]
        if geo and st["remember_window_size"]:
            self.setGeometry(*geo)
        else:
            self.resize(900, 560)
        self.act_seekbar.setChecked(bool(st["ui_seekbar"]))
        self.act_controls.setChecked(bool(st["ui_controls"]))
        self.act_status.setChecked(bool(st["ui_status"]))
        getattr(self, {"minimal": "act_minimal", "compact": "act_compact", "normal": "act_normal"}[st["start_view"]]).setChecked(True)
        if st["save_playlist"] and st["playlist"]:
            self.playlist = list(st["playlist"])
            for p in self.playlist:
                self.list.addItem(QListWidgetItem(os.path.basename(p) if "://" not in p else p))
            self.index = st["playlist_index"] if 0 <= st["playlist_index"] < len(self.playlist) else -1
            self._refresh_playlist_marks()
        self._start_files = files or []
        self._start_fullscreen = fullscreen

    # ------------------------------------------------------------------ setup
    def _gl_ready(self):
        if self._start_files:
            self.open_files(self._start_files)
        if self._start_fullscreen:
            self.toggle_fullscreen()

    def _build_status_bar(self):
        sb = self.statusBar()
        sb.setSizeGripEnabled(False)
        self.lbl_status = QLabel("Ready")
        self.lbl_info = QLabel("")
        self.lbl_time = ClickLabel("00:00:00 / 00:00:00")
        self.lbl_time.setMinimumWidth(130)
        self.lbl_time.setToolTip("Click to switch between total and remaining time")
        self.lbl_time.clicked.connect(self._toggle_remaining)
        self.lbl_time.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lbl_hw = QLabel("")
        self.lbl_hw.setAlignment(Qt.AlignCenter)
        self.lbl_hw.setMinimumWidth(30)
        self.lbl_hw.hide()
        sb.addWidget(self.lbl_status, 1)
        sb.addPermanentWidget(self.lbl_info)
        sb.addPermanentWidget(self.lbl_hw)
        sb.addPermanentWidget(self.lbl_time)

    def _build_playlist_dock(self):
        self.dock_pl = QDockWidget("Playlist", self)
        self.dock_pl.setObjectName("playlist")
        self.list = QListWidget()
        self.list.setDragDropMode(QListWidget.InternalMove)
        self.list.itemDoubleClicked.connect(lambda it: self.play_index(self.list.row(it)))
        self.list.model().rowsMoved.connect(self._playlist_reordered)
        self.list.setSelectionMode(QListWidget.ExtendedSelection)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(
            lambda p: self.playlist_context(self.list.mapToGlobal(p)))
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(2, 2, 2, 2)
        v.addWidget(self.list)
        h = QHBoxLayout()
        for text, slot in (("Add…", self.add_files_dialog), ("Remove", self._playlist_remove),
                           ("Clear", self._playlist_clear)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            h.addWidget(b)
        v.addLayout(h)
        self.dock_pl.setWidget(w)
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_pl)
        self.dock_pl.hide()

    def _build_info_docks(self):
        mono = QFont("monospace")
        mono.setStyleHint(QFont.Monospace)
        self.dock_stats = QDockWidget("Statistics", self)
        self.txt_stats = QPlainTextEdit(readOnly=True)
        self.txt_stats.setFont(mono)
        self.dock_stats.setWidget(self.txt_stats)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.dock_stats)
        self.dock_info = QDockWidget("Information", self)
        self.txt_info = QPlainTextEdit(readOnly=True)
        self.txt_info.setFont(mono)
        self.dock_info.setWidget(self.txt_info)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.dock_info)
        self.dock_stats.hide()
        self.dock_info.hide()

    def act(self, text, slot=None, shortcut=None, checkable=False, checked=False, menu=None):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
            a.setShortcutContext(Qt.WindowShortcut)
        a.setCheckable(checkable)
        if checkable:
            a.setChecked(checked)
        if slot:
            if checkable:
                a.toggled.connect(slot)
            else:
                a.triggered.connect(lambda _=False, s=slot: s())
        self.addAction(a)       # keeps shortcuts alive while the menu bar is hidden
        if text not in self.registry:
            self.registry[text] = (a, shortcut or "")
        if menu is not None:
            menu.addAction(a)
        return a


    # ----------------------------------------------------------- mpv helpers
    def prop_get(self, name, default=None):
        try:
            v = self.mpv._get_property(name)
            return default if v is None else v
        except Exception:
            return default

    def osd(self, text, ms=1500):
        if not self.settings["show_osd"]:
            return
        try:
            self.mpv.command("show-text", text, str(ms))
        except Exception:
            pass

    def setp(self, name, value):
        try:
            if isinstance(value, bool):
                value = "yes" if value else "no"
            self.mpv[name] = value
        except Exception as e:
            print(f"mpv option {name}={value!r}: {e}", file=sys.stderr)

    @staticmethod
    def _langs(text):
        return ",".join(x.strip() for x in str(text).replace(";", ",").split(",") if x.strip())

    def apply_settings(self):
        s, sp = self.settings, self.setp
        # theme / chrome
        if s["theme"] != self._theme:
            self._theme = s["theme"]
            apply_theme(QApplication.instance(), s["theme"])
        self.panel.seek.show_tooltip = bool(s["show_tooltip"])
        self.hide_timer.setInterval(int(float(s["fs_hide_delay"]) * 1000))
        self.act_disc.setEnabled(not s["disable_disc"])
        self._update_hw_badge()
        self.update_ontop()
        self._setup_tray()
        self._update_title()
        self._update_inhibit()
        self._refresh_time()
        self.apply_shortcuts()
        # decoding / video
        codecs = ",".join(s["hwdec_codecs"])
        sp("hwdec", s["hwdec"] if codecs else "no")
        sp("hwdec-codecs", codecs or "all")
        sp("vd-lavc-threads", int(s["vd_threads"]))
        sp("vd-lavc-skiploopfilter", s["vd_skiploop"])
        sp("vd-lavc-fast", bool(s["vd_fast"]))
        for k in ("scale", "cscale", "dscale"):
            sp(k, s[k])
        sp("deband", bool(s["deband"]))
        sp("deinterlace", bool(s["deinterlace"]))
        sp("dither-depth", s["dither_depth"])
        for k in ("brightness", "contrast", "saturation", "gamma", "hue"):
            sp(k, int(s[k]))
        sp("video-sync", s["video_sync"])
        sp("framedrop", s["framedrop"])
        sp("interpolation", bool(s["interpolation"]))
        sp("tscale", s["tscale"])
        sp("tone-mapping", s["tone_mapping"])
        sp("hdr-compute-peak", s["hdr_peak"])
        # audio
        sp("audio-device", s["audio_device"] or "auto")
        sp("audio-channels", s["audio_channels"])
        sp("audio-exclusive", bool(s["audio_exclusive"]))
        sp("audio-spdif", ",".join(s["audio_spdif"]))
        sp("audio-normalize-downmix", bool(s["audio_normalize_downmix"]))
        sp("replaygain", s["replaygain"])
        sp("audio-pitch-correction", bool(s["pitch_correction"]))
        sp("alang", self._langs(s["alang"]))
        sp("af", "lavfi=[dynaudnorm=f=250:g=15]" if s["audio_normalize"] else "")
        # subtitles
        sp("slang", self._langs(s["slang"]))
        sp("sub-auto", s["sub_auto"])
        sp("sub-file-paths", ":".join(x.strip() for x in str(s["sub_paths"]).split(";") if x.strip()))
        sp("sub-visibility", bool(s["sub_default_on"]))
        sp("subs-with-matching-audio", bool(s["subs_matching_audio"]))
        sp("subs-fallback", "default" if s["subs_fallback_default"] else "no")
        sp("sub-ass-override", "force" if s["sub_override_ass"] else "no")
        sp("sub-pos", int(s["sub_pos"]))
        sp("sub-font", s["sub_font"])
        sp("sub-font-size", int(s["sub_size"]))
        sp("sub-bold", bool(s["sub_bold"]))
        sp("sub-italic", bool(s["sub_italic"]))
        sp("sub-color", s["sub_color"])
        sp("sub-border-color", s["sub_border_color"])
        sp("sub-border-size", float(s["sub_border_size"]))
        sp("sub-shadow-color", s["sub_shadow_color"])
        sp("sub-shadow-offset", float(s["sub_shadow_offset"]))
        sp("sub-back-color", s["sub_back_color"])
        sp("sub-margin-y", int(s["sub_margin_y"]))
        sp("sub-margin-x", int(s["sub_margin_x"]))
        sp("sub-align-x", s["sub_align_x"])
        sp("sub-align-y", s["sub_align_y"])
        sp("sub-scale", float(s["sub_scale"]))
        sp("sub-scale-by-window", bool(s["sub_scale_by_window"]))
        sp("sub-codepage", s["sub_codepage"])
        sp("sub-fix-timing", bool(s["sub_fix_timing"]))
        sp("sub-ass", bool(s["sub_ass"]))
        # misc
        sp("osd-font-size", int(s["osd_size"]))
        sp("network-timeout", int(s["net_timeout"]))
        sp("screenshot-format", s["screenshot_format"])
        sp("screenshot-jpeg-quality", int(s["screenshot_quality"]))
        sp("ytdl", bool(s["ytdl"]))
        q = s["ytdl_quality"]
        sp("ytdl-format", "bestvideo+bestaudio/best" if q == "best"
           else f"bestvideo[height<=?{q}]+bestaudio/best[height<=?{q}]")
        if s["ytdl_path"]:
            sp("script-opts", f"ytdl_hook-ytdl_path={s['ytdl_path']}")
        for line in str(s["mpv_options"]).splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                sp(k.strip(), v.strip())
        self.set_repeat(s["repeat"], save=False)
        self._trim_history()

    def apply_shortcuts(self):
        over = self.settings["shortcuts"]
        for text, (a, default) in self.registry.items():
            a.setShortcut(QKeySequence(over.get(text, default)))

    def _trim_history(self):
        s = self.settings
        s["recent"] = s["recent"][:int(s["history_max"])]
        pos = s["positions"]
        while len(pos) > int(s["history_max"]):
            pos.pop(next(iter(pos)))

    # -------------------------------------------------------------- playback
    def open_files(self, paths, replace=True, play=True):
        paths = [str(p) for p in paths]
        expanded = []
        for p in paths:
            if p.lower().endswith((".m3u", ".m3u8")) and os.path.isfile(p):
                base = os.path.dirname(p)
                for line in Path(p).read_text(errors="ignore").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        expanded.append(line if "://" in line or os.path.isabs(line) else os.path.join(base, line))
            elif os.path.isdir(p):
                expanded += [str(f) for f in sorted(Path(p).iterdir()) if f.suffix.lower() in MEDIA_SUFFIXES]
            else:
                expanded.append(p)
        if not expanded:
            return
        if replace:
            self._remember_position()
            self._played = set()
            self.playlist = []
            self.list.clear()
        first = len(self.playlist)
        for p in expanded:
            self.playlist.append(p)
            self.list.addItem(QListWidgetItem(os.path.basename(p) if "://" not in p else p))
        if play:
            self.play_index(first)

    def add_files_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Add to playlist", self.settings["last_dir"], MEDIA_FILTER)
        if files:
            self.settings["last_dir"] = os.path.dirname(files[0])
            self.open_files(files, replace=False, play=self.index < 0)

    def play_index(self, i):
        if not (0 <= i < len(self.playlist)):
            return
        self._remember_position()
        self.index = i
        path = self.playlist[i]
        self.path = path
        if not path.startswith(("dvd://", "bd://")):
            self.disc_dir = None
        self._resumed = False
        self._autofit_done = False
        self._refresh_playlist_marks()
        self._add_recent(path)
        self.lbl_status.setText("Opening…")
        try:
            self.mpv.command("loadfile", path, "replace")
            self.mpv.pause = False
        except Exception as e:
            self.lbl_status.setText(f"Error: {e}")

    def pos_key(self):
        return f"{self.path}|{self.disc_dir}" if self.disc_dir else self.path

    def _on_file_loaded(self):
        st = self.settings
        self._set_state("playing")
        self._update_title()
        disc = bool(self.disc_dir)
        if (st["remember_disc_position"] if disc else st["remember_position"]) and not self._resumed and self.path:
            t = st["positions"].get(self.pos_key())
            if t:
                try:
                    self.mpv.seek(t, "absolute", "exact")
                except Exception:
                    pass
        if st["remember_panzoom"] and st["panzoom"]:
            for k, v in st["panzoom"].items():
                try:
                    self.mpv[k] = v
                except Exception:
                    pass
        try:
            self.mpv.speed = float(st["default_speed"])
        except Exception:
            pass
        dub = getattr(self, "_pending_dub", None)
        if dub:
            self._pending_dub = None
            try:
                self.mpv.command("audio-add", dub, "select")
            except Exception:
                pass
        self._info_key = None
        if st["start_paused"] and not self._resumed:
            self.mpv.pause = True
        self._resumed = True

    def _on_file_ended(self, reason):
        if reason in ("stop", "quit", "redirect"):
            return
        if reason == "error":
            self.lbl_status.setText("Error: cannot play this file")
        self.settings["positions"].pop(self.pos_key(), None)
        nxt = self.next_index()
        if reason == "error" and nxt is None:
            self._set_state("stopped")
            return
        if nxt is not None:
            self.play_index(nxt)
        elif self.settings["repeat"] == "playlist" and self.playlist:
            self.play_index(0)
        else:
            self._set_state("stopped")
            self.pos = 0
            self._refresh_time()
            if self.fs and self.settings["fs_exit_end"]:
                self.toggle_fullscreen()
            self._after_playback()

    def _title(self):
        t = self.prop_get("media-title") or (os.path.basename(self.path) if self.path else "")
        return t

    def play(self):
        if self.state == "stopped":
            if self.playlist:
                self.play_index(max(0, self.index) if self.index >= 0 else 0)
            else:
                self.open_dialog()
        else:
            self.mpv.pause = False

    def pause(self):
        if self.state == "playing":
            self.mpv.pause = True

    def toggle_pause(self):
        if self.state == "stopped":
            self.play()
        else:
            self.mpv.pause = not self.mpv.pause

    def stop(self):
        self._remember_position()
        try:
            self.mpv.command("stop")
        except Exception:
            pass
        self.pos = 0
        self._set_state("stopped")
        self._refresh_time()
        self.setWindowTitle(APP_NAME)

    def stop_and_clear(self):
        self.stop()
        self.playlist.clear()
        self.list.clear()
        self.index = -1
        self.path = None

    def next_item(self):
        # chapters first (MPC behaviour when the file has chapters), then playlist
        if self.index + 1 < len(self.playlist):
            self.play_index(self.index + 1)
        elif self.chapters:
            try:
                self.mpv.command("add", "chapter", "1")
            except Exception:
                pass

    def prev_item(self):
        if self.pos > 5 and self.state != "stopped":
            self.seek_to(0, exact=True)
        elif self.index > 0:
            self.play_index(self.index - 1)
        elif self.state != "stopped":
            self.seek_to(0, exact=True)

    def seek_to(self, t, exact=True):
        if self.state == "stopped":
            return
        try:
            self.mpv.seek(t, "absolute", "exact" if exact else "keyframes")
        except Exception:
            pass

    def jump(self, delta):
        if self.state == "stopped":
            return
        try:
            self.mpv.seek(delta, "relative", "exact")
        except Exception:
            pass
        self.osd(f"{fmt_time(self.pos + delta)} / {fmt_time(self.dur)}", 800)

    def frame_step(self):
        if self.state != "stopped":
            self.mpv.command("frame-step")

    def frame_back_step(self):
        if self.state != "stopped":
            self.mpv.command("frame-back-step")

    def set_speed(self, v):
        v = max(0.1, min(8.0, v))
        self.mpv.speed = v
        self.osd(f"Speed: {v:.2f}x")

    def change_speed(self, direction):
        self.set_speed(float(self.mpv.speed) + direction * self.settings["speed_step"])

    def set_volume(self, v):
        v = max(0, min(100, int(v)))
        self.mpv.volume = v
        self.panel.volume.set_value(v)
        self.settings["volume"] = v
        if v > 0 and self.mpv.mute:
            self.mpv.mute = False

    def change_volume(self, d):
        self.set_volume(int(float(self.mpv.volume)) + d)
        self.osd(f"Volume: {int(float(self.mpv.volume))}%")

    def toggle_mute(self, *_):
        self.mpv.mute = not self.mpv.mute

    def delay(self, name, d):
        v = float(self.prop_get(name, 0.0)) + d
        self.mpv.command("set", name, f"{v:.3f}")
        self.osd(f"{'Audio' if 'audio' in name else 'Subtitle'} delay: {v * 1000:+.0f} ms")

    def set_repeat(self, mode, save=True):
        self.settings["repeat"] = mode
        self.mpv.loop_file = "inf" if mode == "file" else "no"
        if save:
            self.settings.save()

    def ab_loop(self):
        a, b = self.prop_get("ab-loop-a", "no"), self.prop_get("ab-loop-b", "no")
        if a == "no":
            self.mpv.command("set", "ab-loop-a", str(self.pos))
            self.osd("A-B loop: A set")
        elif b == "no":
            self.mpv.command("set", "ab-loop-b", str(self.pos))
            self.osd("A-B loop: B set")
        else:
            self.mpv.command("set", "ab-loop-a", "no")
            self.mpv.command("set", "ab-loop-b", "no")
            self.osd("A-B loop: off")

    # ------------------------------------------------------- track handling
    def _tracks(self, kind):
        return [t for t in self.tracks if t.get("type") == kind]

    @staticmethod
    def _track_label(t):
        parts = [f"{t.get('id')}"]
        if t.get("title"):
            parts.append(t["title"])
        if t.get("lang"):
            parts.append(f"[{t['lang']}]")
        if t.get("codec"):
            parts.append(f"({t['codec']})")
        if t.get("external"):
            parts.append("external")
        return " ".join(parts)

    def _fill_track_menu(self, menu, kind, prop):
        menu.clear()
        tr = self._tracks(kind)
        if kind == "sub":
            a = menu.addAction("Enable")
            a.setCheckable(True)
            a.setChecked(self.prop_get("sid", False) not in (False, "no"))
            a.triggered.connect(lambda c: self.toggle_subs())
            menu.addSeparator()
            menu.addAction("Load Subtitle…", self.load_subtitle)
            menu.addSeparator()
        if not tr:
            d = menu.addAction("(none)")
            d.setEnabled(False)
            return
        grp = QActionGroup(menu)
        for t in tr:
            a = menu.addAction(self._track_label(t))
            a.setCheckable(True)
            a.setChecked(bool(t.get("selected")))
            grp.addAction(a)
            a.triggered.connect(lambda _c, i=t["id"], p=prop: self.mpv.command("set", p, str(i)))




    def _cycle(self, prop, kind, label):
        if self.state == "stopped":
            return
        try:
            self.mpv.command("cycle", prop)
        except Exception:
            pass
        QTimer.singleShot(150, lambda: self.osd(f"{label}: {self._sel_label(kind)}"))

    def _sel_label(self, kind):
        for t in self._tracks(kind):
            if t.get("selected"):
                return self._track_label(t)
        return "none"

    def next_audio(self):
        self._cycle("audio", "audio", "Audio")

    def next_sub(self):
        self._cycle("sub", "sub", "Subtitle")

    def toggle_subs(self):
        if self.prop_get("sub-visibility", True):
            self.mpv.command("set", "sub-visibility", "no")
            self.osd("Subtitles: off")
        else:
            self.mpv.command("set", "sub-visibility", "yes")
            self.osd("Subtitles: on")


    # ----------------------------------------------------------- properties
    def _on_prop(self, name, v):
        if name == "time-pos":
            self.pos = float(v) if v is not None else 0.0
            self._refresh_time()
        elif name == "duration":
            self.dur = float(v) if v is not None else 0.0
            self._refresh_time()
        elif name == "pause":
            if self.state != "stopped":
                self._set_state("paused" if v else "playing")
        elif name == "idle-active":
            if v and self.state != "stopped":
                pass  # end-file handler decides what to do next
        elif name == "volume":
            if v is not None:
                self.panel.volume.set_value(float(v))
        elif name == "mute":
            self.panel.b_mute.kind = "mute" if v else "speaker"
            self.panel.b_mute.update()
            self.act_mute.blockSignals(True)
            self.act_mute.setChecked(bool(v))
            self.act_mute.blockSignals(False)
            self.settings["mute"] = bool(v)
        elif name == "track-list":
            self.tracks = v or []
        elif name == "chapter-list":
            self.chapters = v or []
            self.panel.seek.set_chapters([c.get("time", 0) for c in self.chapters])
        elif name == "media-title":
            if v and self.state != "stopped":
                self._update_title()
        elif name == "video-params":
            if v and v.get("dw") and not self._autofit_done:
                self._autofit_done = True
                if self.settings["fs_on_open"] and not self.fs:
                    self.toggle_fullscreen()
                else:
                    self._autofit(v["dw"], v["dh"])
            if v and v.get("dw"):
                self.lbl_info.setText(f"{v['dw']}×{v['dh']}   ")
        elif name == "speed":
            self.sync_rate(v)
        elif name == "hwdec-current":
            self._update_hw_badge()

    def _update_hw_badge(self):
        """Show HW / SW for the file that is playing; hidden when idle or switched off in Options."""
        lbl = self.lbl_hw
        if not self.settings["show_hwdec_badge"] or self.state == "stopped" or not self.path:
            lbl.hide()
            return
        try:
            current = self.mpv.hwdec_current
            codec = self.mpv.video_codec or ""
            has_video = bool(self.mpv.video_params)
        except Exception:
            lbl.hide()
            return
        if not has_video:        # audio only: nothing to decode on the GPU
            lbl.hide()
            return
        text, active, tip = hwdec_badge(current, codec.split(" ")[0])
        lbl.setText(text)
        lbl.setToolTip(tip)
        lbl.setStyleSheet(
            "QLabel { color: #ffffff; background: #2e8b57; border-radius: 3px; padding: 0 4px; font-weight: bold; }"
            if active else
            "QLabel { color: #9a9a9a; background: transparent; border: 1px solid #6a6a6a;"
            " border-radius: 3px; padding: 0 4px; }")
        lbl.show()

    def _set_state(self, st):
        self.state = st
        text = {"stopped": "Stopped" if self.path else "Ready", "playing": "Playing", "paused": "Paused"}[st]
        self.lbl_status.setText(text)
        self.panel.b_play.setEnabled(st != "playing")
        self.panel.b_pause.setEnabled(st == "playing")
        self._update_hw_badge()
        if st == "stopped":
            self.lbl_info.setText("")
            self.dur = 0
            self.panel.seek.set_chapters([])
            self._update_title()
        self._refresh_time()
        self.update_ontop()
        self._update_inhibit()

    def _toggle_remaining(self):
        self.settings["time_remaining"] = not self.settings["time_remaining"]
        self._refresh_time()

    def _refresh_time(self):
        self.panel.seek.set_state(self.pos, self.dur)
        if getattr(self, "_osd_time", False) and int(self.pos) != getattr(self, "_osd_last", -1):
            self._osd_last = int(self.pos)
            self._update_osd_time()
        if self.settings["time_remaining"] and self.dur > 0:
            self.lbl_time.setText(f"-{fmt_time(max(0, self.dur - self.pos))} / {fmt_time(self.dur)}")
        else:
            self.lbl_time.setText(f"{fmt_time(self.pos)} / {fmt_time(self.dur)}")

    def _remember_position(self):
        st = self.settings
        if not self.path or not (st["remember_disc_position"] if self.disc_dir else st["remember_position"]):
            return
        if self.state not in ("playing", "paused"):
            return
        key = self.pos_key()
        st["positions"].pop(key, None)
        if self.dur > 60 and 10 < self.pos < self.dur - 30:
            st["positions"][key] = self.pos
        self._trim_history()

    # ------------------------------------------------------ list management
    def _refresh_playlist_marks(self):
        for i in range(self.list.count()):
            it = self.list.item(i)
            f = it.font()
            f.setBold(i == self.index)
            it.setFont(f)
            base = os.path.basename(self.playlist[i]) if "://" not in self.playlist[i] else self.playlist[i]
            it.setText(("▶ " if i == self.index else "") + base)

    def _playlist_reordered(self, *a):
        QTimer.singleShot(0, self._sync_order)

    def _sync_order(self):
        # rebuild self.playlist from the list widget order
        lookup = {}
        for p in self.playlist:
            lookup.setdefault(os.path.basename(p) if "://" not in p else p, []).append(p)
        new = []
        for i in range(self.list.count()):
            label = self.list.item(i).text().lstrip("▶ ").strip()
            if lookup.get(label):
                new.append(lookup[label].pop(0))
        if len(new) == len(self.playlist):
            cur = self.path
            self.playlist = new
            self.index = self.playlist.index(cur) if cur in self.playlist else -1
            self._refresh_playlist_marks()

    def _playlist_remove(self):
        rows = sorted({self.list.row(i) for i in self.list.selectedItems()}, reverse=True)
        for r in rows:
            self.list.takeItem(r)
            del self.playlist[r]
            if r < self.index:
                self.index -= 1
            elif r == self.index:
                self.index = -1
        self._refresh_playlist_marks()

    def _playlist_clear(self):
        self.stop_and_clear()

    # ----------------------------------------------------------- open dialogs
    def open_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Open", self.settings["last_dir"], MEDIA_FILTER)
        if files:
            self.settings["last_dir"] = os.path.dirname(files[0])
            self.open_files(files)

    def open_disc(self):
        d = QFileDialog.getExistingDirectory(self, "Open DVD / Blu-ray folder", self.settings["last_dir"])
        if d:
            kind = "bd://" if (Path(d) / "BDMV").exists() or Path(d).name == "BDMV" else "dvd://"
            opt = "bluray-device" if kind == "bd://" else "dvd-device"
            try:
                self.mpv.command("set", opt, d)
                self.disc_dir = d
                self.playlist, self.index = [kind], -1
                self.list.clear()
                self.list.addItem(os.path.basename(d))
                self.play_index(0)
            except Exception as e:
                QMessageBox.warning(self, APP_NAME, str(e))

    def open_url(self):
        text, ok = QInputDialog.getText(self, "Open URL/Stream", "URL:")
        if ok and text.strip():
            self.open_files([text.strip()])

    def load_subtitle(self):
        if self.state == "stopped":
            return
        f, _ = QFileDialog.getOpenFileName(self, "Load subtitle", self.settings["last_dir"], SUB_FILTER)
        if f:
            self.mpv.command("sub-add", f, "select")
            self.osd("Subtitle loaded")


    def save_image(self, ask):
        if self.state == "stopped":
            return
        ext = self.settings["screenshot_format"]
        name = f"{Path(self.path or 'snapshot').stem}_snapshot_{fmt_time(self.pos).replace(':', '.')}.{ext}"
        d = Path(self.settings["screenshot_dir"] or Path.home() / "Pictures")
        d.mkdir(parents=True, exist_ok=True)
        target = str(d / name)
        if ask:
            target, _ = QFileDialog.getSaveFileName(self, "Save Image", target, "PNG (*.png);;JPEG (*.jpg)")
            if not target:
                return
        try:
            self.mpv.command("screenshot-to-file", target, self.settings["screenshot_mode"])
            self.osd(f"Saved {os.path.basename(target)}", 2000)
        except Exception as e:
            self.osd(f"Screenshot failed: {e}")


    def show_options(self):
        OptionsDialog(self).exec()

    def about(self):
        QMessageBox.about(
            self, f"About {APP_NAME}",
            f"<b>{APP_NAME} {APP_VERSION}</b><br>A Media Player Classic – Home Cinema style "
            "player for macOS.<br>Qt (PySide6) + libmpv.<br><br>"
            "Inspired by MPC-HC; no MPC-HC code is used and this project is not affiliated with it.<br>"
            "Free software under the GNU GPL v3 or later.")

    # -------------------------------------------------------------- favourites / recent
    def _add_recent(self, path):
        if not self.settings["history_enabled"]:
            return
        r = [p for p in self.settings["recent"] if p != path]
        self.settings["recent"] = ([path] + r)[:int(self.settings["history_max"])]






    # --------------------------------------------------------- view handling
    def _toggle_part(self, which, visible):
        getattr(self.panel, which).setVisible(visible)
        self.central.relayout()

    def set_view_mode(self, mode):
        self.view_mode = mode
        minimal, compact = mode == "minimal", mode == "compact"
        self.menuBar().setVisible(not (minimal or compact))
        self.statusBar().setVisible(mode == "normal")
        self.panel.setVisible(not minimal)
        for d in (self.dock_pl, self.dock_stats, self.dock_info):
            if mode != "normal":
                d.hide()
        self.central.relayout()

    def _has_video(self):
        return any(t.get("type") == "video" and not t.get("albumart") for t in self.tracks)

    def update_ontop(self):
        mode = self.settings["ontop_mode"]
        want = (mode == "always"
                or (mode == "playing" and self.state == "playing")
                or (mode == "video" and self.state == "playing" and self._has_video()))
        if want != bool(self.windowFlags() & Qt.WindowStaysOnTopHint) and not self.fs:
            self.setWindowFlag(Qt.WindowStaysOnTopHint, want)
            if self.isVisible():
                self.show()
        if hasattr(self, "top_actions"):
            self._sync_dynamic_checks()

    def toggle_fullscreen(self):
        if not self.fs:
            self._pre_fs = {
                "menu": self.menuBar().isVisible(), "status": self.statusBar().isVisible(),
                "docks": [d for d in (self.dock_pl, self.dock_stats, self.dock_info) if d.isVisible()],
                "max": self.isMaximized()}
            self.fs = True
            self.menuBar().hide()
            self.statusBar().hide()
            for d in self._pre_fs["docks"]:
                d.hide()
            self.central.overlay = True
            mon, screens = self.settings["fs_monitor"], QApplication.screens()
            if self._fs_mon_ovr is not None:
                mon, self._fs_mon_ovr = self._fs_mon_ovr, None
            if 0 <= mon < len(screens) and self.windowHandle() is not None:
                self.windowHandle().setScreen(screens[mon])
                self.move(screens[mon].geometry().topLeft())
            self.showFullScreen()
            self.panel.hide()
            self.central.relayout()
            self.hide_timer.start()
        else:
            self.fs = False
            self.hide_timer.stop()
            self.unsetCursor()
            self.video.unsetCursor()
            self.central.overlay = False
            if self._pre_fs.get("max"):
                self.showMaximized()
            else:
                self.showNormal()
            self.menuBar().setVisible(self._pre_fs.get("menu", True))
            self.statusBar().setVisible(self._pre_fs.get("status", True))
            for d in self._pre_fs.get("docks", []):
                d.show()
            self.panel.setVisible(self.view_mode != "minimal")
            self.central.relayout()

    def _fs_hide_ui(self):
        if not self.fs or self._ctx_open:
            return
        if self.panel.underMouse():
            self.hide_timer.start()
            return
        self.panel.hide()
        self.central.relayout()
        if self.settings["hide_cursor_fullscreen"]:
            self.video.setCursor(Qt.BlankCursor)

    def _fs_show_ui(self):
        self.video.unsetCursor()
        if not self.panel.isVisible():
            self.panel.show()
            self.central.relayout()
        self.hide_timer.start()

    def eventFilter(self, obj, ev):
        if self.fs and ev.type() == QEvent.MouseMove:
            try:
                local = self.central.mapFromGlobal(ev.globalPosition().toPoint())
                if local.y() > self.central.height() - 90 or self.panel.isVisible():
                    self._fs_show_ui()
                else:
                    self.video.unsetCursor()
                    self.hide_timer.start()
            except Exception:
                pass
        return super().eventFilter(obj, ev)

    def zoom_window(self, factor):
        if self.fs or self.isMaximized():
            return
        vp = self.prop_get("video-params") or {}
        w, h = vp.get("dw"), vp.get("dh")
        if not w:
            return
        chrome_w = self.width() - self.video.width()
        chrome_h = self.height() - self.video.height()
        self.resize(int(w * factor) + chrome_w, int(h * factor) + chrome_h)

    def _autofit(self, w, h):
        if not self.settings["autofit"] or self.fs or self.isMaximized():
            return
        factor = self.settings["autofit_percent"] / 100
        scr = self.screen().availableGeometry()
        max_w, max_h = scr.width() * 0.85, scr.height() * 0.80
        factor = min(factor, max_w / w, max_h / h)
        self.zoom_window(max(factor, 0.1))
        if self.settings["center_on_open"]:
            self.move(scr.center() - self.rect().center())

    def set_aspect(self, val):
        self.mpv.video_aspect_override = val
        self.osd(f"Aspect ratio: {'default' if val == '-1' else val}")

    def _vzoom(self, d):
        self.mpv.video_zoom = float(self.mpv.video_zoom) + d

    def reset_pan(self):
        self.mpv.video_zoom = 0
        self.mpv.video_pan_x = 0
        self.mpv.video_pan_y = 0

    # ----------------------------------------------------------- input events





    # ----------------------------------------------------------- input events
    MOUSE_KEYS = {"next": "nav_next", "prev": "nav_prev", "step": "step_f", "options": "options",
                  "properties": "properties", "save_image": "save_image_auto", "ontop": "ontop_toggle",
                  "next_audio": "a_next", "next_sub": "s_next", "toggle_subs": "s_toggle",
                  "seek_fwd": "j_sf", "seek_back": "j_sb", "vol_up": "vol_up", "vol_down": "vol_down",
                  "quick_open": "quick_open", "fs_secondary": "fullscreen2", "close": "close",
                  "file_next": "file_next", "file_prev": "file_prev"}

    def run_mouse_action(self, name, pos=None):
        if name in ("menu", "menu_short"):
            self.player_menu(False, pos)
        elif name == "menu_long":
            self.player_menu(True, pos)
        elif name == "playpause":
            self.toggle_pause()
        elif name == "fullscreen":
            self.toggle_fullscreen()
        elif name == "mute":
            self.toggle_mute()
        elif name == "stop":
            self.stop()
        elif name in self.MOUSE_KEYS:
            self.A[self.MOUSE_KEYS[name]].trigger()

    def _video_click(self, button, pos):
        self._click_action = self.settings["mouse_" + button]
        self.run_mouse_action(self._click_action, pos)
        if self.fs:
            self._fs_show_ui()

    def _video_dblclick(self, button):
        if button != "left":
            return
        # the first click of the double click already ran its action -> undo toggles
        if self._click_action in ("playpause", "mute", "fullscreen"):
            self.run_mouse_action(self._click_action)
        self.run_mouse_action(self.settings["mouse_double"])

    def _wheel(self, d):
        ctrl = bool(QApplication.keyboardModifiers() & Qt.ControlModifier)
        mode = self.settings["mouse_ctrl_wheel" if ctrl else "mouse_wheel"]
        if mode == "volume":
            self.change_volume(d * self.settings["volume_step"])
        elif mode == "seek":
            self.jump(d * self.settings["jump_small"])
        elif mode == "zoom":
            self._vzoom(0.05 * d)

    def show_properties(self):
        if self.state != "stopped":
            D.PropertiesDialog(self).exec()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.fs:
            self.toggle_fullscreen()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() == Qt.NoModifier:
            self.toggle_fullscreen()
        else:
            super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() or u.toString() for u in e.mimeData().urls()]
        if files:
            exts = [f for f in files if Path(f).suffix.lower() in set("." + x for x in SUB_EXT.split())]
            if exts and self.state != "stopped":
                for f in exts:
                    self.mpv.command("sub-add", f, "select")
            else:
                self.open_files(files)

    # -------------------------------------------------------------- info docks
    def _update_info(self):
        if self.state == "stopped":
            return
        if self.dock_stats.isVisible():
            g = self.prop_get
            vp = g("video-params") or {}
            ap = g("audio-params") or {}
            lines = [
                f"Video codec     : {g('video-codec', '-')}",
                f"Resolution      : {vp.get('w', '?')}x{vp.get('h', '?')}  (display {vp.get('dw', '?')}x{vp.get('dh', '?')})",
                f"Frame rate      : {g('container-fps', 0) or 0:.3f} fps (estimated {g('estimated-vf-fps', 0) or 0:.2f})",
                f"Pixel format    : {vp.get('pixelformat', '-')}  hwdec: {g('hwdec-current', 'no')}",
                f"Dropped frames  : {g('frame-drop-count', 0)} (decoder {g('decoder-frame-drop-count', 0)})",
                f"Video bitrate   : {(g('video-bitrate', 0) or 0) / 1000:.0f} kbit/s",
                f"A/V sync        : {(g('avsync', 0) or 0) * 1000:+.1f} ms",
                f"Audio codec     : {g('audio-codec-name', '-')}",
                f"Audio format    : {ap.get('samplerate', '?')} Hz, {ap.get('hr-channels', '?')}",
                f"Audio bitrate   : {(g('audio-bitrate', 0) or 0) / 1000:.0f} kbit/s",
                f"Cache           : {g('demuxer-cache-duration', 0) or 0:.1f} s",
                f"Speed           : {g('speed', 1.0)}x",
            ]
            text = "\n".join(lines)
            if text != self._last_stats:
                self._last_stats = text
                self.txt_stats.setPlainText(text)
        if self.dock_info.isVisible() and getattr(self, "_info_key", None) != (self.path, self._title()):
            self._info_key = (self.path, self._title())
            meta = self.prop_get("metadata", {}) or {}
            lines = [f"Title : {self._title()}", f"File  : {self.path}"]
            lines += [f"{k}: {v}" for k, v in meta.items()]
            self.txt_info.setPlainText("\n".join(lines))

    # --------------------------------------------------------- title / tray / misc
    def _update_title(self):
        if self.state == "stopped" or not self.path:
            self.setWindowTitle(APP_NAME)
            return
        mode = self.settings["title_mode"]
        url = "://" in self.path
        base = self.path if url else os.path.basename(self.path)
        mt = self.prop_get("media-title") or base
        if mode == "path":
            t = self.path
        elif mode == "stem":
            t = base if url else os.path.splitext(base)[0]
        elif mode == "title":
            t = mt
        else:
            t = mt if url else base
        self.setWindowTitle(f"{t} - {APP_NAME}")

    def _setup_tray(self):
        want = bool(self.settings["tray"]) and QSystemTrayIcon.isSystemTrayAvailable()
        if want and self.tray is None:
            self.tray = QSystemTrayIcon(make_app_icon(), self)
            menu = QMenu()
            menu.addAction("Play/Pause", self.toggle_pause)
            menu.addAction("Stop", self.stop)
            menu.addSeparator()
            menu.addAction("Show/Hide", self._toggle_visible)
            menu.addAction("Exit", self.close)
            self._tray_menu = menu
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda r: self._toggle_visible() if r == QSystemTrayIcon.Trigger else None)
        if self.tray is not None:
            self.tray.setVisible(want)

    def _toggle_visible(self):
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def changeEvent(self, e):
        if (e.type() == QEvent.WindowStateChange and self.isMinimized() and self.settings["minimize_to_tray"]
                and self.tray is not None and self.tray.isVisible()):
            QTimer.singleShot(0, self.hide)
        super().changeEvent(e)

    def _update_inhibit(self):
        if self.state == "playing" and self.settings["inhibit_screensaver"]:
            self.inhibit.on()
        else:
            self.inhibit.off()

    def remote_open(self, data):
        files = data.get("files", [])
        if files:
            self.open_files(files, replace=not data.get("append"))
        if self.isMinimized() or not self.isVisible():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        if data.get("fullscreen") and not self.fs:
            self.toggle_fullscreen()


    # ------------------------------------------------------------------- exit
    def closeEvent(self, e):
        self._remember_position()
        st = self.settings
        if st["remember_window_size"] and not self.fs and not self.isMaximized():
            g = self.geometry()
            st["geometry"] = [g.x(), g.y(), g.width(), g.height()]
        st["ui_seekbar"] = self.act_seekbar.isChecked()
        st["ui_controls"] = self.act_controls.isChecked()
        st["ui_status"] = self.act_status.isChecked()
        st["playlist"] = list(self.playlist) if st["save_playlist"] else []
        st["playlist_index"] = self.index
        if st["remember_panzoom"]:
            pz = {}
            for k in ("video-zoom", "video-pan-x", "video-pan-y"):
                v = self.prop_get(k, 0)
                if v:
                    pz[k] = v
            st["panzoom"] = pz
        st.save()
        self.inhibit.off()
        if self.tray is not None:
            self.tray.hide()
        try:
            self.video.shutdown()
            self.mpv.terminate()
        except Exception:
            pass
        super().closeEvent(e)


# ----------------------------------------------------------------------------
ORIG_STYLE = None


def apply_theme(app, mode="dark"):
    global ORIG_STYLE
    if ORIG_STYLE is None:
        ORIG_STYLE = app.style().objectName()
    if mode == "system":
        app.setStyle(ORIG_STYLE)
        app.setPalette(app.style().standardPalette())
        app.setStyleSheet("")
        return
    app.setStyle(QStyleFactory.create("Fusion"))
    if mode == "light":
        app.setPalette(app.style().standardPalette())
        app.setStyleSheet("")
        return
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor("#252525"))
    pal.setColor(QPalette.WindowText, C_TEXT)
    pal.setColor(QPalette.Base, QColor("#1a1a1a"))
    pal.setColor(QPalette.AlternateBase, QColor("#232323"))
    pal.setColor(QPalette.ToolTipBase, QColor("#2f2f2f"))
    pal.setColor(QPalette.ToolTipText, C_TEXT)
    pal.setColor(QPalette.Text, C_TEXT)
    pal.setColor(QPalette.Button, QColor("#2e2e2e"))
    pal.setColor(QPalette.ButtonText, C_TEXT)
    pal.setColor(QPalette.BrightText, Qt.white)
    pal.setColor(QPalette.Highlight, C_ACCENT)
    pal.setColor(QPalette.HighlightedText, Qt.white)
    pal.setColor(QPalette.Mid, QColor("#4a4a4a"))
    pal.setColor(QPalette.Disabled, QPalette.Text, C_DIM)
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, C_DIM)
    pal.setColor(QPalette.Disabled, QPalette.WindowText, C_DIM)
    app.setPalette(pal)
    app.setStyleSheet("QStatusBar{background:#1f1f1f;color:#cfcfcf;} QStatusBar::item{border:none;}"
                      "QMenuBar{background:#252525;} QMenuBar::item:selected{background:#3a3a3a;}"
                      "QDockWidget{font-weight:bold;}")


def _instance_name():
    return f"mpc-macos-{os.getuid()}"


def send_to_running(files, fullscreen, append):
    sock = QLocalSocket()
    sock.connectToServer(_instance_name())
    if not sock.waitForConnected(300):
        return False
    files = [f if "://" in f else os.path.abspath(f) for f in files]
    sock.write(json.dumps({"files": files, "fullscreen": fullscreen, "append": append}).encode() + b"\n")
    sock.waitForBytesWritten(1500)
    sock.disconnectFromServer()
    return True


def start_server(win):
    name = _instance_name()
    QLocalServer.removeServer(name)
    server = QLocalServer(win)

    def on_conn():
        while server.hasPendingConnections():
            sock = server.nextPendingConnection()

            def read(sock=sock):
                for line in bytes(sock.readAll()).splitlines():
                    try:
                        win.remote_open(json.loads(line.decode()))
                    except Exception as e:
                        print("remote open failed:", e, file=sys.stderr)
            sock.readyRead.connect(read)
            sock.waitForReadyRead(200)
            read()
    server.newConnection.connect(on_conn)
    server.listen(name)
    win._server = server


class MacApplication(QApplication):
    """Finder, the Dock and "Open With" deliver files as events, not as command-line arguments."""

    def __init__(self, argv):
        super().__init__(argv)
        self.win = None
        self.pending = []

    def attach(self, win):
        self.win = win
        if self.pending:
            win.remote_open({"files": self.pending, "append": False})
            self.pending = []

    def event(self, e):
        if e.type() == QEvent.FileOpen:
            path = e.file() or e.url().toString()
            if path:
                if self.win is not None:
                    self.win.remote_open({"files": [path], "append": False})
                else:
                    self.pending.append(path)
            return True
        return super().event(e)


def selftest():
    """Used by the build: proves that Qt, libmpv and the helper tools load from the packaged app."""
    import shutil
    P.setup_environment()
    P.prefer_bundled_libmpv()
    from mpv import MPV
    locale.setlocale(locale.LC_NUMERIC, "C")
    m = MPV(vo="null", ao="null", ytdl=False)
    print(f"{APP_NAME} {APP_VERSION}: libmpv ok, {m.mpv_version}")
    m.terminate()
    for tool in ("ffmpeg", "mediainfo"):
        print(f"{tool}: {shutil.which(tool) or 'not found (optional)'}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mpc-macos", description=__doc__.strip().splitlines()[0])
    ap.add_argument("files", nargs="*", help="files, folders, playlists or URLs to open")
    ap.add_argument("--fullscreen", "-f", action="store_true", help="start in fullscreen")
    ap.add_argument("--new-instance", action="store_true", help="do not hand over to a running player")
    ap.add_argument("--selftest", action="store_true", help=argparse.SUPPRESS)
    args, _unknown = ap.parse_known_args(argv)     # Finder may add arguments of its own
    if args.selftest:
        return selftest()

    P.setup_environment()
    if P.IS_MAC:
        # macOS only offers OpenGL through a core profile; libmpv's renderer needs 3.2 or newer.
        fmt = QSurfaceFormat()
        fmt.setVersion(3, 2)
        fmt.setProfile(QSurfaceFormat.CoreProfile)
        QSurfaceFormat.setDefaultFormat(fmt)
    app = MacApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    locale.setlocale(locale.LC_NUMERIC, "C")     # libmpv requires this
    settings = Settings()
    mode = "new" if args.new_instance else settings["instance_mode"]
    if mode != "new" and send_to_running(args.files, args.fullscreen, mode == "append"):
        return 0
    apply_theme(app, settings["theme"])
    P.prefer_bundled_libmpv()
    try:
        from mpv import MPV
    except Exception as e:
        print("python-mpv / libmpv not available:", e, file=sys.stderr)
        QMessageBox.critical(None, APP_NAME, f"Could not load libmpv:\n{e}\n\n"
                             "If you run from source: brew install mpv && pip install python-mpv")
        return 1
    win = MainWindow(MPV, [os.path.abspath(f) if "://" not in f else f for f in args.files], args.fullscreen)
    if mode != "new":
        start_server(win)
    win.show()
    app.attach(win)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
