import requests, re, os
import subprocess
import time
import pyperclip
import json
import sys
import time
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QEasingCurve, QMetaObject
from PySide6.QtWidgets import QFileDialog, QMessageBox, QSlider, QLabel, QHBoxLayout
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Thread
from concurrent.futures import ThreadPoolExecutor, as_completed
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib import cm
from splash import AnimatedMeshSplash
import numpy as np


total_threads = os.cpu_count()

APP_TITLE = "Ultra Modern"


# ---------------------- Utility widgets ----------------------
class HLine(QtWidgets.QFrame):
    def __init__(self):
        super().__init__()
        self.setFrameShape(QtWidgets.QFrame.HLine)
        self.setFrameShadow(QtWidgets.QFrame.Sunken)
        self.setObjectName("HLine")

class Spacer(QtWidgets.QWidget):
    def __init__(self, h=8):
        super().__init__()
        self.setFixedHeight(h)

class IconButton(QtWidgets.QPushButton):
    def __init__(self, text="", checkable=False, tooltip=None):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setCheckable(checkable)
        if tooltip:
            self.setToolTip(tooltip)
        self.setObjectName("IconButton")

class NavButton(QtWidgets.QPushButton):
    def __init__(self, icon_char: str, label: str):
        super().__init__(f"  {icon_char}  {label}")
        self.icon_char = icon_char
        self.label = label
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("NavButton")
        self.setCheckable(True)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.setMinimumHeight(44)

    def set_collapsed(self, collapsed: bool):
        if collapsed:
            self.setText(f"  {self.icon_char}")
        else:
            self.setText(f"  {self.icon_char}  {self.label}")

# ---------------------- Title bar (custom) ----------------------
class TitleBar(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(36)
        self._init_ui()

    def _init_ui(self):
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(12, 4, 8, 4)
        layout.setSpacing(8)

        self.app_icon = QtWidgets.QLabel("✨")
        self.app_icon.setFixedSize(22, 22)
        self.app_icon.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.app_icon)

        self.title = QtWidgets.QLabel(APP_TITLE)
        self.title.setObjectName("WindowTitle")
        layout.addWidget(self.title)
        layout.addStretch(1)

        self.min_btn = IconButton("—", tooltip="Minimize")
        self.max_btn = IconButton("▢", tooltip="Maximize")
        self.close_btn = IconButton("×", tooltip="Close")
        self.min_btn.setFixedSize(34, 26)
        self.max_btn.setFixedSize(34, 26)
        self.close_btn.setFixedSize(34, 26)

        layout.addWidget(self.min_btn)
        layout.addWidget(self.max_btn)
        layout.addWidget(self.close_btn)

    def mousePressEvent(self, e: QtGui.QMouseEvent):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint()
            e.accept()
        else:
            super().mousePressEvent(e)

    def mouseMoveEvent(self, e: QtGui.QMouseEvent):
        if e.buttons() & Qt.LeftButton:
            if hasattr(self, "_drag_pos"):
                delta = e.globalPosition().toPoint() - self._drag_pos
                self.window().move(self.window().pos() + delta)
                self._drag_pos = e.globalPosition().toPoint()
                e.accept()
        else:
            super().mouseMoveEvent(e)


class GradientInput(QtWidgets.QTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("Enter Pinterest URLs here…")
        self.setStyleSheet("""
            QTextEdit {
                color: #e5e7eb;
                border-radius: 12px;
                padding: 8px;
                font-size: 14px;
            }
        """)

        # Animation variables
        self._gradient_offset = 0
        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self.update_gradient)
        self._timer.start(10)  # update every 50ms (~20fps)

    def update_gradient(self):
        self._gradient_offset = (self._gradient_offset + 2) % (self.width() * 2)
        self.viewport().update()  # triggers paintEvent

    def paintEvent(self, event):
        painter = QtGui.QPainter(self.viewport())
        painter.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)

        grad = QtGui.QLinearGradient(-self.width() + self._gradient_offset, 0,
                                     self._gradient_offset, self.height())
        grad.setColorAt(0.0, QtGui.QColor("#9b87f5"))
        grad.setColorAt(0.5, QtGui.QColor("#22d3ee"))
        grad.setColorAt(1.0, QtGui.QColor("#a855f7"))

        painter.fillRect(self.rect(), grad)
        super().paintEvent(event)


class CircularProgress(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._progress = 0
        self._thickness = 16
        self.setFixedSize(100, 100)  # double the size
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)

        # Gradient animation
        self._gradient_offset = 0
        self._angle = 0

        # Timer for rotation & gradient
        self._timer = QtCore.QTimer()
        self._timer.timeout.connect(self._update_animation)
        self._timer.start(20)

    def setProgress(self, value):
        self._progress = max(0, min(100, value))
        self.update()

    def _update_animation(self):
        self._angle = (self._angle + 3) % 360
        self._gradient_offset = (self._gradient_offset + 2) % (self.width() * 2)
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        rect = self.rect().adjusted(self._thickness / 2, self._thickness / 2,
                                    -self._thickness / 2, -self._thickness / 2)

        # --- Glow layers ---
        for glow_thickness, alpha in [(24, 40), (32, 20), (40, 10)]:
            glow_pen = QtGui.QPen(QtGui.QColor(34, 211, 238, alpha))
            glow_pen.setWidth(glow_thickness)
            glow_pen.setCapStyle(QtCore.Qt.RoundCap)
            painter.setPen(glow_pen)
            painter.drawArc(rect, (90 - self._angle) * 16, -int(self._progress / 100 * 360) * 16)

        # --- Gradient arc ---
        grad = QtGui.QConicalGradient(rect.center(), self._angle)
        grad.setColorAt(0.0, QtGui.QColor("#9b87f5"))
        grad.setColorAt(0.25, QtGui.QColor("#22d3ee"))
        grad.setColorAt(0.5, QtGui.QColor("#a855f7"))
        grad.setColorAt(0.75, QtGui.QColor("#22d3ee"))
        grad.setColorAt(1.0, QtGui.QColor("#9b87f5"))

        pen = QtGui.QPen(QtGui.QBrush(grad), self._thickness)
        pen.setCapStyle(QtCore.Qt.RoundCap)
        painter.setPen(pen)
        painter.drawArc(rect, (90 - self._angle) * 16, -int(self._progress / 100 * 360) * 16)

        # --- Center text ---
        font = QtGui.QFont("Arial", 12, QtGui.QFont.Bold)
        painter.setFont(font)
        painter.setPen(QtGui.QColor("#e5e7eb"))
        painter.drawText(rect, QtCore.Qt.AlignCenter, f"{self._progress:.0f}%")


