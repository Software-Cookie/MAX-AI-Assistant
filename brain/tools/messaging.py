"""send_message / save_contact / find_contact: "send hi to Teja", "tell Mom I'm on my way on WhatsApp".

Routing:
  SMS and calls          -> the phone (MAX Android app), which looks the name up in the phone's contacts.
  WhatsApp from a phone  -> that phone's WhatsApp (when the MAX Android app is connected), else the laptop.
  WhatsApp / Telegram / Discord / Slack otherwise -> the app on the laptop.
  Email                  -> a filled-in Gmail draft in the browser.
The contacts book turns "Teja" into a number when it knows one; WhatsApp's own search is used otherwise.
"""
from __future__ import annotations

import asyncio
import re
import sys
from typing import Any

from brain.tools.registry import Registry, ToolContext, ToolFailure, ToolResult, params

ALL_OS = ("win32", "linux", "darwin")
APP_NAMES = {
    "whatsapp": "WhatsApp", "wa": "WhatsApp", "whats app": "WhatsApp", "whatsapp business": "WhatsApp",
    "telegram": "Telegram", "sms": "SMS", "text": "SMS", "message": "SMS", "messages": "SMS",
    "email": "Email", "mail": "Email", "gmail": "Email", "e-mail": "Email",
    "discord": "Discord", "slack": "Slack",
}
APPS = sorted({"whatsapp", "telegram", "sms", "email", "discord", "slack"})


def norm_app(app: str, default: str) -> str:
    a = (app or "").lower().strip()
    a = {"whatsapp business": "whatsapp", "wa": "whatsapp", "whats app": "whatsapp", "text": "sms",
         "messages": "sms", "message": "sms", "mail": "email", "gmail": "email", "e-mail": "email"}.get(a, a)
    return a if a in APPS else default


def _label(app: str) -> str:
    return APP_NAMES.get(app, app.title())


async def send_message(contact: str, text: str, ctx: ToolContext, app: str = "", device: str = "") -> ToolResult:
    from brain.memory.contacts import international

    svc = ctx.services
    cfg = svc.cfg.messaging
    app = norm_app(app, cfg.default_app)
    contact = re.sub(r"^(?:to\s+)?(?:my\s+)?", "", contact.strip(), flags=re.I).strip(" .,'\"")
    text = text.strip()
    if not contact:
        raise ToolFailure("Who should I send it to?")
    if not text:
        raise ToolFailure(f"What should I say to {contact}?")

    phone_like = bool(re.fullmatch(r"\+?[\d\s().-]{7,20}", contact))
    match = None if phone_like else svc.contacts.resolve(contact)
    person = match.contact if match else None
    name = person.name if person else contact
    number = (person.phone if person else "") or (contact if phone_like else "")
    email = (person.email if person else "") or (contact if "@" in contact else "")

    # Ask first when the name could mean two people (or the user wants every message confirmed).
    tool = svc.registry.tools["send_message"]
    unsure = bool(match and match.contact and match.ambiguous)
    if cfg.confirm == "always" or (cfg.confirm == "ambiguous" and unsure):
        others = ""
        if match and len(match.candidates) > 1:
            others = " (or " + ", ".join(c.name for c in match.candidates[1:3]) + "?)"
        if not await ctx.ask(tool, f'Send "{text}" to {name}{others} on {_label(app)}'):
            return ToolResult(False, "The user did not confirm, so the message was NOT sent.")

    # --- where to send from ----------------------------------------------------
    hub = svc.hub
    want_phone = device.lower() in ("phone", "android", "mobile") or app == "sms"
    from_phone = ctx.platform == "android"
    phone = None
    if want_phone or (from_phone and app == "whatsapp"):
        requester = next((s for s in hub.clients if s.device == ctx.device), None)
        phone = hub.find("phone", requester)
        if phone is not None and phone.kind != "android-app":
            phone = None if not want_phone else phone
    if want_phone and phone is None:
        raise ToolFailure("SMS goes through your phone, and it isn't connected. Open the MAX app on the phone.")

    if phone is not None:
        if phone.kind != "android-app":
            raise ToolFailure("Sending messages from the phone needs the MAX Android app (the browser version "
                              "can't). Install it from the laptop: open /download on the phone.")
        ok, msg = await svc.device_request(phone, {"kind": "sms" if app == "sms" else "whatsapp", "target": name,
                                                   "number": number, "text": text,
                                                   "cc": cfg.default_country_code}, timeout=30)
        if not ok:
            raise ToolFailure(msg)
        if person:
            svc.contacts.mark_used(person.id)
        return ToolResult(True, msg or f'Sent "{text}" to {name} from your phone.')

    # --- laptop apps -----------------------------------------------------------------
    if sys.platform != "win32":
        raise ToolFailure("Sending from the laptop is only implemented on Windows; connect the phone app.")
    from brain.tools.windows import chat_apps

    def run() -> str:
        from brain.tools.registry import _call_in_thread

        if app == "whatsapp":
            wa_number = international(number, cfg.default_country_code) if number else ""
            return _call_in_thread(chat_apps.whatsapp_send, {"text": text, "name": name, "phone": wa_number})
        if app == "telegram":
            return _call_in_thread(chat_apps.telegram_send, {"name": name, "text": text})
        if app == "discord":
            return _call_in_thread(chat_apps.discord_send, {"name": name, "text": text})
        if app == "slack":
            return _call_in_thread(chat_apps.slack_send, {"name": name, "text": text})
        if app == "email":
            if not email:
                raise ToolFailure(f"I don't have an email address for {name}. Tell me it and I'll save it.")
            subject = text.split(".")[0][:60]
            return chat_apps.email_draft(email, subject, text)
        raise ToolFailure(f"I can't send {app} messages from the laptop.")

    async with _ui_lock(svc):
        msg = await asyncio.to_thread(run)
    if person:
        svc.contacts.mark_used(person.id)
    return ToolResult(True, msg)


