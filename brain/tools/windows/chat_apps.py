"""Send messages through the chat apps installed on the laptop (WhatsApp, Telegram, Discord, Slack, Gmail).

WhatsApp is driven through Windows UI Automation, which reads the app's accessibility tree, the same one a
screen reader uses. On WhatsApp Desktop 2.26 (a WebView2 app) the tree has:
  EditControl "Search or start a new chat"  ->  DataGridControl rows (DataItemControl, name starts with the chat)
  ->  after a chat opens, an EditControl for the message ("Type a message").
With a phone number MAX uses the whatsapp://send link instead, which opens the chat with the text filled in.
Every step waits for the element it needs and fails with a clear message instead of typing into the wrong place.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import time
import urllib.parse
import webbrowser
from typing import Any, Callable

from brain.tools.registry import ToolFailure

log = logging.getLogger("max.tools.chat")
WA_PROCESSES = ("whatsapp.root.exe", "whatsapp.exe")


# ---- small helpers ---------------------------------------------------------
def _auto():  # noqa: ANN202 - imported lazily: COM must be initialised on the calling thread
    import uiautomation as auto

    auto.SetGlobalSearchTimeout(2)
    return auto


def _wait(fn: Callable[[], Any], timeout: float, step: float = 0.2) -> Any:
    end = time.time() + timeout
    while True:
        try:
            v = fn()
        except Exception:  # noqa: BLE001 - UI trees change under us while apps load
            v = None
        if v:
            return v
        if time.time() >= end:
            return None
        time.sleep(step)


class Clipboard:
    """Paste text (any language, emoji) instead of synthesising keystrokes; restores the old clipboard."""

    def __enter__(self) -> "Clipboard":
        import pyperclip

        self._pc = pyperclip
        try:
            self.old = pyperclip.paste()
        except Exception:  # noqa: BLE001
            self.old = None
        return self

    def paste(self, text: str) -> None:
        import pyautogui

        self._pc.copy(text)
        time.sleep(0.05)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.15)

    def __exit__(self, *exc: Any) -> None:
        if self.old is not None:
            try:
                self._pc.copy(self.old)
            except Exception:  # noqa: BLE001
                pass


def _keys(*keys: str) -> None:
    import pyautogui

    pyautogui.hotkey(*keys)


def _press(key: str, times: int = 1) -> None:
    import pyautogui

    for _ in range(times):
        pyautogui.press(key)
        time.sleep(0.05)


def _window_of(processes: tuple[str, ...] = (), title_has: str = ""):  # noqa: ANN202
    from brain.tools.windows.winapi import list_windows

    for w in list_windows():
        if processes and w.process.lower() in processes:
            return w
        if title_has and title_has.lower() in w.title.lower():
            return w
    return None


def _launch_start_app(name: str) -> bool:
    from brain.tools.matching import best
    from brain.tools.windows.apps import START_APPS

    hit = best(name, START_APPS.get(), key=lambda a: a["name"], threshold=0.8)
    if hit is None:
        return False
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{hit['id']}"], close_fds=True)
    return True


def _focus(w) -> None:  # noqa: ANN001
    from brain.tools.windows.winapi import focus_window

    focus_window(w.hwnd)
    time.sleep(0.25)


# ---- WhatsApp --------------------------------------------------------------
def _wa_window(timeout: float):  # noqa: ANN202
    return _wait(lambda: _window_of(WA_PROCESSES), timeout)


def _wa_edits(root) -> list:  # noqa: ANN001
    auto = _auto()
    out = []
    for c, _depth in auto.WalkControl(root, maxDepth=40):
        if c.ControlTypeName == "EditControl":
            out.append(c)
    return out


def _wa_search_box(root):  # noqa: ANN001, ANN202
    return next((e for e in _wa_edits(root) if "search" in (e.Name or "").lower()), None)


def _wa_composer(root):  # noqa: ANN001, ANN202
    return next((e for e in _wa_edits(root) if "search" not in (e.Name or "").lower()), None)


def _value(c) -> str:  # noqa: ANN001
    for get in (lambda: c.GetValuePattern().Value, lambda: c.GetLegacyIAccessiblePattern().Value):
        try:
            v = get()
            if v is not None:
                return str(v)
        except Exception:  # noqa: BLE001
            continue
    return ""


def _wa_rows(root, query: str) -> list[tuple[float, Any, str]]:  # noqa: ANN001
    """Chat-list rows matching the name, best first, with the chat's display name."""
    from brain.memory.contacts import score_name

    auto = _auto()
    rows = []
    for c, _depth in auto.WalkControl(root, maxDepth=40):
        if c.ControlTypeName != "DataItemControl" or not c.Name:
            continue
        parent = c.GetParentControl()
        if parent is None or parent.ControlTypeName != "DataGridControl":
            continue
        title = ""
        try:
            t = c.TextControl(searchDepth=8)
            if t.Exists(0.2, 0.05):
                title = t.Name or ""
        except Exception:  # noqa: BLE001
            pass
        title = title or c.Name.split(",")[0]
        s = score_name(query, title)
        if c.Name.lower().startswith(query.lower()):
            s = max(s, 0.85)
        if s >= 0.6:
            rows.append((s, c, title))
    rows.sort(key=lambda r: -r[0])
    return rows


