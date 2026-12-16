"""Typing, hotkeys, screenshots, screen reading and browser tools."""
from __future__ import annotations

import base64
import io
import time
import urllib.parse
import webbrowser
from pathlib import Path

from brain.tools.registry import Registry, ToolContext, ToolFailure, ToolResult, params

SEARCH_URL = "https://www.google.com/search?q="


def type_text(text: str) -> str:
    import pyautogui

    if not text:
        raise ToolFailure("Nothing to type.")
    if text.isascii():
        pyautogui.write(text, interval=0.01)
    else:  # pyautogui can't type non-ASCII; paste via clipboard and restore it
        import pyperclip

        old = None
        try:
            old = pyperclip.paste()
        except Exception:  # noqa: BLE001
            pass
        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.15)
        if old is not None:
            pyperclip.copy(old)
    return f"Typed {len(text)} characters."


def hotkey(keys: str) -> str:
    import pyautogui

    parts = [k.strip().lower() for k in keys.replace(" ", "+").split("+") if k.strip()]
    alias = {"control": "ctrl", "windows": "win", "cmd": "win", "escape": "esc", "return": "enter", "del": "delete"}
    parts = [alias.get(p, p) for p in parts]
    bad = [p for p in parts if p not in pyautogui.KEYBOARD_KEYS]
    if not parts or bad:
        raise ToolFailure(f"Unknown key(s): {', '.join(bad) or keys}")
    pyautogui.hotkey(*parts)
    return f"Pressed {'+'.join(parts)}."


def grab_screen():
    from PIL import ImageGrab

    return ImageGrab.grab(all_screens=True)


def take_screenshot(ctx: ToolContext) -> ToolResult:
    media: Path = ctx.services.cfg.media_dir / "screenshots"
    media.mkdir(parents=True, exist_ok=True)
    img = grab_screen()
    p = media / f"screenshot_{time.strftime('%Y%m%d_%H%M%S')}.png"
    img.save(p)
    url = f"/media/screenshots/{p.name}"
    return ToolResult(True, f"Screenshot saved ({img.width}x{img.height}).", {"media": url})


async def read_screen(question: str, ctx: ToolContext) -> str:
    import asyncio

    def shot() -> str:
        img = grab_screen()
        img.thumbnail((1024, 1024))  # enough to read text; fewer image tokens = much faster on small GPUs
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode()

    b64 = await asyncio.to_thread(shot)
    return await ctx.services.vision(question or "Describe what is on the screen.", b64)


BROWSERS = {"chrome": "chrome.exe", "google chrome": "chrome.exe", "edge": "msedge.exe",
            "microsoft edge": "msedge.exe", "firefox": "firefox.exe", "brave": "brave.exe", "opera": "opera.exe"}
SITES = {  # search_site: name -> search URL ({q} = query)
    "youtube": "https://www.youtube.com/results?search_query={q}", "google": SEARCH_URL + "{q}",
    "images": "https://www.google.com/search?tbm=isch&q={q}", "news": "https://news.google.com/search?q={q}",
    "maps": "https://www.google.com/maps/search/{q}", "amazon": "https://www.amazon.in/s?k={q}",
    "flipkart": "https://www.flipkart.com/search?q={q}", "wikipedia": "https://en.wikipedia.org/w/index.php?search={q}",
    "github": "https://github.com/search?q={q}", "reddit": "https://www.reddit.com/search/?q={q}",
    "stackoverflow": "https://stackoverflow.com/search?q={q}", "x": "https://x.com/search?q={q}",
    "twitter": "https://x.com/search?q={q}", "spotify": "https://open.spotify.com/search/{q}",
    "youtube music": "https://music.youtube.com/search?q={q}", "chatgpt": "https://chatgpt.com/?q={q}",
    "perplexity": "https://www.perplexity.ai/search?q={q}", "gmail": "https://mail.google.com/mail/u/0/#search/{q}",
    "drive": "https://drive.google.com/drive/search?q={q}", "linkedin": "https://www.linkedin.com/search/results/all/?keywords={q}",
    "instagram": "https://www.instagram.com/explore/search/keyword/?q={q}", "netflix": "https://www.netflix.com/search?q={q}",
}


def _browser_exe(name: str) -> str | None:
    """Full path of a browser from Windows' App Paths registry (no shell: URLs can contain '&')."""
    exe = BROWSERS.get(name.lower().strip())
    if not exe:
        return None
    import winreg

    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                path = winreg.QueryValue(k, None)
                if path and Path(path.strip('"')).exists():
                    return path.strip('"')
        except OSError:
            continue
    return None