def _ui_lock(svc: Any) -> asyncio.Lock:
    """One UI-driving action at a time: two of them typing into windows at once would mix up keystrokes."""
    lock = getattr(svc, "_ui_lock", None)
    if lock is None:
        lock = svc._ui_lock = asyncio.Lock()
    return lock


async def save_contact(name: str, ctx: ToolContext, phone: str = "", email: str = "", nickname: str = "") -> str:
    if not (phone or email or nickname):
        raise ToolFailure("Give a phone number, email or nickname to save.")
    c = ctx.services.contacts.upsert(name, phone, email, [nickname] if nickname else [])
    bits = [b for b in (c.phone, c.email) if b]
    return f"Saved {c.name}" + (f" ({', '.join(bits)})" if bits else "") + "."


async def find_contact(name: str, ctx: ToolContext) -> dict:
    hits = ctx.services.contacts.find(name, limit=5)
    if not hits:
        return {"found": [], "note": f"No contact like '{name}'. WhatsApp's own search can still find them."}
    return {"found": [{"name": c.name, "phone": c.phone, "email": c.email, "match": round(s, 2)} for s, c in hits]}


def register(reg: Registry) -> None:
    reg.tool("send_message",
             "Send a message to a person by name or number. app: whatsapp (default), telegram, sms, email, discord, "
             "slack. device: 'phone' to send from the phone. Opens the app by itself.",
             params({"contact": {"type": "string", "description": "name as the user said it, or a number"},
                     "text": {"type": "string", "description": "the message, in the user's words"},
                     "app": {"type": "string", "enum": APPS},
                     "device": {"type": "string", "enum": ["", "laptop", "phone"]}}, ["contact", "text"]),
             os=ALL_OS, guard_when_tainted=True, direct=True,
             summary=lambda a: f'Send "{a.get("text", "")}" to {a.get("contact", "")} on '
                               f'{_label(norm_app(a.get("app", ""), "whatsapp"))}')(send_message)
    reg.tool("save_contact", "Save or update a contact's phone number, email or nickname.",
             params({"name": {"type": "string"}, "phone": {"type": "string"}, "email": {"type": "string"},
                     "nickname": {"type": "string", "description": "e.g. Mom, Amma, boss"}}, ["name"]),
             os=ALL_OS, guard_when_tainted=True, direct=True)(save_contact)
    reg.tool("find_contact", "Look up a contact's number or email by name.",
             params({"name": {"type": "string"}}, ["name"]), os=ALL_OS)(find_contact)