def _wa_press_send(root, text: str) -> None:  # noqa: ANN001
    """Focus the message box, make sure our text is in it, press Enter, check it went."""
    composer = _wait(lambda: _wa_composer(root), 6)
    if composer is None:
        raise ToolFailure("WhatsApp opened the chat but I couldn't find its message box.")
    composer.Click(simulateMove=False)
    time.sleep(0.15)
    current = _value(composer)
    if text.strip() and text.strip()[:20] not in current:
        with Clipboard() as cb:
            _keys("ctrl", "a")
            cb.paste(text)
    _press("enter")
    sent = _wait(lambda: not _value(composer).strip(), 2.5)
    if not sent and _value(composer).strip():
        _press("enter")  # first Enter landed while the chat was still loading
        if not _wait(lambda: not _value(composer).strip(), 2.0):
            raise ToolFailure("I typed the message in WhatsApp but couldn't confirm it was sent; please check.")


def whatsapp_send(text: str, name: str = "", phone: str = "") -> str:
    """Send `text` to a WhatsApp chat by phone number (exact) or by chat/contact name (WhatsApp's own search)."""
    auto = _auto()
    if phone:
        os.startfile(f"whatsapp://send?phone={phone}&text={urllib.parse.quote(text)}")  # type: ignore[attr-defined]
        w = _wa_window(15)
        if w is None:
            raise ToolFailure("WhatsApp didn't open. Is WhatsApp Desktop installed and signed in?")
        _focus(w)
        root = auto.ControlFromHandle(w.hwnd)
        _wa_press_send(root, text)
        return f'Sent "{text}" to {name or "+" + phone} on WhatsApp.'

    w = _window_of(WA_PROCESSES)
    if w is None:
        if not _launch_start_app("WhatsApp"):
            raise ToolFailure("WhatsApp Desktop isn't installed on this laptop (or give me the contact's number).")
        w = _wa_window(15)
        if w is None:
            raise ToolFailure("WhatsApp didn't open in time.")
    else:
        _launch_start_app("WhatsApp")  # brings a minimised window to the front
    _focus(w)
    root = auto.ControlFromHandle(w.hwnd)
    search = _wait(lambda: _wa_search_box(root), 8)
    if search is None:
        raise ToolFailure("I couldn't find WhatsApp's search box. Is WhatsApp signed in?")
    search.Click(simulateMove=False)
    time.sleep(0.1)
    with Clipboard() as cb:
        _keys("ctrl", "a")
        cb.paste(name)
    rows = _wait(lambda: _wa_rows(root, name), 4)
    if not rows:
        _press("esc")
        raise ToolFailure(f"WhatsApp has no chat or contact called '{name}'. Save their number with me or check "
                          f"the name.")
    score, row, title = rows[0]
    row.Click(simulateMove=False)
    time.sleep(0.6)
    _wa_press_send(root, text)
    who = title or name
    return f'Sent "{text}" to {who} on WhatsApp.'


# ---- keyboard-driven apps ----------------------------------------------------
def _switcher_send(app: str, processes: tuple[str, ...], open_keys: tuple[str, ...], name: str, text: str,
                   pre_esc: int = 1) -> str:
    """Apps with a quick switcher (Discord/Slack Ctrl+K, Telegram search): open it, pick the chat, type, Enter."""
    w = _window_of(processes)
    if w is None:
        if not _launch_start_app(app):
            raise ToolFailure(f"{app} isn't installed on this laptop.")
        w = _wait(lambda: _window_of(processes), 20)
        if w is None:
            raise ToolFailure(f"{app} didn't open in time.")
        time.sleep(2.0)
    _focus(w)
    _press("esc", pre_esc)
    if open_keys:
        _keys(*open_keys)
        time.sleep(0.4)
    with Clipboard() as cb:
        cb.paste(name)
        time.sleep(1.2)
        _press("enter")
        time.sleep(0.9)
        cb.paste(text)
    _press("enter")
    return f'Sent "{text}" to {name} on {app} (top match for the name).'


def telegram_send(name: str, text: str) -> str:
    # Telegram Desktop: Esc closes the open chat and puts the cursor in the chat search box.
    return _switcher_send("Telegram", ("telegram.exe",), (), name, text, pre_esc=2)


def discord_send(name: str, text: str) -> str:
    return _switcher_send("Discord", ("discord.exe",), ("ctrl", "k"), name, text)


def slack_send(name: str, text: str) -> str:
    return _switcher_send("Slack", ("slack.exe",), ("ctrl", "k"), name, text)


def email_draft(to: str, subject: str, body: str) -> str:
    q = urllib.parse.urlencode({"view": "cm", "fs": "1", "to": to, "su": subject, "body": body})
    webbrowser.open("https://mail.google.com/mail/?" + q)
    return f"Opened an email to {to} in Gmail with your text. Press Send (Ctrl+Enter) when it looks right."


def looks_like_phone(s: str) -> bool:
    return bool(re.fullmatch(r"\+?[\d\s().-]{7,20}", s.strip()))