def _open(u: str, browser: str = "") -> str:
    if browser and browser.lower() not in ("default", "browser"):
        exe = _browser_exe(browser)
        if exe is None:
            raise ToolFailure(f"{browser.title()} isn't installed on this laptop.")
        import subprocess

        subprocess.Popen([exe, u], close_fds=True)
        return f" in {browser.title()}"
    webbrowser.open(u)
    return ""


def open_url(url: str, browser: str = "") -> str:
    u = url.strip()
    if not u.lower().startswith(("http://", "https://")):
        if " " in u or "." not in u:
            raise ToolFailure("That doesn't look like a web address.")
        u = "https://" + u
    where = _open(u, browser)
    return f"Opened {urllib.parse.urlsplit(u).netloc.removeprefix('www.')}{where}."


def web_search(query: str, browser: str = "") -> str:
    where = _open(SEARCH_URL + urllib.parse.quote_plus(query), browser)
    return f"Searched Google for '{query}'{where}."


def search_site(site: str, query: str, browser: str = "") -> str:
    key = site.lower().strip().removesuffix(".com")
    tpl = SITES.get(key)
    if tpl is None:
        raise ToolFailure(f"I don't know how to search {site}. Known: {', '.join(sorted(SITES))}.")
    where = _open(tpl.format(q=urllib.parse.quote_plus(query)), browser)
    return f"Searched {site.title()} for '{query}'{where}."


def _first_youtube_video(query: str) -> str | None:
    """First video id on YouTube's results page (no API key needed)."""
    import re

    import httpx

    try:
        r = httpx.get("https://www.youtube.com/results", params={"search_query": query}, timeout=6,
                      headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"}, follow_redirects=True)
        m = re.search(r'"videoId":"([\w-]{11})"', r.text)
        return m.group(1) if m else None
    except Exception:  # noqa: BLE001 - fall back to the results page
        return None


def play_media(query: str, service: str = "youtube", browser: str = "") -> str:
    svc = (service or "youtube").lower().strip()
    if svc in ("spotify",):
        import os

        os.startfile("spotify:search:" + urllib.parse.quote(query))  # type: ignore[attr-defined]
        return f"Opened Spotify search for '{query}'. Press play on the top result."
    if svc in ("youtube music", "yt music"):
        _open("https://music.youtube.com/search?q=" + urllib.parse.quote_plus(query), browser)
        return f"Searching YouTube Music for '{query}'."
    vid = _first_youtube_video(query)
    if vid:
        where = _open(f"https://www.youtube.com/watch?v={vid}&autoplay=1", browser)
        return f"Playing '{query}' on YouTube{where}."
    where = _open(SITES["youtube"].format(q=urllib.parse.quote_plus(query)), browser)
    return f"Opened YouTube results for '{query}'{where}."


def register(reg: Registry) -> None:
    reg.tool("type_text", "Type text into the focused window on the laptop.",
             params({"text": {"type": "string"}}, ["text"]), guard_when_tainted=True, direct=True)(type_text)
    reg.tool("hotkey", "Press a keyboard shortcut on the laptop, e.g. 'ctrl+s', 'alt+tab', 'win+d'.",
             params({"keys": {"type": "string"}}, ["keys"]), guard_when_tainted=True, direct=True)(hotkey)
    reg.tool("take_screenshot", "Take a screenshot of the laptop screen and save it to the gallery.", direct=True)(take_screenshot)
    reg.tool("read_screen", "Look at the laptop screen and answer a question about it.",
             params({"question": {"type": "string"}}, ["question"]), untrusted_output=True)(read_screen)
    browser = {"type": "string", "description": "chrome, edge, firefox, brave; empty = default browser"}
    reg.tool("open_url", "Open a website on the laptop, optionally in a specific browser.",
             params({"url": {"type": "string"}, "browser": browser}, ["url"]), guard_when_tainted=True,
             direct=True)(open_url)
    reg.tool("web_search", "Open a Google search on the laptop for the user to look at (you don't see the results; "
             "to answer a question yourself use search_internet).",
             params({"query": {"type": "string"}, "browser": browser}, ["query"]), guard_when_tainted=True,
             direct=True)(web_search)
    reg.tool("search_site", "Open a search on a website on the laptop: youtube, google, images, maps, amazon, flipkart, "
             "wikipedia, github, reddit, spotify, gmail, drive, linkedin, instagram, netflix, chatgpt, perplexity.",
             params({"site": {"type": "string"}, "query": {"type": "string"}, "browser": browser}, ["site", "query"]),
             guard_when_tainted=True, direct=True)(search_site)
    reg.tool("play_media", "Play a song, video or playlist on the laptop: service youtube (default; starts the top "
             "result), youtube music or spotify.",
             params({"query": {"type": "string"}, "service": {"type": "string",
                                                              "enum": ["youtube", "youtube music", "spotify"]},
                     "browser": browser}, ["query"]), guard_when_tainted=True, direct=True)(play_media)
