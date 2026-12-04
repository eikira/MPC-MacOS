#!/usr/bin/env python3
"""Regenerates assets/mpc-macos-<size>.png and assets/mpc-macos.icns from assets/mpc-macos.svg.
Needs PySide6 and Pillow:  QT_QPA_PLATFORM=offscreen python3 scripts/make-icons.py"""
import io
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).resolve().parent.parent / "assets"
PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
ICNS_SIZES = (16, 32, 64, 128, 256, 512, 1024)

app = QGuiApplication(sys.argv[:1])
renderer = QSvgRenderer(str(ASSETS / "mpc-macos.svg"))


def render(n):
    img = QImage(n, n, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    renderer.render(p)
    p.end()
    return img


def to_pil(img):
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGBA")


for n in PNG_SIZES:
    render(n).save(str(ASSETS / f"mpc-macos-{n}.png"))
big = to_pil(render(1024))
big.save(ASSETS / "mpc-macos.icns", format="ICNS", sizes=[(s, s) for s in ICNS_SIZES])
print("icons written to", ASSETS)
