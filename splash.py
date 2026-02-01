# splash.py
# Requires: pip install PySide6

import os
import random
from PySide6.QtCore import Qt, QTimer, QPointF, QEasingCurve
from PySide6.QtGui import QPainter, QColor, QLinearGradient, QBrush, QPolygonF, QPixmap
from PySide6.QtWidgets import QWidget


class AnimatedMeshSplash(QWidget):
    def __init__(self, main_window_class, w=1100, h=700, triangle_count=28, fade_duration=2500):
        super().__init__()
        self.main_window_class = main_window_class

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(w, h)

        # --- Triangle animation setup ---
        self.progress = 0.0
        self.easing = QEasingCurve(QEasingCurve.OutCubic)

        self.triangles = []
        for _ in range(triangle_count):
            cx = random.randint(80, self.width() - 80)
            cy = random.randint(60, self.height() - 60)

            p1 = QPointF(cx + random.randint(-120, 120), cy + random.randint(-90, 90))
            p2 = QPointF(cx + random.randint(-120, 120), cy + random.randint(-90, 90))
            p3 = QPointF(cx + random.randint(-120, 120), cy + random.randint(-90, 90))

            tri = {
                "final_pts": [p1, p2, p3],
                "offset": random.randint(120, 360),
                "delay": random.uniform(0.0, 0.65),
                "hue": random.randint(200, 280),
            }
            self.triangles.append(tri)

        # Timer for triangle animation
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000 // 24)  # 24 FPS

        # --- Load PNG frames ---
        self.frames = []
        frame_folder = "frames"
        frame_files = sorted(os.listdir(frame_folder))
        for file_name in frame_files:
            if file_name.endswith(".png"):
                pix = QPixmap(os.path.join(frame_folder, file_name))
                self.frames.append(pix)

        self.current_frame = 0
        self.next_frame = 1
        self.frame_progress = 0.0
        self.frame_duration = 1.0

        # Timer for smooth frame playback
        self.frame_timer = QTimer(self)
        self.frame_timer.timeout.connect(self.next_frame_tick)
        self.frame_timer.start(1000 // 24)  # 24 FPS

        # Fade-out variables
        self.finished = False
        self.fading = False
        self.fade_opacity = 1.0
        self.fade_duration = fade_duration  # in milliseconds
        self.fade_timer = QTimer(self)
        self.fade_timer.timeout.connect(self.fade_step)

    # Triangle animation tick
    def _tick(self):
        self.progress += 0.018
        if self.progress >= 1.0:
            self.progress = 1.0
            self.timer.stop()
        self.check_finished()
        self.update()

    # Smooth frame crossfade tick
    def next_frame_tick(self):
        if len(self.frames) <= 1:
            return

        self.frame_progress += 1.0
        if self.frame_progress >= self.frame_duration:
            self.frame_progress = 0.0
            if self.next_frame < len(self.frames) - 1:
                self.current_frame = self.next_frame
                self.next_frame += 1
            else:
                self.current_frame = self.next_frame  # stay on last frame
        self.check_finished()
        self.update()

    # Check if all animations are done
    def check_finished(self):
        if not self.finished and self.progress >= 1.0 and self.current_frame == len(self.frames) - 1:
            self.finished = True
            self.start_fade()

    # Start fade-out animation
    def start_fade(self):
        self.fading = True
        self.fade_opacity = 1.0
        self.fade_steps = int(self.fade_duration / (1000 / 24))  # 24 FPS steps
        self.fade_step_count = 0
        self.fade_timer.start(1000 // 24)

    # Fade-out step
    def fade_step(self):
        self.fade_step_count += 1
        self.fade_opacity = max(0.0, 1.0 - self.fade_step_count / self.fade_steps)
        self.update()
        if self.fade_step_count >= self.fade_steps:
            self.fade_timer.stop()
            self.show_main_window()

    # Show main window
    def show_main_window(self):
        self.main_window = self.main_window_class()
        self.main_window.show()
        self.close()

    # Paint event
    def paintEvent(self, ev):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), Qt.transparent)

        # Draw triangles with fade
        for tri in self.triangles:
            if self.progress <= tri["delay"]:
                eff = 0.0
            else:
                denom = (1.0 - tri["delay"])
                eff = (self.progress - tri["delay"]) / denom
                eff = max(0.0, min(1.0, eff))

            eased = self.easing.valueForProgress(eff)

            cur_poly = QPolygonF()
            for p in tri["final_pts"]:
                start_y = p.y() - tri["offset"]
                cur_y = start_y + (p.y() - start_y) * eased
                cur_poly.append(QPointF(p.x(), cur_y))

            br = cur_poly.boundingRect()
            if br.width() <= 0 or br.height() <= 0:
                continue

            triangle_opacity = self.fade_opacity if self.fading else 1.0
            alpha = int(200 * eased * triangle_opacity)
            c1 = QColor.fromHsv(tri["hue"] % 360, 200, 255, alpha)
            c2 = QColor.fromHsv((tri["hue"] + 45) % 360, 200, 235, max(40, int(alpha * 0.8)))

            gradient = QLinearGradient(br.topLeft(), br.bottomRight())
            gradient.setColorAt(0.0, c1)
            gradient.setColorAt(1.0, c2)
            painter.setBrush(QBrush(gradient))
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(cur_poly)

        # Draw text frames with fade
        if self.frames:
            progress = self.frame_progress / self.frame_duration
            current_pix = self.frames[self.current_frame]
            next_pix = self.frames[self.next_frame] if self.next_frame < len(self.frames) else current_pix
            shift_x = -50  # move slightly left

            x1 = (self.width() - current_pix.width()) // 2 + shift_x
            y1 = (self.height() - current_pix.height()) // 2
            x2 = (self.width() - next_pix.width()) // 2 + shift_x
            y2 = (self.height() - next_pix.height()) // 2

            painter.setOpacity((1.0 - progress) * (self.fade_opacity if self.fading else 1.0))
            painter.drawPixmap(x1, y1, current_pix)
            painter.setOpacity(progress * (self.fade_opacity if self.fading else 1.0))
            painter.drawPixmap(x2, y2, next_pix)
            painter.setOpacity(1.0)

        painter.end()