# ---------------------- Main Window ----------------------
class ModernWindow(QtWidgets.QMainWindow):
    SIDEBAR_EXPANDED = 240

    def __init__(self):
        super().__init__()
        self.setObjectName("ModernWindow")
        self.setWindowTitle(APP_TITLE)
        self.setMinimumSize(980, 640)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowSystemMenuHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._app_start_time = time.time()
        self._animations = []

        self.shell = QtWidgets.QWidget()
        self.shell.setObjectName("Shell")
        self.setCentralWidget(self.shell)

        shadow = QtWidgets.QGraphicsDropShadowEffect(self.shell)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 10)
        shadow.setColor(QtGui.QColor(0, 0, 0, 120))
        self.shell.setGraphicsEffect(shadow)

        self._init_ui()
        self._apply_dark_theme()
        self.load_stats()

        # Update dashboard labels
        self.dashboard_labels["Videos Downloaded"].setText(str(self.stats["videos"]))
        self.dashboard_labels["Images Downloaded"].setText(str(self.stats["images"]))
        self.dashboard_labels["Total Downloaded"].setText(f"{self.stats['total_gb']:.3f} GB")
        self.dashboard_labels["Time Spent"].setText(f"{self.stats['time_spent']/3600:.4f} h")

        self._time_timer = QtCore.QTimer(self)
        self._time_timer.timeout.connect(self.update_time_spent)
        self._time_timer.start(1000)

    def _init_ui(self):
        shell_layout = QtWidgets.QVBoxLayout(self.shell)
        shell_layout.setContentsMargins(12, 12, 12, 12)
        shell_layout.setSpacing(0)

        self.chrome = QtWidgets.QFrame()
        self.chrome.setObjectName("Chrome")
        chrome_layout = QtWidgets.QVBoxLayout(self.chrome)
        chrome_layout.setContentsMargins(0, 0, 0, 0)
        chrome_layout.setSpacing(0)
        shell_layout.addWidget(self.chrome)

        self.titlebar = TitleBar(self.chrome)
        chrome_layout.addWidget(self.titlebar)
        self.titlebar.min_btn.clicked.connect(self.showMinimized)
        self.titlebar.max_btn.clicked.connect(self._toggle_max_restore)
        self.titlebar.close_btn.clicked.connect(self.close)

        content = QtWidgets.QWidget()
        content_layout = QtWidgets.QHBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        chrome_layout.addWidget(content, 1)

        # ---------------- Sidebar ----------------
        self.sidebar = QtWidgets.QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(self.SIDEBAR_EXPANDED)
        sb_lay = QtWidgets.QVBoxLayout(self.sidebar)
        sb_lay.setContentsMargins(12, 12, 12, 12)
        sb_lay.setSpacing(10)

        # Header: avatar + search
        header = QtWidgets.QHBoxLayout()
        self.avatar = QtWidgets.QLabel()
        self.avatar.setFixedSize(36, 36)
        self.avatar.setObjectName("Avatar")
        self._paint_avatar()
        self._start_avatar_animation()

        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search…")
        self.search.setObjectName("SearchField")

        header.addWidget(self.avatar)
        header.addWidget(self.search, 1)
        sb_lay.addLayout(header)
        sb_lay.addWidget(HLine())

        # Top buttons: Pinterest & Instagram
        self.btn_pinterest = NavButton("📌", "Pinterest")
        sb_lay.addWidget(self.btn_pinterest)

        self.btn_instagram = NavButton("📸", "Instagram")
        sb_lay.addWidget(self.btn_instagram)

        # Stretch to push other buttons to bottom
        sb_lay.addStretch(1)

        # Bottom buttons
        self.btn_home = NavButton("🏠", "Dashboard")
        self.btn_analytics = NavButton("📊", "Analytics")
        self.btn_settings = NavButton("⚙️", "Settings")
        for b in (self.btn_home, self.btn_analytics, self.btn_settings):
            sb_lay.addWidget(b)

        self.btn_home.clicked.connect(lambda: self._set_page(self.dashboard_index))
        self.btn_analytics.clicked.connect(lambda: self._set_page(self.analytics_index))
        self.btn_settings.clicked.connect(lambda: self._set_page(self.settings_index))

        # Theme toggle button at very bottom
        self.theme_btn = IconButton("🌙  Dark", checkable=True, tooltip="Toggle light/dark theme")
        self.theme_btn.setChecked(True)
        self.theme_btn.clicked.connect(self._toggle_theme)
        sb_lay.addWidget(self.theme_btn)

        # ---------------- Main Stack ----------------
        self.stack = QtWidgets.QStackedWidget()
        self.stack.setObjectName("Stack")

        # Build pages once
        self.dashboard_page = self._build_dashboard()
        self.analytics_page = self._build_analytics()
        self.settings_page = self._build_settings()
        self.pinterest_page = self._build_pinterest()
        self.clean_page = self._build_clean_page()
        self.instagram_page = self._build_instagram_page()

        # Add to stack and store indexes
        self.dashboard_index = self.stack.addWidget(self.dashboard_page)
        self.analytics_index = self.stack.addWidget(self.analytics_page)
        self.settings_index = self.stack.addWidget(self.settings_page)
        self.pinterest_page_index = self.stack.addWidget(self.pinterest_page)
        self.clean_page_index = self.stack.addWidget(self.clean_page)
        self.instagram_page_index = self.stack.addWidget(self.instagram_page)

        self.instagram_clean_page = self._build_instagram_clean_page()
        self.instagram_clean_page_index = self.stack.addWidget(self.instagram_clean_page)

        # Connect top buttons
        self.btn_pinterest.clicked.connect(lambda: self._set_page(self.pinterest_page_index))
        self.btn_instagram.clicked.connect(lambda: self._set_page(self.instagram_page_index))

        # Layout setup
        content_layout.addWidget(self.sidebar)
        main_container = QtWidgets.QWidget()
        main_container.setLayout(QtWidgets.QVBoxLayout())
        main_container.layout().setContentsMargins(16, 16, 16, 16)
        main_container.layout().addWidget(self.stack)
        content_layout.addWidget(main_container, 1)

        self.btn_home.setChecked(True)
        self._set_page(self.dashboard_index, animate=False)
        self._init_resize_grips()


    # ---------------- Avatar animation ----------------
    def _start_avatar_animation(self):
        self._avatar_angle = 0
        self._avatar_timer = QtCore.QTimer(self)
        self._avatar_timer.timeout.connect(self._rotate_avatar)
        self._avatar_timer.start(50)  # 20fps

    def _rotate_avatar(self):
        self._avatar_angle = (self._avatar_angle + 3) % 360
        self._paint_avatar()

    def _paint_avatar(self):
        size = 36
        pm = QtGui.QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QtGui.QPainter(pm)
        p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)
        angle = getattr(self, "_avatar_angle", 0)
        grad = QtGui.QConicalGradient(QtCore.QPointF(size / 2, size / 2), angle)
        grad.setColorAt(0.0, QtGui.QColor("#9b87f5"))
        grad.setColorAt(0.5, QtGui.QColor("#22d3ee"))
        grad.setColorAt(1.0, QtGui.QColor("#a855f7"))
        p.setBrush(QtGui.QBrush(grad))
        p.setPen(Qt.NoPen)
        p.drawEllipse(1, 1, size - 2, size - 2)
        p.end()
        self.avatar.setPixmap(pm)

    def load_stats(self):
        """Load stats from a JSON file if it exists."""
        self.stats_file = os.path.join(os.path.dirname(__file__), "stats.json")
        if os.path.exists(self.stats_file):
            try:
                with open(self.stats_file, "r") as f:
                    self.stats = json.load(f)
            except Exception:
                self.stats = {"videos": 0, "images": 0, "total_gb": 0.0, "time_spent": 0.0}
        else:
            self.stats = {"videos": 0, "images": 0, "total_gb": 0.0, "time_spent": 0.0}

    def save_stats(self):
        """Save current stats to a JSON file."""
        try:
            with open(self.stats_file, "w") as f:
                json.dump(self.stats, f)
        except Exception as e:
            print(f"Failed to save stats: {e}")

    def update_time_spent(self):
        """Update the dashboard with total time spent in hours (4 decimals)."""
        elapsed = time.time() - self._app_start_time
        total_hours = (self.stats["time_spent"] + elapsed) / 3600  # convert seconds to hours
        self.dashboard_labels["Time Spent"].setText(f"{total_hours:.4f} h")

    def closeEvent(self, event):
        """Update total time spent in seconds when closing the app."""
        elapsed = time.time() - self._app_start_time
        self.stats["time_spent"] += elapsed  # still store in seconds
        self.save_stats()
        super().closeEvent(event)

    def update_circular_progress(self, percent):
        """Update circular progress widget for overall download."""
        self.circular_progress.setProgress(percent)
        if percent >= 100:
            self.circular_progress.hide()
        else:
            self.circular_progress.show()

    # ---------------- Resize grips ----------------
    def _init_resize_grips(self):
        self.grips = [QtWidgets.QSizeGrip(self) for _ in range(4)]
        for g in self.grips:
            g.setFixedSize(12, 12)
            g.setStyleSheet("background: transparent;")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        rect = self.rect()
        self.grips[0].move(rect.left(), rect.top())
        self.grips[1].move(rect.right() - 12, rect.top())
        self.grips[2].move(rect.left(), rect.bottom() - 12)
        self.grips[3].move(rect.right() - 12, rect.bottom() - 12)

    def update_threads_label(self):
        """Keep slider purely visual"""
        percent = self.threads_slider.value()
        self.threads_label.setText(f"{percent}% → (visual only)")

        # Dynamically update color based on current theme
        color = "#e5e7eb" if self.theme_btn.isChecked() else "#111827"
        self.label_percent.setStyleSheet(f"color: {color}; font-size: 14px; font-weight: 500;")
        self.threads_label.setStyleSheet(f"color: {color}; font-size: 14px; font-weight: 500;")


    def _build_clean_page(self):
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setSpacing(12)

        # Header: title + description
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Pinterest Video Scraper")
        title.setObjectName("H1")
        header.addWidget(title)
        header.addStretch(1)
        lay.addLayout(header)

        # URL input
        self.clean_url_input = QtWidgets.QLineEdit()
        self.clean_url_input.setPlaceholderText("Enter Pinterest search URL (with filters)…")
        lay.addWidget(self.clean_url_input)

        max_links_layout = QtWidgets.QHBoxLayout()
        max_links_label = QtWidgets.QLabel("Max links (0 = no limit):")
        self.max_links_input = QtWidgets.QLineEdit()
        self.max_links_input.setPlaceholderText("0")
        self.max_links_input.setFixedWidth(80)
        max_links_layout.addWidget(max_links_label)
        max_links_layout.addWidget(self.max_links_input)
        max_links_layout.addStretch(1)
        lay.addLayout(max_links_layout)
        # Output file line
        self.output_file_line = QtWidgets.QLineEdit()
        self.output_file_line.setPlaceholderText("Select output TXT file…")
        self.output_file_line.setReadOnly(True)
        lay.addWidget(self.output_file_line)

        # Buttons row
        btn_layout = QtWidgets.QHBoxLayout()
        self.scan_btn = QtWidgets.QPushButton("Scan")
        self.choose_txt_btn = QtWidgets.QPushButton("Choose output .txt")
        btn_layout.addWidget(self.scan_btn)
        btn_layout.addWidget(self.choose_txt_btn)
        lay.addLayout(btn_layout)

        # Connect buttons
        self.scan_btn.clicked.connect(self.start_scan)
        self.choose_txt_btn.clicked.connect(self.choose_output_file)



        # Log area
        self.clean_log_area = QtWidgets.QTextEdit()
        self.clean_log_area.setReadOnly(True)
        self.clean_log_area.setStyleSheet(
            "background: rgba(0,0,0,6%); color: #e5e7eb; border-radius: 10px; padding: 6px;"
        )
        self.clean_log_area.setMinimumHeight(250)
        lay.addWidget(self.clean_log_area)

        # Optional: spacing at bottom
        lay.addStretch(1)
        return page

    def choose_output_file(self):
        """Open dialog to select output TXT file."""
        path, _ = QFileDialog.getSaveFileName(
            self, "Select Output TXT File", "", "Text Files (*.txt)"
        )
        if path:
            if not path.endswith(".txt"):
                path += ".txt"
            self.output_file_line.setText(path)
            self.clean_log_area.append(f"📁 Output file set to: {path}")
            


    def start_scan(self):
        url = self.clean_url_input.text().strip()
        output_file = self.output_file_line.text().strip()
        if not url or not output_file:
            QMessageBox.critical(self, "Error", "Please enter a URL and select an output TXT file.")
            return

        # Run scraping in a separate thread to avoid freezing UI
        Thread(target=self._scrape_pinterest_videos, args=(url, output_file), daemon=True).start()

    def load_pinterest_cookies(self, driver, path="cookies.json"):
        """Load Pinterest cookies into the browser."""
        import os, json

        if not os.path.exists(path):
            self.clean_log_area.append(f"⚠️ Cookies file not found: {path}")
            return False

        try:
            with open(path, "r", encoding="utf-8") as f:
                cookies = json.load(f)

            for cookie in cookies:
                clean_cookie = {
                    "name": cookie.get("name"),
                    "value": cookie.get("value"),
                    "domain": cookie.get("domain", ".pinterest.com"),
                    "path": cookie.get("path", "/"),
                    "secure": cookie.get("secure", True),
                    "httpOnly": cookie.get("httpOnly", False),
                }
                if "expiry" in cookie:
                    try:
                        clean_cookie["expiry"] = int(cookie["expiry"])
                    except Exception:
                        clean_cookie.pop("expiry", None)
                try:
                    driver.add_cookie(clean_cookie)
                except Exception:
                    pass
            return True
        except Exception as e:
            self.clean_log_area.append(f"❌ Failed to load cookies: {e}")
            return False

    def _scrape_pinterest_videos(self, url, output_file):
        """Scrape Pinterest video URLs using Selenium with cookies and human-like scrolling, respecting max links input."""
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.common.by import By
        from selenium.webdriver.chrome.options import Options
        import time, random, json

        self.clean_log_area.append(f"🔗 Starting scan: {url}")
        QtWidgets.QApplication.processEvents()

        # Read max links from input (default 0 = no limit)
        try:
            max_links_text = self.max_links_input.text().strip()
            max_links = int(max_links_text) if max_links_text else 0
        except:
            max_links = 0

        chrome_options = Options()
        chrome_options.add_argument("--start-maximized")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-logging"])

        driver = webdriver.Chrome(service=Service("chromedriver.exe"), options=chrome_options)

        try:
            # Step 1: open Pinterest login/home page
            driver.get("https://www.pinterest.com/")
            time.sleep(5)  # allow page to fully load

            # Step 2: load cookies
            if self.load_pinterest_cookies(driver):
                driver.refresh()
                self.clean_log_area.append("✅ Logged in using cookies")
            else:
                self.clean_log_area.append("⚠️ Proceeding without cookies, may require manual login")
            QtWidgets.QApplication.processEvents()

            # Step 3: navigate to the target URL
            driver.get(url)
            time.sleep(5)

            scraped_urls = set()
            scroll_pause_range = (0.5, 1.2)  # random pause between scrolls
            scroll_step = 400  # pixels per scroll
            no_new_count = 0
            max_no_new = 5  # stop if no new links found in 5 consecutive scrolls

            while True:
                # Scroll a small step (simulate human scrolling)
                driver.execute_script(f"window.scrollBy(0, {scroll_step});")
                time.sleep(random.uniform(*scroll_pause_range))

                # Re-find all video links after the scroll to avoid stale elements
                try:
                    videos = driver.find_elements(By.XPATH, "//a[contains(@href,'/pin/')]")
                except:
                    videos = []

                new_links_before = len(scraped_urls)
                for v in videos:
                    try:
                        link = v.get_attribute("href")
                        if link and link not in scraped_urls:
                            scraped_urls.add(link)
                            self.clean_log_area.append(f"🔹 Found: {link}")
                            QtWidgets.QApplication.processEvents()
                    except:
                        continue  # skip any element that became stale

                    # Stop if we reached max links
                    if max_links > 0 and len(scraped_urls) >= max_links:
                        self.clean_log_area.append(f"⚠️ Reached max links limit: {max_links}")
                        break

                # Stop if we reached max links
                if max_links > 0 and len(scraped_urls) >= max_links:
                    break

                # Check if new links were found
                if len(scraped_urls) == new_links_before:
                    no_new_count += 1
                else:
                    no_new_count = 0

                # Stop if no new links for several scrolls
                if no_new_count >= max_no_new:
                    self.clean_log_area.append("⚠️ No new links found in last scrolls, stopping.")
                    break

            # Step 4: save results
            with open(output_file, "w", encoding="utf-8") as f:
                for u in scraped_urls:
                    f.write(u + "\n")

            self.clean_log_area.append(f"✅ Scraping finished. {len(scraped_urls)} links saved to {output_file}")
            QtWidgets.QApplication.processEvents()

        except Exception as e:
            self.clean_log_area.append(f"❌ Error during scraping: {e}")
            QtWidgets.QApplication.processEvents()
        finally:
            driver.quit()


    def _open_clean_page(self):
        self.stack.setCurrentIndex(self.clean_page_index)

    def import_from_txt(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select TXT File", "", "Text Files (*.txt)")
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    urls = [line.strip() for line in f if line.strip()]
                if urls:
                    current = self.pinterest_urls.toPlainText()
                    if current:
                        current += "\n"
                    self.pinterest_urls.setPlainText(current + "\n".join(urls))
                    self.log_area.append(f"📥 Imported {len(urls)} URLs from {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to read file: {e}")

    def toggle_clipboard_monitor(self, checked):
        import pyperclip
        if checked:
            self.log_area.append("📋 Clipboard monitoring started")
            self._clipboard_timer = QtCore.QTimer()
            self._clipboard_timer.timeout.connect(self._check_clipboard)
            self._last_clipboard = ""
            self._clipboard_timer.start(1000)  # check every 1 second
        else:
            self.log_area.append("📋 Clipboard monitoring stopped")
            if hasattr(self, "_clipboard_timer"):
                self._clipboard_timer.stop()
                del self._clipboard_timer

    def _check_clipboard(self):
        import pyperclip
        text = pyperclip.paste().strip()
        if text and text != getattr(self, "_last_clipboard", ""):
            # Append new URL to text area
            current = self.pinterest_urls.toPlainText()
            if current:
                current += "\n"
            self.pinterest_urls.setPlainText(current + text)
            self._last_clipboard = text
            self.log_area.append(f"📥 Added from clipboard: {text}")



    # ---------------- Page Builders ----------------
    def _build_dashboard(self):
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setSpacing(12)

        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Dashboard")
        title.setObjectName("H1")
        header.addWidget(title)
        header.addStretch(1)
        badge = QtWidgets.QLabel("NEW")
        badge.setObjectName("Badge")
        header.addWidget(badge)
        lay.addLayout(header)

        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(12)

        # Store labels for dynamic updates
        self.dashboard_labels = {}

        titles = ["Videos Downloaded", "Images Downloaded", "Total Downloaded", "Time Spent"]
        for i, title_text in enumerate(titles):
            card, label = self._stat_card(title_text, "0")
            grid.addWidget(card, i // 2, i % 2)
            self.dashboard_labels[title_text] = label  # store label by title

        lay.addLayout(grid)
        lay.addStretch(1)
        return page


    def _build_instagram_page(self):
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setSpacing(12)

        # Header
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Instagram Downloader")
        title.setObjectName("H1")
        header.addWidget(title)

        header.addStretch(1)



        # Buttons next to header
        load_clipboard_btn = QtWidgets.QPushButton("Clipboard")
        load_clipboard_btn.setCheckable(True)#
        load_clipboard_btn.toggled.connect(self._toggle_clipboard_monitor)
        self.instagram_clipboard_timer = QtCore.QTimer(self)
        self.instagram_clipboard_timer.timeout.connect(self.check_clipboard)

        load_txt_btn = QtWidgets.QPushButton(".TXT")
        load_txt_btn.clicked.connect(self._load_instagram_from_txt)
        scan_btn = QtWidgets.QPushButton("Scan")
        scan_btn.clicked.connect(lambda: self._set_page(self.instagram_clean_page_index))
        header.addWidget(load_clipboard_btn)
        header.addWidget(load_txt_btn)
        header.addWidget(scan_btn)

    
        lay.addLayout(header)

        # URL input (GradientInput like Pinterest)
        self.instagram_urls = GradientInput()
        self.instagram_urls.setPlaceholderText("Enter Instagram post URLs, one per line…")
        lay.addWidget(self.instagram_urls)

        # Output folder row
        folder_layout = QtWidgets.QHBoxLayout()
        self.instagram_folder_line = QtWidgets.QLineEdit()
        self.instagram_folder_line.setPlaceholderText("Choose output folder…")
        folder_btn = QtWidgets.QPushButton("Browse")
        folder_btn.clicked.connect(self._browse_instagram_folder)
        folder_layout.addWidget(self.instagram_folder_line, 1)
        folder_layout.addWidget(folder_btn)
        lay.addLayout(folder_layout)

        # Download button
        download_btn = QtWidgets.QPushButton("Download Posts")
        download_btn.clicked.connect(self.start_instagram_download)
        lay.addWidget(download_btn)

        # Log area
        self.instagram_log_area = QtWidgets.QTextEdit()
        self.instagram_log_area.setReadOnly(True)
        self.instagram_log_area.setStyleSheet(
            "background: rgba(0,0,0,6%); color: #e5e7eb; border-radius: 10px; padding: 6px;"
        )
        self.instagram_log_area.setMinimumHeight(250)
        lay.addWidget(self.instagram_log_area)

        lay.addStretch(1)
        return page


    def _build_instagram_clean_page(self):
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setSpacing(12)

        # Header / Title
        title = QtWidgets.QLabel("Instagram Scanner")
        title.setObjectName("H1")
        lay.addWidget(title)

        # URL input for Instagram
        self.instagram_clean_url_input = QtWidgets.QLineEdit()
        self.instagram_clean_url_input.setPlaceholderText("Enter Instagram profile URL…")
        lay.addWidget(self.instagram_clean_url_input)

        # Output folder row
        folder_layout = QtWidgets.QHBoxLayout()
        self.instagram_clean_folder_line = QtWidgets.QLineEdit()
        self.instagram_clean_folder_line.setPlaceholderText("Choose output folder…")
        folder_btn = QtWidgets.QPushButton("Browse")
        folder_btn.clicked.connect(self._browse_instagram_clean_folder)
        folder_layout.addWidget(self.instagram_clean_folder_line, 1)
        folder_layout.addWidget(folder_btn)
        lay.addLayout(folder_layout)

        # Start Scan button
        start_btn = QtWidgets.QPushButton("Start Scan")
        start_btn.clicked.connect(self._start_instagram_scan)
        lay.addWidget(start_btn)

        # Log area
        self.instagram_clean_log_area = QtWidgets.QTextEdit()
        self.instagram_clean_log_area.setReadOnly(True)
        self.instagram_clean_log_area.setStyleSheet(
            "background: rgba(0,0,0,6%); color: #e5e7eb; border-radius: 10px; padding: 6px;"
        )
        self.instagram_clean_log_area.setMinimumHeight(250)
        lay.addWidget(self.instagram_clean_log_area)

        lay.addStretch(1)
        return page


    def _browse_instagram_clean_folder(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if folder:
            self.instagram_clean_folder_line.setText(folder)


    def _start_instagram_scan(self):
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        import json
        import os
        import time

        profile_url = self.instagram_clean_url_input.text().strip()
        output_folder = self.instagram_clean_folder_line.text().strip()
        cookies_file = "cookies1.json"
        chromedriver_path = "chromedriver.exe"

        if not profile_url:
            QtWidgets.QMessageBox.warning(self, "Error", "Please enter an Instagram profile URL")
            return
        if not output_folder:
            QtWidgets.QMessageBox.warning(self, "Error", "Please select an output folder")
            return
        if not os.path.exists(cookies_file):
            QtWidgets.QMessageBox.warning(self, "Error", f"Cookies file '{cookies_file}' not found")
            return
        if not os.path.exists(chromedriver_path):
            QtWidgets.QMessageBox.warning(self, "Error", f"Chromedriver '{chromedriver_path}' not found")
            return

        self.instagram_clean_log_area.append(f"🔗 Starting scan for: {profile_url}")
        QtWidgets.QApplication.processEvents()

        try:
            options = webdriver.ChromeOptions()
            options.add_argument("--start-maximized")
            options.add_argument("--disable-blink-features=AutomationControlled")
            driver = webdriver.Chrome(service=Service(chromedriver_path), options=options)

            # Open Instagram home to set cookies
            driver.get("https://www.instagram.com/")
            WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "body")))

            # Load cookies
            with open(cookies_file, "r", encoding="utf-8") as f:
                cookies = json.load(f)
            for cookie in cookies:
                try:
                    clean_cookie = {
                        "name": cookie.get("name"),
                        "value": cookie.get("value"),
                        "domain": cookie.get("domain", ".instagram.com"),
                        "path": cookie.get("path", "/"),
                        "secure": cookie.get("secure", True),
                        "httpOnly": cookie.get("httpOnly", False),
                    }
                    if "expiry" in cookie:
                        clean_cookie["expiry"] = int(cookie["expiry"])
                    driver.add_cookie(clean_cookie)
                except Exception:
                    continue

            driver.refresh()
            time.sleep(5)

            if "login" in driver.current_url.lower():
                QtWidgets.QMessageBox.critical(self, "Error", "Login failed. Cookies might be invalid or expired.")
                driver.quit()
                return

            self.instagram_clean_log_area.append("✅ Logged in using cookies")
            QtWidgets.QApplication.processEvents()

            # Prepare pages to scan (main + reels)
            pages_to_scan = [profile_url]
            if not profile_url.endswith("/reels/"):
                reels_url = profile_url.rstrip("/") + "/reels/"
                pages_to_scan.append(reels_url)

            links_found = set()

            # Scrape each page
            for url in pages_to_scan:
                driver.get(url)
                WebDriverWait(driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
                time.sleep(2)

                self.instagram_clean_log_area.append(f"🔄 Scrolling and collecting links from: {url}")
                QtWidgets.QApplication.processEvents()

                last_count = 0
                retries = 0
                max_retries = 3  # stop after 3 consecutive scrolls with no new links
                final_wait = 5   # wait 5 seconds at the end to ensure no new links appear

                while True:
                    driver.execute_script("window.scrollBy(0, 1200);")  # scroll down
                    time.sleep(1.5)  # wait for new posts/reels to load

                    # collect links
                    links = driver.find_elements(By.XPATH, "//a[contains(@href, '/p/') or contains(@href, '/reel/')]")
                    for link in links:
                        href = link.get_attribute("href")
                        if href:
                            links_found.add(href)

                    # check if new links were found
                    if len(links_found) == last_count:
                        retries += 1
                        if retries >= max_retries:
                            # No new links for several scrolls, wait final seconds just to be sure
                            time.sleep(final_wait)
                            links = driver.find_elements(By.XPATH, "//a[contains(@href, '/p/') or contains(@href, '/reel/')]")
                            for link in links:
                                href = link.get_attribute("href")
                                if href:
                                    links_found.add(href)
                            break  # stop scrolling
                    else:
                        retries = 0  # reset if new links are found

                    last_count = len(links_found)

            # Save to txt
            os.makedirs(output_folder, exist_ok=True)
            filename = os.path.join(output_folder, "instagram_links.txt")
            with open(filename, "w", encoding="utf-8") as f:
                for l in sorted(links_found):
                    f.write(l + "\n")

            self.instagram_clean_log_area.append(f"✅ Saved {len(links_found)} links to: {filename}")
            QtWidgets.QApplication.processEvents()

        except Exception as e:
            self.instagram_clean_log_area.append(f"❌ Error: {e}")
            QtWidgets.QApplication.processEvents()
        finally:
            try:
                driver.quit()
            except Exception:
                pass





    def _toggle_clipboard_monitor(self, checked):
        """Start or stop clipboard monitoring for Instagram URLs."""
        if checked:
            self.instagram_log_area.append("📋 Clipboard monitoring: ON")
            self.instagram_clipboard_timer.start(1000)  # check every 1 second
        else:
            self.instagram_log_area.append("📋 Clipboard monitoring: OFF")
            self.instagram_clipboard_timer.stop()
        QtWidgets.QApplication.processEvents()

    def check_clipboard(self):
        """Check clipboard for new Instagram URLs and append to input."""
        import pyperclip
        text = pyperclip.paste().strip()
        if text and text != getattr(self, "_last_clipboard_text", ""):
            self._last_clipboard_text = text
            current = self.instagram_urls.toPlainText()
            if current:
                current += "\n"
            self.instagram_urls.setPlainText(current + text)
            self.instagram_log_area.append(f"📥 Added from clipboard: {text}")
            QtWidgets.QApplication.processEvents()

    def _load_instagram_from_txt(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Select TXT File", "", "Text Files (*.txt)"
        )
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    urls = [line.strip() for line in f if line.strip()]
                if urls:
                    current = self.instagram_urls.toPlainText()
                    if current:
                        current += "\n"
                    self.instagram_urls.setPlainText(current + "\n".join(urls))
                    self.instagram_log_area.append(
                        f"📥 Imported {len(urls)} URLs from {os.path.basename(path)}"
                    )
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", f"Failed to read file: {e}")


    def _browse_instagram_folder(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if folder:
            self.instagram_folder_line.setText(folder)


    def _download_instagram_posts(self):
        urls_text = self.instagram_url_input.toPlainText().strip()
        output_folder = self.instagram_output_var.text().strip()

        if not urls_text:
            QtWidgets.QMessageBox.warning(self, "Error", "Please enter at least one Instagram post URL")
            return
        if not output_folder:
            QtWidgets.QMessageBox.warning(self, "Error", "Please select an output folder")
            return

        urls = [line.strip() for line in urls_text.splitlines() if line.strip()]

        # Run the download in a thread to avoid freezing the GUI
        thread = threading.Thread(
            target=self._download_instagram_posts_thread,
            args=(urls, output_folder, "cookies.txt", "cookies1.json"),
            daemon=True
        )
        thread.start()

    def start_instagram_download(self):
        urls_text = self.instagram_urls.toPlainText().strip()
        output_folder = self.instagram_folder_line.text().strip()
        cookies_txt_file = "cookies.txt"
        cookies_json_file = "cookies1.json"

        if not urls_text:
            QMessageBox.critical(self, "Error", "Please enter at least one Instagram post URL")
            return
        if not output_folder:
            QMessageBox.critical(self, "Error", "Please select an output folder")
            return
        if not os.path.exists(cookies_txt_file):
            QMessageBox.critical(self, "Error", f"Cookies file '{cookies_txt_file}' not found")
            return
        if not os.path.exists(cookies_json_file):
            QMessageBox.critical(self, "Error", f"JSON cookies file '{cookies_json_file}' not found")
            return

        # Ensure folders exist
        os.makedirs(os.path.join(output_folder, "Images"), exist_ok=True)
        os.makedirs(os.path.join(output_folder, "Videos"), exist_ok=True)

        urls = [line.strip() for line in urls_text.splitlines() if line.strip()]

        Thread(
            target=self._download_instagram_posts_thread,
            args=(urls, output_folder, cookies_txt_file, cookies_json_file),
            daemon=True
        ).start()

    def is_video_post(self, url):
        import instaloader
        try:
            loader = instaloader.Instaloader(download_comments=False)
            shortcode = url.rstrip("/").split("/")[-1]
            post = instaloader.Post.from_shortcode(loader.context, shortcode)
            return post.is_video
        except Exception:
            return None  # fallback if unable to detect

    def _download_instagram_posts_thread(self, urls, output_folder, cookies_txt_file, cookies_json_file):
        import subprocess
        import os
        import instaloader
        import json
        import http.cookiejar
        from concurrent.futures import ThreadPoolExecutor

        success_count, fail_count = 0, 0

        videos_folder = os.path.join(output_folder, "Videos")
        images_folder = os.path.join(output_folder, "Images")
        os.makedirs(videos_folder, exist_ok=True)
        os.makedirs(images_folder, exist_ok=True)

        # --- Load cookies ---
        try:
            with open(cookies_json_file, "r", encoding="utf-8") as f:
                cookies = json.load(f)
            jar = http.cookiejar.CookieJar()
            for cookie in cookies:
                c = http.cookiejar.Cookie(
                    version=0,
                    name=cookie.get("name"),
                    value=cookie.get("value"),
                    port=None,
                    port_specified=False,
                    domain=cookie.get("domain"),
                    domain_specified=True,
                    domain_initial_dot=cookie.get("domain", "").startswith("."),
                    path=cookie.get("path"),
                    path_specified=True,
                    secure=cookie.get("secure", False),
                    expires=cookie.get("expirationDate", None),
                    discard=False,
                    comment=None,
                    comment_url=None,
                    rest={},
                    rfc2109=False,
                )
                jar.set_cookie(c)
        except Exception as e:
            self.instagram_log_area.append(f"❌ Failed to load JSON cookies: {e}")
            return

        # --- Initialize Instaloader with User-Agent ---
        loader = instaloader.Instaloader(
            download_comments=False,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/116.0.0.0 Safari/537.36"
        )
        loader.context._session.cookies = jar

        def download_single(url):
            nonlocal success_count, fail_count
            try:
                self.instagram_log_area.append(f"📥 Processing: {url}")
                QtWidgets.QApplication.processEvents()

                shortcode = url.rstrip("/").split("/")[-1]
                post = instaloader.Post.from_shortcode(loader.context, shortcode)

                if post.is_video:
                    video_cmd = [
                        "yt-dlp",
                        "--cookies", cookies_txt_file,
                        "--add-header", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                                        "Chrome/116.0.0.0 Safari/537.36",
                        "-f", "bestvideo+bestaudio/best",
                        "--concurrent-fragments", "4",
                        "-o", os.path.join(videos_folder, "%(id)s.%(ext)s"),
                        "--merge-output-format", "mp4",
                        "--postprocessor-args", "-c:v copy -c:a aac -b:a 320k",
                        "--ignore-errors",
                        url
                    ]
                    subprocess.run(video_cmd, check=False)
                    self.instagram_log_area.append(f"✅ Video downloaded: {url}")

                else:
                    loader_with_target = instaloader.Instaloader(
                        download_comments=False,
                        dirname_pattern=images_folder,
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                                   "Chrome/116.0.0.0 Safari/537.36"
                    )
                    loader_with_target.context._session.cookies = loader.context._session.cookies

                    nodes = list(post.get_sidecar_nodes())
                    if nodes:  # carousel
                        for idx, node in enumerate(nodes, start=1):
                            if node.is_video:
                                video_file = os.path.join(videos_folder, f"{post.shortcode}_{idx}.mp4")
                                yt_cmd = [
                                    "yt-dlp",
                                    "--cookies", cookies_txt_file,
                                    "--add-header", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                                                    "Chrome/116.0.0.0 Safari/537.36",
                                    "-o", video_file,
                                    "--merge-output-format", "mp4",
                                    node.video_url
                                ]
                                subprocess.run(yt_cmd, check=False)
                            else:
                                img_file = os.path.join(images_folder, f"{post.shortcode}_{idx}.jpg")
                                loader_with_target.download_pic(img_file, node.display_url, post.date_utc)
                    else:  # single image
                        img_file = os.path.join(images_folder, f"{post.shortcode}.jpg")
                        loader_with_target.download_pic(img_file, post.url, post.date_utc)

                    self.instagram_log_area.append(f"✅ Image(s) downloaded: {url}")

                success_count += 1
            except Exception as e:
                fail_count += 1
                self.instagram_log_area.append(f"❌ Failed: {url} ({e})")
            QtWidgets.QApplication.processEvents()

        # --- Run all posts with 3 threads ---
        with ThreadPoolExecutor(max_workers=3) as executor:
            executor.map(download_single, urls)

        self.instagram_log_area.append(
            f"📥 Download Complete. Success: {success_count}, Failed: {fail_count}\n"
            f"Videos: {videos_folder}\nImages: {images_folder}"
        )







        





    def _build_analytics(self):
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setSpacing(12)

        title = QtWidgets.QLabel("Analytics")
        title.setObjectName("H1")
        lay.addWidget(title)

        # --- 3D Surface Figure ---
        self.figure = Figure(figsize=(6,4), dpi=100, facecolor='#0f1116')
        self.canvas = FigureCanvas(self.figure)
        lay.addWidget(self.canvas, 1)

        ax = self.figure.add_subplot(111, projection='3d', facecolor='#0f1116')

        # Example axes
        hours = np.array([0, 4, 8, 12, 16, 20, 23.99])
        days = np.arange(1, 6)
        X, Y = np.meshgrid(hours, days)
        Z = np.random.randint(0, 20, size=X.shape)

        # --- Custom gradient like Pinterest input ---
        from matplotlib.colors import LinearSegmentedColormap
        custom_cmap = LinearSegmentedColormap.from_list(
            "pinterest_grad", ["#9b87f5", "#22d3ee", "#a855f7"]
        )

        # --- Modern smooth surface ---
        surf = ax.plot_surface(
            X, Y, Z,
            cmap=custom_cmap,
            edgecolor='none',   # no hard edges
            linewidth=0,
            alpha=0.95,         # slightly transparent for soft glow
            antialiased=True,
            shade=True          # smooth lighting/shading
        )

        # --- Modern style tweaks ---
        ax.set_facecolor('#0f1116')
        ax.grid(False)

        # Hide panes
        ax.xaxis.pane.set_facecolor('#0f1116')
        ax.yaxis.pane.set_facecolor('#0f1116')
        ax.zaxis.pane.set_facecolor('#0f1116')

        # Axis ticks and labels
        ax.set_xticks(hours)
        ax.set_yticks(days)
        ax.set_xlabel('Hours', labelpad=10, color='#cbd5e1', fontsize=10)
        ax.set_ylabel('Days', labelpad=10, color='#cbd5e1', fontsize=10)
        ax.set_zlabel('Videos', labelpad=10, color='#cbd5e1', fontsize=10)
        ax.tick_params(axis='x', colors='#94a3b8', labelsize=8)
        ax.tick_params(axis='y', colors='#94a3b8', labelsize=8)
        ax.tick_params(axis='z', colors='#94a3b8', labelsize=8)

        # --- Colorbar ---
        cbar = self.figure.colorbar(surf, ax=ax, shrink=0.6, aspect=10)
        cbar.ax.yaxis.set_tick_params(color='#94a3b8', labelcolor='#94a3b8')
        for spine in cbar.ax.spines.values():
            spine.set_edgecolor('#0f1116')

        # --- Remove grid lines for modern minimal look ---
        ax.xaxis._axinfo['grid'].update(color = (0,0,0,0))
        ax.yaxis._axinfo['grid'].update(color = (0,0,0,0))
        ax.zaxis._axinfo['grid'].update(color = (0,0,0,0))

        return page
    def _build_settings(self):
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        title = QtWidgets.QLabel("Settings")
        title.setObjectName("H1")
        lay.addWidget(title)

        # CPU slider (visual only)
        threads_layout = QtWidgets.QHBoxLayout()
        self.label_percent = QtWidgets.QLabel("CPU Usage %:")
        self.label_percent.setObjectName("LabelPercent")
        threads_layout.addWidget(self.label_percent)

        self.threads_slider = QtWidgets.QSlider(Qt.Horizontal)
        self.threads_slider.setMinimum(1)
        self.threads_slider.setMaximum(100)
        self.threads_slider.setValue(50)
        self.threads_slider.valueChanged.connect(self.update_threads_label)
        threads_layout.addWidget(self.threads_slider)

        self.threads_label = QtWidgets.QLabel()
        self.threads_label.setObjectName("ThreadsLabel")
        threads_layout.addWidget(self.threads_label)

        lay.addLayout(threads_layout)
        self.update_threads_label()
        lay.addStretch(1)
        return page

    def _build_pinterest(self):
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setSpacing(12)

        # Header: title + clipboard & import buttons
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Pinterest Downloader")
        title.setObjectName("H1")
        header.addWidget(title)
        header.addStretch(1)

        # Clipboard button
        paste_btn = QtWidgets.QPushButton("Clipboard")
        paste_btn.setCheckable(True)
        paste_btn.toggled.connect(self.toggle_clipboard_monitor)
        header.addWidget(paste_btn)

        # Import TXT button
        import_btn = QtWidgets.QPushButton(".TXT")
        import_btn.clicked.connect(self.import_from_txt)
        header.addWidget(import_btn)

        lay.addLayout(header)


        clean_btn = QtWidgets.QPushButton("Scan")
        clean_btn.clicked.connect(lambda: self._open_clean_page())
        header.addWidget(clean_btn)

        # URL input
        self.pinterest_urls = GradientInput()
        self.pinterest_urls.setPlaceholderText("Enter Pinterest URLs, one per line…")
        lay.addWidget(self.pinterest_urls)

        # Output folder row
        folder_layout = QtWidgets.QHBoxLayout()
        self.folder_line = QtWidgets.QLineEdit()
        self.folder_line.setPlaceholderText("Choose output folder…")
        folder_btn = QtWidgets.QPushButton("Browse")
        folder_btn.clicked.connect(self.choose_folder)
        folder_layout.addWidget(self.folder_line, 1)
        folder_layout.addWidget(folder_btn)
        lay.addLayout(folder_layout)

        # Match width of Clipboard & Import buttons to folder button
        paste_btn.setFixedWidth(folder_btn.sizeHint().width())
        import_btn.setFixedWidth(folder_btn.sizeHint().width())
        clean_btn.setFixedWidth(folder_btn.sizeHint().width())

        # Download button
        download_btn = QtWidgets.QPushButton("Download Videos")
        download_btn.clicked.connect(self.start_download)
        lay.addWidget(download_btn)

        # Log area
        self.log_container = QtWidgets.QFrame()
        self.log_layout = QtWidgets.QVBoxLayout(self.log_container)
        self.log_layout.setContentsMargins(0, 0, 0, 0)

        # QTextEdit inside container
        self.log_area = QtWidgets.QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setStyleSheet(
                "background: rgba(0,0,0,6%); color: #e5e7eb; border-radius: 10px; padding: 6px;"
        )
        self.log_area.setMinimumHeight(250)
        self.log_layout.addWidget(self.log_area)

        # Circular progress overlay
        self.circular_progress = CircularProgress(self.log_container)
        size = 50
        margin = 10
        self.circular_progress.setGeometry(
                self.log_area.width() - size - margin,
                margin,
                size,
                size
        )
        self.circular_progress.hide()

        # Add container to main layout
        lay.addWidget(self.log_container)

        lay.addStretch(1)
        return page
    # ---------------- Download & Convert ----------------
    def get_pinterest_video_url(self, pin_url):
        headers = {"User-Agent": "Mozilla/5.0"}
        try:
            response = requests.get(pin_url, headers=headers, timeout=10)
            if response.status_code != 200:
                return None
            video_links = re.findall(r'https://v1\.pinimg\.com/videos[^"]+\.mp4', response.text)
            return video_links[0] if video_links else None
        except Exception:
            return None

    def get_video_codec(self, filepath, retries=2):
        """Return the codec of the first video stream, with retries if ffprobe fails."""
        for attempt in range(retries):
            try:
                result = subprocess.run(
                    [
                        "ffprobe", "-v", "error",
                        "-select_streams", "v:0",
                        "-show_entries", "stream=codec_name",
                        "-of", "default=noprint_wrappers=1:nokey=1",
                        filepath
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=True
                )
                codec = result.stdout.strip().lower()
                if codec:
                    return codec
            except Exception as e:
                self.log_area.append(f"⚠️ Codec detection failed (attempt {attempt+1}): {e}")
                QtWidgets.QApplication.processEvents()
            time.sleep(0.3)  # short delay before retry
        return "unknown"

    def is_conversion_needed(self, codec):
        """Return True if codec requires conversion (HEVC/AV1), False otherwise."""
        return codec in ("hevc", "h265", "av1")

    def log_codec(self, filepath):
        """Detect and log codec for a given file."""
        codec = self.get_video_codec(filepath)
        self.log_area.append(f"🎬 Detected codec for {filepath}: {codec}")
        QtWidgets.QApplication.processEvents()
        return codec

    def wait_for_file(self, filepath, timeout=2):
        """Ensure file is fully written and readable before processing."""
        start_time = time.time()
        while time.time() - start_time < timeout:
            if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
                return True
            time.sleep(0.1)
        return False

            
    def download_video(self, video_url, output_folder, filename, progress_callback=None):
        """Download video to output folder and report progress via callback."""
        try:
            os.makedirs(output_folder, exist_ok=True)
            filepath = os.path.join(output_folder, filename)
            response = requests.get(video_url, stream=True)
            total_size = int(response.headers.get("content-length", 0))
            downloaded = 0
            last_percent_logged = 0

            with open(filepath, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total_size:
                            percent = int((downloaded / total_size) * 100)
                            if percent // 10 > last_percent_logged // 10:
                                last_percent_logged = percent
                                self.log_area.append(f"Downloading {filename}: {((percent // 10) * 10)}%")
                                QtWidgets.QApplication.processEvents()
                            # Update overall progress if callback provided
                            if progress_callback:
                                progress_callback(percent)

            # Ensure final 100% log
            self.log_area.append(f"Downloading {filename}: 100%")
            QtWidgets.QApplication.processEvents()
            self.log_area.append(f"✅ Saved: {filepath}\n")
            QtWidgets.QApplication.processEvents()
            return filepath
        except Exception as e:
            self.log_area.append(f"❌ Error downloading {filename}: {e}\n")
            QtWidgets.QApplication.processEvents()
            return None

    def convert_to_h264(self, filepath):
        """Convert HEVC/AV1 video to H.264 keeping visually lossless quality."""
        new_path = filepath.replace(".mp4", "_h264.mp4")
        try:
            # Get total duration
            try:
                result = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "default=noprint_wrappers=1:nokey=1", filepath],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True
                )
                total_duration = float(result.stdout.strip())
            except Exception:
                total_duration = 0
                self.log_area.append("⚠️ Could not detect duration, progress will be approximate.")
                QtWidgets.QApplication.processEvents()

            # Run ffmpeg conversion with high-quality settings
            process = subprocess.Popen(
                [
                    "ffmpeg", "-y", "-i", filepath,
                    "-c:v", "libx264",
                    "-crf", "18",           # visually lossless
                    "-preset", "slow",      # good balance of speed & quality
                    "-c:a", "copy",
                    new_path
                ],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
            )

            last_percent = 0
            for line in process.stdout:
                line = line.strip()
                if line.startswith("out_time_ms=") and total_duration > 0:
                    try:
                        out_ms = int(line.split("=")[1])
                        out_sec = out_ms / 1_000_000
                        percent = int((out_sec / total_duration) * 100)
                        display_percent = (percent // 10) * 10
                        if display_percent > last_percent and display_percent <= 100:
                            last_percent = display_percent
                            self.log_area.append(f"🔄 Converting: {display_percent}%")
                            QtWidgets.QApplication.processEvents()
                    except ValueError:
                        continue

            process.wait()

            if process.returncode == 0:
                self.log_area.append(f"✅ Converted to H.264: {new_path}")
                QtWidgets.QApplication.processEvents()
                try:
                    os.remove(filepath)
                    self.log_area.append(f"🗑️ Deleted original file: {filepath}")
                except Exception as e:
                    self.log_area.append(f"⚠️ Could not delete original file: {e}")
            else:
                self.log_area.append(f"❌ Conversion failed for {filepath}")

        except Exception as e:
            self.log_area.append(f"❌ Conversion exception: {e}")


    def download_and_convert(self, url, folder, progress_callback=None):
        """Download a Pinterest video, detect codec, convert if needed, and track storage."""
        self.circular_progress.show()

        self.log_area.append(f"🔗 Processing: {url}")
        QtWidgets.QApplication.processEvents()

        # Get video URL
        video_url = self.get_pinterest_video_url(url)
        if not video_url:
            self.log_area.append(f"❌ No video found for {url}")
            QtWidgets.QApplication.processEvents()
            self.circular_progress.hide()  # hide if error
            return

        # Set filename
        filename = url.split("/")[-2] + ".mp4"
        filepath = self.download_video(video_url, folder, filename, progress_callback=progress_callback)
        if not filepath:
            self.log_area.append(f"❌ Failed downloading {filename}")
            QtWidgets.QApplication.processEvents()
            self.circular_progress.hide()  # hide if error
            return

        # Track downloaded storage
        size_gb = os.path.getsize(filepath) / (1024**3)  # convert bytes to GB
        self.stats["total_gb"] += size_gb
        self.dashboard_labels["Total Downloaded"].setText(f"{self.stats['total_gb']:.3f} GB")
        self.save_stats()

        # Wait until file is fully written
        if not self.wait_for_file(filepath):
            self.log_area.append(f"⚠️ File may not be fully ready: {filepath}")
            QtWidgets.QApplication.processEvents()
        # Increment Videos Downloaded counter
        self.stats["videos"] += 1
        self.dashboard_labels["Videos Downloaded"].setText(str(self.stats["videos"]))
        self.save_stats()

        # Wait until file is fully written
        if not self.wait_for_file(filepath):
            self.log_area.append(f"⚠️ File may not be fully ready: {filepath}")
            QtWidgets.QApplication.processEvents()

        # Detect codec
        codec = self.get_video_codec(filepath)
        self.log_area.append(f"🎬 Detected codec for {filename}: {codec}")
        QtWidgets.QApplication.processEvents()

        # Convert only if necessary
        if self.is_conversion_needed(codec):
            self.log_area.append(f"⚙️ Converting {filename} to H.264...")
            QtWidgets.QApplication.processEvents()
            self.convert_to_h264(filepath)
        else:
            self.log_area.append(f"✅ No conversion needed for {filename}")
            QtWidgets.QApplication.processEvents()

        self.log_area.append(f"✅ Finished {filename}")
        QtWidgets.QApplication.processEvents()
        self.circular_progress.hide()


    def choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Download Folder")
        if folder:
            self.folder_line.setText(folder)

    def start_download(self):
        """Start downloading all videos sequentially with overall progress."""
        urls = [u.strip() for u in self.pinterest_urls.toPlainText().split("\n") if u.strip()]
        folder = self.folder_line.text().strip()
        if not urls or not folder:
            QMessageBox.critical(self, "Error", "Please enter URLs and choose a folder.")
            return

        total_videos = len(urls)
        completed_videos = 0

        def overall_progress_callback(single_percent):
            """Combine single video progress with completed videos for overall progress."""
            overall = ((completed_videos + single_percent / 100) / total_videos) * 100
            self.update_circular_progress(overall)

        self.circular_progress.show()
        for url in urls:
            self.download_and_convert(url, folder, progress_callback=overall_progress_callback)
            completed_videos += 1

        self.update_circular_progress(100)
        self.log_area.append("✅ All downloads finished.")
        QtWidgets.QApplication.processEvents()
            
    def _stat_card(self, title, initial_value="0"):
        card = QtWidgets.QFrame()
        card.setObjectName("Card")
        v = QtWidgets.QVBoxLayout(card)
        v.setContentsMargins(16, 16, 16, 16)

        ttl = QtWidgets.QLabel(title)
        ttl.setObjectName("CardTitle")
        v.addWidget(ttl)

        big = QtWidgets.QLabel(str(initial_value))
        big.setObjectName("Metric")
        v.addWidget(big)

        v.addStretch(1)
        return card, big

    # ---------------- Chart Painter ----------------
    def _paint_chart(self, label: QtWidgets.QLabel):
        w, h = 800, 220
        pm = QtGui.QPixmap(w, h)
        pm.fill(Qt.transparent)
        p = QtGui.QPainter(pm)
        p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.TextAntialiasing)

        # grid
        grid_pen = QtGui.QPen(QtGui.QColor(255, 255, 255, 30), 1)
        p.setPen(grid_pen)
        for y in range(30, h, 30):
            p.drawLine(30, y, w - 20, y)

        # line path
        path = QtGui.QPainterPath()
        import math
        points = []
        for x in range(30, w - 20, 16):
            t = (x - 30) / 160.0
            y = h / 2 + math.sin(t) * 40 + math.cos(t / 2) * 20
            points.append(QtCore.QPointF(x, y))
        if points:
            path.moveTo(points[0])
            for pt in points[1:]:
                path.lineTo(pt)

        p.setPen(QtGui.QPen(QtGui.QColor("#22d3ee"), 2))
        p.drawPath(path)

        fill = QtGui.QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0.0, QtGui.QColor(34, 211, 238, 90))
        fill.setColorAt(1.0, QtGui.QColor(34, 211, 238, 0))
        p.fillPath(path, fill)

        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 60), 1))
        p.drawLine(30, 10, 30, h - 20)
        p.drawLine(30, h - 20, w - 20, h - 20)

        p.end()
        label.setPixmap(pm)

    # ---------------- Page Switching ----------------
    def _set_page(self, idx: int, animate=True):
        self.stack.setCurrentIndex(idx)
        for i, b in enumerate((self.btn_home, self.btn_analytics, self.btn_settings, self.btn_pinterest)):
            b.setChecked(i == idx)

    # ---------------- Theme toggle ----------------
    def _toggle_theme(self):
        if self.theme_btn.isChecked():
            self.theme_btn.setText("🌙  Dark")
            self._apply_dark_theme()
        else:
            self.theme_btn.setText("☀️  Light")
            self._apply_light_theme()

        if hasattr(self, "threads_label") and hasattr(self, "threads_slider"):
            self.update_threads_label()

        if self.theme_btn.isChecked():  # dark theme
            color = "#e5e7eb"
        else:  # light theme
            color = "#111827"

        self.label_percent.setStyleSheet(f"color: {color}; font-size: 14px; font-weight: 500;")
        self.threads_label.setStyleSheet(f"color: {color}; font-size: 14px; font-weight: 500;")

    # ---------------- Maximize/Restore ----------------
    def _toggle_max_restore(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # ---------------- Themes ----------------
    def _apply_dark_theme(self):
        qss = """
        QWidget#Shell { background: transparent; }
        QFrame#Chrome { background: #0f1116; border-radius: 16px; }
        QWidget#TitleBar { background: rgba(255,255,255,6%); border-top-left-radius: 16px; border-top-right-radius: 16px; }
        QLabel#WindowTitle { color: #e5e7eb; font-size: 14px; font-weight: 600; }
        QPushButton#IconButton { color: #cbd5e1; border: none; background: transparent; border-radius: 8px; padding: 2px; }
        QPushButton#IconButton:hover { background: rgba(255,255,255,8%); }
        QPushButton#IconButton:pressed { background: rgba(255,255,255,12%); }

        QFrame#Sidebar { background: rgba(255,255,255,4%); border-bottom-left-radius: 16px; }
        QLineEdit#SearchField { background: rgba(255,255,255,8%); padding: 8px 10px; border-radius: 10px; border: 1px solid rgba(255,255,255,8%); color: #e5e7eb; }
        QLineEdit#SearchField:focus { border-color: #22d3ee; }
        QLabel#Avatar { border-radius: 18px; }
        QFrame#HLine { color: rgba(255,255,255,8%); }

        QPushButton#NavButton { text-align: left; padding: 10px 12px; border-radius: 10px; color: #cbd5e1; border: 1px solid transparent; }
        QPushButton#NavButton:hover { background: rgba(255,255,255,6%); }
        QPushButton#NavButton:checked { background: rgba(34,211,238,16%); border-color: rgba(34,211,238,24%); color: #e5e7eb; }

        QLabel#H1 { color: #e5e7eb; font-size: 22px; font-weight: 700; }
        QLabel#Badge { background: rgba(34,211,238,18%); color: #67e8f9; padding: 4px 8px; border-radius: 999px; font-weight: 600; }
        QFrame#Card { background: rgba(255,255,255,6%); border: 1px solid rgba(255,255,255,8%); border-radius: 14px; }
        QLabel#CardTitle { color: #94a3b8; font-size: 12px; }
        QLabel#Metric { color: #e5e7eb; font-size: 34px; font-weight: 800; }
        QLabel#Hint { color: #94a3b8; }
        QLabel#Chart { background: rgba(255,255,255,4%); border-radius: 12px; border: 1px solid rgba(255,255,255,6%); }

        QPushButton { background: rgba(255,255,255,8%); color: #e5e7eb; border: 1px solid rgba(255,255,255,12%); border-radius: 10px; padding: 8px 12px; }
        QPushButton:hover { background: rgba(255,255,255,12%); }
        QPushButton:pressed { background: rgba(255,255,255,16%); }
        QLineEdit, QComboBox, QSpinBox { background: rgba(255,255,255,6%); color: #e5e7eb; border: 1px solid rgba(255,255,255,12%); border-radius: 8px; padding: 6px 10px; }
        QCheckBox { color: #cbd5e1; }
        """
        self.setStyleSheet(qss)

    def _apply_light_theme(self):
        qss = """
        QWidget#Shell { background: transparent; }
        QFrame#Chrome { background: #ffffff; border-radius: 16px; }
        QWidget#TitleBar { background: rgba(0,0,0,4%); border-top-left-radius: 16px; border-top-right-radius: 16px; }
        QLabel#WindowTitle { color: #111827; font-size: 14px; font-weight: 600; }
        QPushButton#IconButton { color: #374151; border: none; background: transparent; border-radius: 8px; padding: 2px; }
        QPushButton#IconButton:hover { background: rgba(0,0,0,6%); }
        QPushButton#IconButton:pressed { background: rgba(0,0,0,10%); }
        QFrame#Sidebar { background: rgba(0,0,0,3%); border-bottom-left-radius: 16px; }
        QLineEdit#SearchField { background: rgba(0,0,0,5%); padding: 8px 10px; border-radius: 10px; border: 1px solid rgba(0,0,0,8%); color: #111827; }
        QLabel#Avatar { border-radius: 18px; }
        QFrame#HLine { color: rgba(0,0,0,8%); }
        QPushButton#NavButton { text-align: left; padding: 10px 12px; border-radius: 10px; color: #374151; border: 1px solid transparent; }
        QPushButton#NavButton:hover { background: rgba(0,0,0,6%); }
        QPushButton#NavButton:checked { background: rgba(34,211,238,18%); border-color: rgba(34,211,238,28%); color: #111827; }
        QLabel#H1 { color: #0f172a; font-size: 22px; font-weight: 700; }
        QLabel#Badge { background: rgba(34,211,238,18%); color: #0e7490; padding: 4px 8px; border-radius: 999px; font-weight: 600; }
        QLabel#CardTitle { color: #6b7280; font-size: 12px; }
        QLabel#Metric { color: #0f172a; font-size: 34px; font-weight: 800; }
        QLabel#Hint { color: #6b7280; }
        QLabel#Chart { background: rgba(0,0,0,4%); border-radius: 12px; border: 1px solid rgba(0,0,0,8%); }
        QPushButton { background: rgba(0,0,0,6%); color: #111827; border: 1px solid rgba(0,0,0,12%); border-radius: 10px; padding: 8px 12px; }
        QPushButton:hover { background: rgba(0,0,0,10%); }
        QPushButton:pressed { background: rgba(0,0,0,14%); }
        QLineEdit, QComboBox, QSpinBox { background: rgba(0,0,0,4%); color: #111827; border: 1px solid rgba(0,0,0,12%); border-radius: 8px; padding: 6px 10px; }
        QCheckBox { color: #374151; }
        """
        self.setStyleSheet(qss)

    # ---------------- Optional: double-click titlebar ----------------
    def mouseDoubleClickEvent(self, e: QtGui.QMouseEvent):
        pos = e.position().toPoint()
        if self.titlebar.geometry().contains(pos):
            self._toggle_max_restore()
        super().mouseDoubleClickEvent(e)

# ---------------- Main ----------------
def main():
    import sys
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setStyle("Fusion")

    QtCore.QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QtCore.QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    w = ModernWindow()
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    import sys
    from PySide6.QtWidgets import QApplication
    from splash import AnimatedMeshSplash

    app = QApplication(sys.argv)

    # Launch animated splash and pass your main window
    splash = AnimatedMeshSplash(main_window_class=ModernWindow)
    splash.show()

    sys.exit(app.exec())
