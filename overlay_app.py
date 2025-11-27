import sys
from pathlib import Path
import ctypes

from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtGui import (
    QPainter,
    QPen,
    QPixmap,
    QColor,
    QIcon,
    QPainterPath,
)
from PyQt6.QtCore import Qt, QPoint, QPointF


# ---- Windows click-through helpers ----
IS_WINDOWS = sys.platform.startswith("win")

if IS_WINDOWS:
    user32 = ctypes.windll.user32
    GWL_EXSTYLE = -20
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_LAYERED = 0x00080000


class Overlay(QWidget):
    def __init__(self):
        super().__init__()

        print("Overlay __init__")

        # Frameless, always-on-top, no taskbar entry
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, False)
        # self.setWindowFlag(Qt.WindowType.Tool)

        # Allow per-pixel transparency
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        # Optional icon (if you copied Icon.ico here)
        icon_path = Path("resources/Icon.ico")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setWindowTitle(
            "Overlay  |  Esc: exit, C: clear, 1–5: colors, wheel: size, T: passthrough"
        )

        # Drawing state
        self.drawing = False
        self.last_point = QPoint()
        self.pen_color = QColor(255, 0, 0)
        self.pen_width = 5

        # Canvas created on first resize
        self.canvas: QPixmap | None = None

        # Path for the stroke currently being drawn (for smoothing)
        self.current_path: QPainterPath | None = None

        # Pass-through mode flag (for interacting with screen underneath)
        self.pass_through = False
        self.set_pass_through(False)  # ensure initial state is correct

    # ---- pass-through control ----
    def set_pass_through(self, enable: bool):
        """Enable/disable mouse click-through while keeping keyboard working."""
        self.pass_through = enable

        # Qt-level (good for non-Windows / general)
        self.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
            enable,
        )

        if IS_WINDOWS:
            # Native Windows-level style so the OS ignores the window for mouse hits
            hwnd = self.winId().__int__()
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if enable:
                ex_style |= WS_EX_LAYERED | WS_EX_TRANSPARENT
            else:
                ex_style &= ~WS_EX_TRANSPARENT
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)

        print(f"Pass-through mode: {self.pass_through}")

    def resizeEvent(self, event):
        print(f"resizeEvent {self.width()}x{self.height()}")
        if self.width() > 0 and self.height() > 0:
            new_canvas = QPixmap(self.size())
            new_canvas.fill(Qt.GlobalColor.transparent)

            if self.canvas is not None:
                p = QPainter(new_canvas)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                p.drawPixmap(0, 0, self.canvas)
                p.end()

            self.canvas = new_canvas

        super().resizeEvent(event)

    # ---- mouse drawing ----
    def mousePressEvent(self, event):
        if self.pass_through:
            return
        print("mousePressEvent")
        if event.button() == Qt.MouseButton.LeftButton:
            self.drawing = True
            start = event.position().toPoint()
            self.last_point = start
            self.current_path = QPainterPath()
            self.current_path.moveTo(QPointF(start))

    def mouseMoveEvent(self, event):
        if self.pass_through:
            return
        if self.drawing and (event.buttons() & Qt.MouseButton.LeftButton):
            if self.canvas is None or self.current_path is None:
                return

            current = event.position().toPoint()

            # Use midpoint + quadTo for a smoother curve
            mid_x = (self.last_point.x() + current.x()) / 2
            mid_y = (self.last_point.y() + current.y()) / 2
            midf = QPointF(mid_x, mid_y)

            self.current_path.quadTo(QPointF(self.last_point), midf)
            self.last_point = current

            self.update()  # just repaint, don't draw to canvas yet

    def mouseReleaseEvent(self, event):
        if self.pass_through:
            return
        print("mouseReleaseEvent")
        if event.button() == Qt.MouseButton.LeftButton:
            self.drawing = False

            # When the stroke finishes, bake the path into the canvas
            if self.canvas is not None and self.current_path is not None:
                p = QPainter(self.canvas)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                pen = QPen(
                    self.pen_color,
                    self.pen_width,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
                p.setPen(pen)
                p.drawPath(self.current_path)
                p.end()

            self.current_path = None  # reset path
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Dim background
        p.fillRect(self.rect(), QColor(0, 0, 0, 80))

        # Draw stored strokes
        if self.canvas is not None:
            p.drawPixmap(0, 0, self.canvas)

        # Draw the current (live) smooth path on top
        if self.current_path is not None:
            pen = QPen(
                self.pen_color,
                self.pen_width,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            p.setPen(pen)
            p.drawPath(self.current_path)

        p.end()

    # ---- keyboard + wheel ----
    def keyPressEvent(self, event):
        key = event.key()
        print(f"keyPressEvent: {key}")

        if key == Qt.Key.Key_Escape:
            QApplication.quit()

        elif key == Qt.Key.Key_C:
            if self.canvas is not None:
                self.canvas.fill(Qt.GlobalColor.transparent)
                self.update()

        elif key == Qt.Key.Key_1:
            self.pen_color = QColor(255, 0, 0)
        elif key == Qt.Key.Key_2:
            self.pen_color = QColor(0, 255, 0)
        elif key == Qt.Key.Key_3:
            self.pen_color = QColor(0, 0, 255)
        elif key == Qt.Key.Key_4:
            self.pen_color = QColor(255, 255, 0)
        elif key == Qt.Key.Key_5:
            self.pen_color = QColor(255, 255, 255)

        elif key == Qt.Key.Key_T:
            # Toggle pass-through mode
            self.set_pass_through(not self.pass_through)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta > 0:
            self.pen_width = min(self.pen_width + 1, 40)
        else:
            self.pen_width = max(self.pen_width - 1, 1)
        print(f"pen_width = {self.pen_width}")


def main():
    print("Starting app…")
    app = QApplication(sys.argv)
    overlay = Overlay()
    overlay.showFullScreen()
    print("Overlay shown, entering event loop")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
