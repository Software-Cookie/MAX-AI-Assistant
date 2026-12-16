"""How other devices reach this laptop: the Tailscale name (preferred) or the LAN address."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_cache: tuple[float, str | None] = (0.0, None)


def _exe() -> str:
    if sys.platform == "win32" and os.path.exists(r"C:\Program Files\Tailscale\tailscale.exe"):
        return r"C:\Program Files\Tailscale\tailscale.exe"
    return "tailscale"


def _ts(*args: str, timeout: float = 8) -> subprocess.CompletedProcess[str]:
    return subprocess.run([_exe(), *args], capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)


def tailscale_host() -> str | None:
    """This laptop's MagicDNS name, e.g. 'laptop.tail1234.ts.net' (None when Tailscale isn't running)."""
    global _cache
    if time.time() - _cache[0] < 300:
        return _cache[1]
    name = None
    try:
        out = _ts("status", "--json")
        name = json.loads(out.stdout).get("Self", {}).get("DNSName", "").rstrip(".") or None
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        name = None
    _cache = (time.time(), name)
    return name


def lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))   # no packet is sent; this just picks the outgoing interface
            ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def tailscale_serving(port: int) -> bool:
    """True when `tailscale serve` forwards this tailnet's HTTPS address to MAX's port."""
    try:
        out = _ts("serve", "status", "--json")
    except (OSError, subprocess.TimeoutExpired):
        return False
    return f":{port}" in out.stdout


def ensure_reachable(port: int) -> str | None:
    """Make MAX reachable from the user's own phone/iPad (private to their tailnet, never public).

    Returns None when it is, else one sentence telling the user what to do. Called when the user adds a
    device, which is the moment they ask for this.
    """
    if not tailscale_host():
        return ("Phones and iPads reach MAX through Tailscale, which isn't running on this laptop. Install "
                "Tailscale here and on the phone, sign in to the same account on both, then create the code again.")
    if tailscale_serving(port):
        return None
    out = _start_serve(port)
    if tailscale_serving(port):
        return None
    url = _consent_url(out)
    if url:
        return (f"Tailscale needs your OK once before it can forward to MAX. Open {url} on this laptop, "
                f"sign in and click Enable (this also turns on HTTPS), then create the code again.")
    return (f"Tailscale is on, but it isn't forwarding to MAX yet. Run this once in PowerShell on the laptop: "
            f"tailscale serve --bg {port}   (in the Tailscale admin console, DNS, also turn on HTTPS Certificates).")


def _start_serve(port: int, wait: float = 20) -> str:
    """Run `tailscale serve --bg PORT`. If the tailnet hasn't allowed Serve yet, the command prints a
    consent link and waits for it forever, so read what it printed and stop it."""
    try:
        p = subprocess.Popen([_exe(), "serve", "--bg", str(port)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, creationflags=NO_WINDOW)
    except OSError:
        return ""
    try:
        out, _ = p.communicate(timeout=wait)
        return out or ""
    except subprocess.TimeoutExpired:
        p.kill()
        out, _ = p.communicate()
        return out or ""


def _consent_url(text: str) -> str | None:
    import re
    m = re.search(r"https://login\.tailscale\.com/\S+", text or "")
    return m.group(0) if m else None


def public_base(port: int, bind_host: str = "127.0.0.1") -> str:
    """The address the phone/iPad should use. Tailscale serve gives HTTPS (needed for the mic in browsers).

    MAX listens on 127.0.0.1 by default, so a plain LAN address only works if server.host was changed.
    """
    host = tailscale_host()
    if host:
        return f"https://{host}"
    ip = lan_ip() if bind_host not in ("127.0.0.1", "localhost", "::1") else None
    return f"http://{ip}:{port}" if ip else f"http://127.0.0.1:{port}"


def qr_svg(data: str) -> str:
    import qrcode
    import qrcode.image.svg

    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    return img.to_string(encoding="unicode")
