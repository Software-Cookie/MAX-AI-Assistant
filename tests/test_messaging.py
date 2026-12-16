"""Contacts, message routing (laptop app vs phone) and MAX's own timers."""
import asyncio
import sqlite3
import sys
import threading
import types
from datetime import datetime

import pytest

from brain.memory.contacts import Contacts, international, parse_vcf
from brain.tools.registry import ToolContext
from brain.tools.reminders import Timers, next_time, spoken_duration


@pytest.fixture()
def book():
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row   # as brain.memory.store sets it
    c = Contacts(db, threading.RLock())
    c.upsert("Teja Sai", phone="98480 12345")
    c.upsert("Krishna Kumar", phone="+1 415 555 0100")
    c.upsert("Mom", phone="9000000001", aliases=["Amma"])
    return c


def test_contact_matching(book):
    assert book.resolve("Teja").contact.name == "Teja Sai"
    assert book.resolve("theja").contact.name == "Teja Sai"      # speech-to-text spelling
    assert book.resolve("krisna").contact.name == "Krishna Kumar"
    assert book.resolve("amma").contact.name == "Mom"
    assert book.resolve("Zed").contact is None
    assert international("98480 12345", "91") == "919848012345"
    assert international("+1 415 555 0100", "91") == "14155550100"


def test_vcard_import(book):
    rows = parse_vcf("BEGIN:VCARD\nVERSION:3.0\nFN:Ravi Teja\nTEL;TYPE=CELL:+91 99999 11111\nEND:VCARD\n")
    assert rows and rows[0]["name"] == "Ravi Teja" and "99999" in rows[0]["phones"][0]
    assert book.bulk(rows, source="vcard") == 1
    assert book.resolve("ravi teja").contact.phone


class FakeSession:
    def __init__(self, device, platform, kind="web"):
        import time

        self.device, self.platform, self.kind, self.caps, self.connected = device, platform, kind, set(), time.time()


def _svc(cfg, book, *sessions):
    from brain.core.app import Hub
    from brain.tools import build_registry

    hub = Hub()
    hub.clients.update(sessions)
    calls = []

    async def device_request(session, action, timeout=25):
        calls.append((session.device, action))
        return True, f"Sent from {session.device}."

    reg = build_registry(cfg)
    svc = types.SimpleNamespace(hub=hub, device_request=device_request, contacts=book, cfg=cfg, registry=reg,
                                jobs=None)
    return reg, svc, calls


async def test_sms_goes_to_the_phone_app(cfg, book):
    phone = FakeSession("pixel", "android", kind="android-app")
    reg, svc, calls = _svc(cfg, book, phone)
    res = await reg.execute("send_message", {"contact": "teja", "text": "hi", "app": "sms"},
                            ToolContext(device="laptop", services=svc), None)
    assert res.ok, res.content
    assert calls == [("pixel", {"kind": "sms", "target": "Teja Sai", "number": "9848012345", "text": "hi",
                                "cc": ""})]


async def test_sms_without_phone_explains(cfg, book):
    reg, svc, _ = _svc(cfg, book)
    res = await reg.execute("send_message", {"contact": "teja", "text": "hi", "app": "sms"},
                            ToolContext(device="laptop", services=svc), None)
    assert not res.ok and "phone" in res.content.lower()


@pytest.mark.skipif(sys.platform != "win32", reason="laptop chat apps are Windows-only")
async def test_whatsapp_on_laptop_uses_the_saved_number(cfg, book, monkeypatch):
    from brain.tools.windows import chat_apps

    seen = {}

    def fake_send(text, name="", phone=""):
        seen.update(text=text, name=name, phone=phone)
        return f'Sent "{text}" to {name} on WhatsApp.'

    monkeypatch.setattr(chat_apps, "whatsapp_send", fake_send)
    cfg.messaging.default_country_code = "91"
    reg, svc, calls = _svc(cfg, book)
    res = await reg.execute("send_message", {"contact": "Teja", "text": "hi"},
                            ToolContext(device="laptop", services=svc), None)
    assert res.ok and res.content == 'Sent "hi" to Teja Sai on WhatsApp.'
    assert seen == {"text": "hi", "name": "Teja Sai", "phone": "919848012345"} and calls == []


def test_time_helpers():
    now = datetime(2026, 12, 16, 20, 0)
    assert next_time("6:30 am", now) == datetime(2026, 12, 17, 6, 30)
    assert next_time("21:15", now) == datetime(2026, 12, 16, 21, 15)
    assert spoken_duration(600) == "10 minutes"
    assert spoken_duration(3720) == "1 hour and 2 minutes"


async def test_timers_fire_and_persist(tmp_path):
    said = []

    async def announce(device, text):
        said.append((device, text))

    t = Timers(tmp_path / "timers.json", announce)
    t.add(0.05, "tea", "laptop", "timer")
    t.add(60, "call mom", "phone", "reminder")
    assert (tmp_path / "timers.json").exists()
    await asyncio.sleep(0.2)
    assert said == [("laptop", "Your tea timer is done.")]
    assert len(t.items) == 1
    t2 = Timers(tmp_path / "timers.json", announce)   # a restart keeps the pending reminder
    t2.load()
    assert [x.label for x in t2.items.values()] == ["call mom"]
    assert len(t2.cancel("all")) == 1 and not t2.items
    t.stop()
