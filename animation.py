"""Lightweight sprite animation; active only while its alert is visible."""
import json
from pathlib import Path
import sys

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QLabel


class AnimatedCat(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAccessibleName("跳跳猫动画")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.frame = 0
        resources = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets"
        self.available = (resources / "cat-animation.json").exists()
        if not self.available:
            self.hide()
            return
        self.meta = json.loads((resources / "cat-animation.json").read_text(encoding="utf-8"))
        self.sheet_path = resources / "cat-sprite.png"
        self.sheet = QPixmap()
        self.available = self.sheet_path.exists()
        self.timer.setInterval(round(1000 / self.meta["fps"]))

    def advance(self):
        self.frame = (self.frame + 1) % self.meta["count"]
        self.draw_frame()

    def draw_frame(self):
        width, height, columns = (self.meta[k] for k in ("width", "height", "columns"))
        pixmap = self.sheet.copy((self.frame % columns) * width,
                                (self.frame // columns) * height, width, height)
        self.setPixmap(pixmap.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation))

    def showEvent(self, event):
        super().showEvent(event)
        if self.available:
            # QPixmap.load caches file images globally; QImage avoids retaining
            # the sprite after the alert is acknowledged.
            self.sheet = QPixmap.fromImage(QImage(str(self.sheet_path)))
            if self.sheet.isNull():
                return
            self.frame = 0
            self.draw_frame()
            self.timer.start()
            self.raise_()

    def hideEvent(self, event):
        self.timer.stop()
        self.clear()
        self.sheet = QPixmap()
        super().hideEvent(event)
