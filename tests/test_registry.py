import json

import pytest

from brain.tools.registry import CONFIRM, AuditLog, Registry, ToolContext, ToolFailure, coerce_args, params


@pytest.fixture
def reg(tmp_path):
    r = Registry(AuditLog(tmp_path / "audit.jsonl"))
    r.tool("add", "add numbers", params({"a": {"type": "integer"}, "b": {"type": "integer"}}, ["a", "b"]),
           os=("win32", "linux", "darwin"))(lambda a, b: a + b)
    r.tool("wipe", "dangerous", params({"what": {"type": "string"}}, ["what"]), risk=CONFIRM,
           os=("win32", "linux", "darwin"), summary=lambda a: f"Wipe {a['what']}")(lambda what: f"wiped {what}")

    def boom():
        raise RuntimeError("kaput")

    r.tool("boom", "crashes", os=("win32", "linux", "darwin"))(boom)

    def nope():
        raise ToolFailure("not today")

    r.tool("nope", "fails", os=("win32", "linux", "darwin"))(nope)
    return r


def test_coerce_args():
    s = params({"n": {"type": "integer"}, "on": {"type": "boolean"}, "m": {"type": "string", "enum": ["a", "b"]}}, ["n"])
    assert coerce_args(s, {"n": "42", "on": "yes", "junk": 1}) == {"n": 42, "on": True}
    with pytest.raises(ToolFailure):
        coerce_args(s, {})
    with pytest.raises(ToolFailure):
        coerce_args(s, {"n": 1, "m": "z"})


async def test_safe_tool_runs_and_is_audited(reg, tmp_path):
    res = await reg.execute("add", {"a": 2, "b": "3"}, ToolContext(device="phone"), None)
    assert res.ok and res.content == "5"
    entry = json.loads((tmp_path / "audit.jsonl").read_text().splitlines()[-1])
    assert entry["tool"] == "add" and entry["device"] == "phone" and entry["outcome"] == "ok"


async def test_confirm_required(reg):
    asked = []

    async def deny(tool, args, summary):
        asked.append(summary)
        return False

    async def allow(tool, args, summary):
        return True

    res = await reg.execute("wipe", {"what": "disk"}, ToolContext(), deny)
    assert not res.ok and "NOT performed" in res.content and asked == ["Wipe disk"]
    res = await reg.execute("wipe", {"what": "disk"}, ToolContext(), None)  # no way to confirm -> refuse
    assert not res.ok
    res = await reg.execute("wipe", {"what": "disk"}, ToolContext(), allow)
    assert res.ok and res.content == "wiped disk"


async def test_failures_are_contained(reg):
    assert (await reg.execute("boom", {}, ToolContext(), None)).content.startswith("Tool error: RuntimeError")
    assert (await reg.execute("nope", {}, ToolContext(), None)).content == "not today"
    assert not (await reg.execute("does_not_exist", {}, ToolContext(), None)).ok


def test_tool_lists_and_risks(cfg):
    from brain.tools import build_registry

    r = build_registry(cfg)
    laptop = {t.name for t in r.available(ToolContext(platform="windows"))}
    phone = {t.name for t in r.available(ToolContext(platform="android"))}
    # phone_action and send_message work from every device (the laptop can drive the phone)
    assert {"phone_action", "send_message", "remember"} <= laptop and "phone_action" in phone
    risky = {t.name for t in r.tools.values() if t.risk == CONFIRM}
    for name in ("delete_file", "move_file", "run_shell"):
        assert name in risky or name not in r.tools
    if "power" in r.tools:
        p = r.tools["power"]
        assert [p.risk_for({"action": a}) for a in ("lock", "sleep", "shutdown", "restart", "cancel_shutdown")] == [
            "safe", CONFIRM, CONFIRM, CONFIRM, "safe"]
    # same list for every device (prompt cache), but execution is still per-device
    assert r.stable_schemas() == r.stable_schemas()


class FakeSession:
    def __init__(self, device, platform, kind="web"):
        import time

        self.device, self.platform, self.kind, self.caps, self.connected = device, platform, kind, set(), time.time()
        self.sent = []

    async def emit_raw(self, msg):
        self.sent.append(msg)


def _services(*sessions, answer=(True, "Opened Instagram.")):
    import types

    from brain.core.app import Hub

    hub = Hub()
    hub.clients.update(sessions)
    calls = []

    async def device_request(session, action, timeout=25):
        calls.append((session.device, action))
        return answer

    contacts = types.SimpleNamespace(resolve=lambda q: types.SimpleNamespace(contact=None))
    cfg = types.SimpleNamespace(messaging=types.SimpleNamespace(default_country_code="91"))
    return types.SimpleNamespace(hub=hub, device_request=device_request, contacts=contacts, jobs=None,
                                 cfg=cfg), calls


async def test_phone_action_from_laptop_reaches_the_phone(cfg):
    from brain.tools import build_registry

    r = build_registry(cfg)
    phone = FakeSession("phone", "android")
    svc, _ = _services(phone)
    res = await r.execute("phone_action", {"action": "torch_on"}, ToolContext(device="laptop", platform="windows",
                                                                            services=svc), None)
    assert res.ok and phone.sent[0]["action"]["kind"] == "torch"


async def test_phone_action_uses_native_app_and_reports_missing_device(cfg):
    from brain.tools import build_registry

    r = build_registry(cfg)
    app_phone = FakeSession("pixel", "android", kind="android-app")
    browser_phone = FakeSession("old-phone", "android")
    svc, calls = _services(browser_phone, app_phone)
    res = await r.execute("phone_action", {"action": "open_app", "target": "Instagram"},
                          ToolContext(device="laptop", platform="windows", services=svc), None)
    assert res.ok and res.content == "Opened Instagram."
    assert calls == [("pixel", {"kind": "open_app", "target": "Instagram", "number": "", "text": "",
                                "cc": "91"})]

    ipad = FakeSession("ipad", "ios")
    svc, _ = _services(ipad)
    res = await r.execute("phone_action", {"action": "shortcut", "target": "Max Timer", "text": "10", "device": "ipad"},
                          ToolContext(device="laptop", platform="windows", services=svc), None)
    assert res.ok and ipad.sent[-1]["action"]["url"] == "shortcuts://run-shortcut?name=Max%20Timer&input=text&text=10"

    svc, _ = _services()
    res = await r.execute("phone_action", {"action": "open_app", "target": "YouTube"},
                          ToolContext(device="laptop", platform="windows", services=svc), None)
    assert not res.ok and "isn't connected" in res.content
