"""How phones reach MAX: Tailscale serve is switched on when the user adds a device; a clear message otherwise."""
import subprocess

from brain.core import net


def _fake_ts(serving: list[bool], calls: list[tuple[str, ...]]):
    def run(*args: str, timeout: float = 8) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if args[:2] == ("serve", "--bg"):
            serving[0] = True
            return subprocess.CompletedProcess(args, 0, "", "")
        out = '{"Web":{"laptop.ts.net:443":{"Handlers":{"/":{"Proxy":"http://127.0.0.1:8765"}}}}}' if serving[0] else "{}"
        return subprocess.CompletedProcess(args, 0, out, "")
    return run


def test_no_tailscale_explains_what_to_install(monkeypatch):
    monkeypatch.setattr(net, "tailscale_host", lambda: None)
    problem = net.ensure_reachable(8765)
    assert problem and "Install Tailscale" in problem
    assert net.public_base(8765) == "http://127.0.0.1:8765"      # no LAN link: MAX only listens on 127.0.0.1


def test_tailscale_serve_is_switched_on_when_pairing(monkeypatch):
    calls: list[tuple[str, ...]] = []
    serving = [False]
    monkeypatch.setattr(net, "tailscale_host", lambda: "laptop.tail0.ts.net")
    monkeypatch.setattr(net, "_ts", _fake_ts(serving, calls))

    def start(port: int) -> str:
        calls.append(("serve", "--bg", str(port)))
        serving[0] = True
        return ""
    monkeypatch.setattr(net, "_start_serve", start)
    assert net.ensure_reachable(8765) is None
    assert ("serve", "--bg", "8765") in calls
    calls.clear()
    assert net.ensure_reachable(8765) is None and calls == [("serve", "status", "--json")]   # already on
    assert net.public_base(8765) == "https://laptop.tail0.ts.net"


def test_serve_failure_gives_the_command(monkeypatch):
    monkeypatch.setattr(net, "tailscale_host", lambda: "laptop.tail0.ts.net")

    monkeypatch.setattr(net, "_ts", lambda *a, timeout=8: subprocess.CompletedProcess(a, 0, "{}", ""))
    monkeypatch.setattr(net, "_start_serve", lambda port: "")
    problem = net.ensure_reachable(8765)
    assert problem and "tailscale serve --bg 8765" in problem


def test_serve_not_allowed_yet_gives_the_consent_link(monkeypatch):
    monkeypatch.setattr(net, "tailscale_host", lambda: "laptop.tail0.ts.net")
    monkeypatch.setattr(net, "_ts", lambda *a, timeout=8: subprocess.CompletedProcess(a, 0, "{}", ""))
    printed = "Serve is not enabled on your tailnet.\nTo enable, visit:\n\n   https://login.tailscale.com/f/serve?node=abc\n"
    monkeypatch.setattr(net, "_start_serve", lambda port: printed)
    problem = net.ensure_reachable(8765)
    assert problem and "https://login.tailscale.com/f/serve?node=abc" in problem
