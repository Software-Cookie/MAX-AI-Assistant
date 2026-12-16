"""MAX for Windows: the MAX window, a tray icon and a small always-on-top orb.

    .venv\\Scripts\\pythonw.exe apps\\windows\\max_app.py          (the Start menu shortcut does this)
    .venv\\Scripts\\python.exe  apps\\windows\\max_app.py --mini   (start with only the floating orb)
    .venv\\Scripts\\pythonw.exe apps\\windows\\max_app.py --tray   (start in the tray: used at logon)

- Starts MAX (and Ollama) in the background if it isn't running yet.
- Ctrl+Alt+M anywhere: bring MAX up and start listening (no "Hey Max" needed).
- Closing the window keeps MAX in the tray; "Quit" in the tray menu closes the app.
The app is only a window onto the MAX server on this laptop (http://127.0.0.1:8765); it holds no keys.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import webview  # noqa: E402  (pywebview)

from brain.core.config import get_config  # noqa: E402

HERE = Path(__file__).resolve().parent
ICON = HERE / "max.ico"
NO_WINDOW = 0x08000000
HOTKEY_ID = 0x4D41   # "MA"


def app_token(cfg) -> str:  # noqa: ANN001
    """This app's own device token, kept in MAX's private data folder (never shown)."""
    from brain.core.auth import DeviceRegistry

    p = cfg.data_dir / "data" / "windows_app_token"
    reg = DeviceRegistry(cfg.data_dir / "data" / "devices.json")
    if p.exists():
        tok = p.read_text(encoding="utf-8").strip()
        if reg.verify(tok):
            return tok
    tok = reg.add("laptop-app")
    p.write_text(tok, encoding="utf-8")
    return tok


def server_up(base: str) -> bool:
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def ensure_server(base: str) -> bool:
    if server_up(base):
        return True
    script = ROOT / "setup" / "start.ps1"
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Hidden"],
                     cwd=ROOT, creationflags=NO_WINDOW)
    for _ in range(90):   # the first start loads speech models; give it up to ~90 s
        time.sleep(1)
        if server_up(base):
            return True
    return False


class Api:
    """Called from the page (window.pywebview.api...)."""

    def __init__(self, app: "MaxApp") -> None:
        self._app = app

    def show_main(self) -> None:
        self._app.show_main()

    def hide_mini(self) -> None:
        self._app.toggle_mini(False)


class MaxApp:
    def __init__(self, start_mini: bool = False, tray_only: bool = False) -> None:
        cfg = get_config()
        self.base = f"http://127.0.0.1:{cfg.server.port}"
        self.token = app_token(cfg)
        self.start_mini = start_mini
        self.tray_only = tray_only
        self.quitting = False
        self.api = Api(self)
        self.main: webview.Window | None = None
        self.mini: webview.Window | None = None
        self.mini_visible = False
        self.tray = None

    def url(self, extra: str = "") -> str:
        return f"{self.base}/?app=windows{extra}#token={self.token}"

    # ---- windows ------------------------------------------------------------------
    def build(self) -> None:
        self.main = webview.create_window("MAX", self.url(), width=1120, height=780, min_size=(420, 560),
                                          js_api=self.api, background_color="#0F1424",
                                          hidden=self.start_mini or self.tray_only)
        self.main.events.closing += self._on_close
        w, h = 250, 290
        sx, sy = self._screen()
        self.mini = webview.create_window("MAX orb", self.url("&mini=1"), width=w, height=h, x=sx - w - 24,
                                          y=sy - h - 72, frameless=True, easy_drag=True, on_top=True,
                                          resizable=False, js_api=self.api, background_color="#0F1424",
                                          hidden=not self.start_mini)
        self.mini_visible = self.start_mini

    @staticmethod
    def _screen() -> tuple[int, int]:
        try:
            s = webview.screens[0]
            return s.width, s.height
        except Exception:  # noqa: BLE001
            return 1920, 1080

    def _on_close(self) -> bool:
        if self.quitting:
            return True
        self.main.hide()   # keep running in the tray
        return False

    def show_main(self, view: str = "") -> None:
        if view:
            self.main.load_url(self.url(f"&view={view}"))
        self.main.show()
        self.main.restore()

    def toggle_mini(self, on: bool | None = None) -> None:
        self.mini_visible = (not self.mini_visible) if on is None else on
        (self.mini.show if self.mini_visible else self.mini.hide)()

    def listen(self) -> None:
        """Hotkey: start listening through the laptop mic and show the orb if no window is visible."""
        target = self.mini if self.mini_visible else self.main
        if not self.mini_visible:
            self.show_main()
        try:
            target.evaluate_js("window.maxListen && window.maxListen()")
        except Exception:  # noqa: BLE001 - page still loading
            pass

    def quit(self) -> None:
        self.quitting = True
        if self.tray is not None:
            self.tray.stop()
        for w in (self.mini, self.main):
            try:
                w.destroy()
            except Exception:  # noqa: BLE001
                pass

    # ---- tray + hotkey ------------------------------------------------------------
    def run_tray(self) -> None:
        import pystray
        from PIL import Image

        img = Image.open(ICON) if ICON.exists() else Image.new("RGB", (64, 64), "#7468F2")
        menu = pystray.Menu(
            pystray.MenuItem("Open MAX", lambda: self.show_main(), default=True),
            pystray.MenuItem("Talk (Ctrl+Alt+M)", lambda: self.listen()),
            pystray.MenuItem("Floating orb", lambda: self.toggle_mini(), checked=lambda _i: self.mini_visible),
            pystray.MenuItem("Devices", lambda: self.show_main("devices")),
            pystray.MenuItem("Contacts", lambda: self.show_main("contacts")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda: self.quit()),
        )
        self.tray = pystray.Icon("MAX", img, "MAX", menu)
        self.tray.run()

    def run_hotkey(self) -> None:
        user32 = ctypes.windll.user32
        MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, WM_HOTKEY = 0x1, 0x2, 0x4000, 0x0312
        if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("M")):
            return   # another app owns Ctrl+Alt+M
        msg = ctypes.wintypes.MSG()
        while not self.quitting and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                self.listen()
        user32.UnregisterHotKey(None, HOTKEY_ID)

    def run(self) -> None:
        if not ensure_server(self.base):
            ctypes.windll.user32.MessageBoxW(None, "MAX didn't start. Open a terminal in the MAX folder and run:\n\n"
                                             "  .venv\\Scripts\\max doctor", "MAX", 0x10)
            return
        self.build()
        threading.Thread(target=self.run_tray, daemon=True).start()
        threading.Thread(target=self.run_hotkey, daemon=True).start()
        webview.start(gui="edgechromium", private_mode=False,
                      storage_path=str(get_config().data_dir / "data" / "webview"))


def main() -> None:
    import ctypes.wintypes  # noqa: F401 - used by run_hotkey

    try:   # one taskbar identity (icon + grouping) instead of "python"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MAX.Assistant")
    except Exception:  # noqa: BLE001
        pass
    os.chdir(ROOT)
    MaxApp(start_mini="--mini" in sys.argv, tray_only="--tray" in sys.argv).run()


if __name__ == "__main__":
    main()
