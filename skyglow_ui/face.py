"""Skyglow face: the transparent on-screen bar + ciclope, the app window and the tray icon.

Started by app.py (the brain).  Talks to it only over http://127.0.0.1:47811 (see vc/bridge.py).
The overlay never takes focus and clicks pass through it.  Closing the app window hides it to the tray.
"""
import ctypes, json, os, sys, urllib.request

from PySide6.QtCore import Qt, QTimer, QUrl, QPoint
from PySide6.QtGui import QAction, QColor, QCursor, QIcon, QGuiApplication
from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QSystemTrayIcon
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

BASE = "http://127.0.0.1:47811"
HERE = os.path.dirname(os.path.abspath(__file__))


def api(path, data=None, timeout=2):
    req = urllib.request.Request(BASE + "/api/" + path, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"X-Skyglow": "1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


class Overlay(QWebEngineView):
    def __init__(self, screen):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                            Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setStyleSheet("background: transparent")
        self.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self.screen_ = screen
        self.setGeometry(screen.availableGeometry())
        self.load(QUrl(BASE + "/ui/overlay.html"))
        self.last = None
        self.t = QTimer(self)
        self.t.timeout.connect(self.feed_cursor)
        self.t.start(33)

    def showEvent(self, e):
        super().showEvent(e)
        try:                       # make sure Windows treats it as click-through and never activates it
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            u = ctypes.windll.user32
            st = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
            u.SetWindowLongW(hwnd, GWL_EXSTYLE, st | 0x80000 | 0x20 | 0x08000000 | 0x80)
        except Exception:
            pass

    def feed_cursor(self):
        p = QCursor.pos() - self.geometry().topLeft()
        xy = (p.x(), p.y())
        if xy != self.last:
            self.last = xy
            self.page().runJavaScript("window.cur&&window.cur(%d,%d)" % xy)


class AppWindow(QMainWindow):
    def __init__(self, icon):
        super().__init__()
        self.setWindowTitle("Skyglow")
        self.setWindowIcon(icon)
        self.resize(900, 640)
        self.setMinimumSize(760, 540)
        self.view = QWebEngineView(self)
        self.view.page().setBackgroundColor(QColor("#F6F3EE"))
        self.view.load(QUrl(BASE + "/ui/app.html"))
        self.setCentralWidget(self.view)
        self.really_quit = False

    def closeEvent(self, e):
        if self.really_quit:
            return super().closeEvent(e)
        e.ignore()
        self.hide()            # stays in the tray: Skyglow keeps working

    def bring(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()


def make_icon():
    """The ciclope head (orange, one eye) drawn once into icon.png / icon.ico."""
    from PySide6.QtGui import QPixmap, QPainter, QBrush, QPen
    from PySide6.QtCore import QRectF
    png = os.path.join(HERE, "icon.png")
    if os.path.exists(png):
        return
    pm = QPixmap(256, 256)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(QColor("#FF8A3D")))
    p.drawEllipse(QRectF(16, 16, 224, 224))
    p.setBrush(QBrush(QColor("#FFFFFF")))
    p.drawEllipse(QRectF(78, 78, 100, 100))
    p.setBrush(QBrush(QColor("#17171A")))
    p.drawEllipse(QRectF(104, 104, 48, 48))
    p.setBrush(QBrush(QColor("#FFFFFF")))
    p.drawEllipse(QRectF(110, 108, 14, 14))
    pen = QPen(QColor("#17171A"), 12)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(80, 80, 96, 96), 20 * 16, 140 * 16)
    p.end()
    pm.save(png, "PNG")
    try:
        pm.save(os.path.join(HERE, "icon.ico"), "ICO")
    except Exception:
        pass


def main():
    try:    # own taskbar identity: Windows shows the ciclope, not the Python logo
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Skyglow.App")
    except Exception:
        pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    try:
        make_icon()
    except Exception:
        pass
    icon = QIcon(os.path.join(HERE, "icon.ico" if os.path.exists(os.path.join(HERE, "icon.ico")) else "icon.png"))
    app.setWindowIcon(icon)

    # wait for the brain
    for _ in range(100):
        try:
            api("ping")
            break
        except Exception:
            import time
            time.sleep(0.2)

    ov = Overlay(app.primaryScreen())
    ov.show()
    win = AppWindow(icon)

    try:
        st = api("settings")
    except Exception:
        st = {}
    if not st.get("onboarded") or os.environ.get("SKYGLOW_SHOW_APP") == "1":
        win.bring()

    tray = QSystemTrayIcon(icon)
    tray.setToolTip("Skyglow")
    menu = QMenu()
    a_open = QAction("Apri Skyglow"); a_open.triggered.connect(win.bring)
    a_quit = QAction("Esci da Skyglow")

    def quit_all():
        try:
            api("quit", {})
        except Exception:
            pass
        win.really_quit = True
        app.quit()
    a_quit.triggered.connect(quit_all)
    menu.addAction(a_open); menu.addSeparator(); menu.addAction(a_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: win.bring() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
    tray.show()

    # the brain went away: close the face too
    misses = {"n": 0}

    def watchdog():
        try:
            r = api("ping", timeout=1.5)
            misses["n"] = 0
            if r.get("show_app"):
                win.bring()
        except Exception:
            misses["n"] += 1
            if misses["n"] >= 8:
                win.really_quit = True
                app.quit()
    w = QTimer(); w.timeout.connect(watchdog); w.start(1000)

    # second launch of the face (e.g. from the shortcut) -> just show the window
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
