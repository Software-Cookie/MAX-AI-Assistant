"""Actions on the user's phone or iPad, from any device ("open Instagram on my phone" said to the laptop).

The MAX Android app (apps/android) does them natively: it opens any installed app, calls, sends SMS and
WhatsApp messages (through its accessibility service), sets alarms and timers, controls the torch and media,
and answers with what happened. A phone or iPad using the web app gets an app link instead (the browser shows
it as a button), and the iPad can run Apple Shortcuts.
"""
from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING

from brain.tools.matching import norm
from brain.tools.registry import Registry, ToolContext, ToolFailure, params

if TYPE_CHECKING:
    from brain.core.session import Session

ALL_OS = ("win32", "linux", "darwin")

# For phones/iPads WITHOUT the native app (browser tab): app links the browser can open.
ANDROID_LINKS = {
    "youtube": "https://www.youtube.com/", "youtube music": "https://music.youtube.com/",
    "whatsapp": "whatsapp://send", "spotify": "spotify:", "maps": "geo:0,0?q=", "google maps": "geo:0,0?q=",
    "gmail": "googlegmail:///", "instagram": "instagram://app", "telegram": "tg://", "phone": "tel:",
    "dialer": "tel:", "messages": "sms:", "play store": "market://search?q=",
    "chrome": "googlechrome://navigate?url=about:blank", "twitter": "twitter://", "x": "twitter://",
    "netflix": "nflx://", "settings": "intent:#Intent;action=android.settings.SETTINGS;end",
}
IOS_LINKS = {
    "music": "music://", "apple music": "music://", "youtube": "youtube://", "spotify": "spotify:",
    "maps": "maps://", "shortcuts": "shortcuts://", "mail": "mailto:", "facetime": "facetime://",
    "notes": "mobilenotes://", "calendar": "calshow://", "photos": "photos-redirect://", "whatsapp": "whatsapp://",
    "telegram": "tg://", "instagram": "instagram://app", "files": "shareddocuments://", "safari": "x-web-search://",
    "netflix": "nflx://", "messages": "sms:", "podcasts": "podcasts://", "books": "ibooks://",
}
ACTIONS = ["open_app", "call", "sms", "whatsapp", "alarm", "timer", "torch_on", "torch_off", "open_url",
           "play_music", "media", "volume", "ring", "click", "type", "back", "home", "shortcut", "share"]
LABEL = {"android": "phone", "ios": "iPad"}


def pick_device(ctx: ToolContext, device: str = "") -> "Session":
    hub = ctx.services.hub
    requester = next((s for s in hub.clients if s.device == ctx.device), None)
    s = hub.find(device, requester)
    if s is None:
        what = {"ipad": "iPad", "ios": "iPad"}.get(device.lower(), "phone")
        raise ToolFailure(f"Your {what} isn't connected to MAX right now. Open the MAX app on it and try again.")
    return s


async def _link(s: "Session", url: str, label: str) -> None:
    await s.emit_raw({"type": "client_action", "action": {"kind": "open_url", "url": url, "label": label}})


async def _web_fallback(s: "Session", action: str, target: str, text: str, ctx: ToolContext) -> str:
    """Phone/iPad running the browser app: only app links, the torch and sharing are possible."""
    ios = s.platform == "ios"
    where = LABEL.get(s.platform, s.device)
    if action == "open_app":
        url = (IOS_LINKS if ios else ANDROID_LINKS).get(norm(target))
        if url is None:
            raise ToolFailure(f"The {where} is using the browser version of MAX, which can only open: "
                              f"{', '.join(sorted(IOS_LINKS if ios else ANDROID_LINKS))}. Install the MAX app "
                              f"for full control." if not ios else
                              f"iPadOS only lets me open apps that have links: {', '.join(sorted(IOS_LINKS))}.")
        if text and url.endswith("q="):
            url += urllib.parse.quote(text)
        await _link(s, url, f"Open {target}")
        return f"Sent 'open {target}' to your {where}; tap the button there."
    if action == "call":
        digits = "".join(c for c in target if c.isdigit() or c == "+")
        if len(digits) < 3:
            raise ToolFailure("I need a phone number to call from the browser app.")
        await _link(s, f"tel:{digits}", f"Call {target}")
        return f"Dialer ready on your {where}; tap Call."
    if action == "sms":
        digits = "".join(c for c in target if c.isdigit() or c == "+")
        await _link(s, f"sms:{digits}{'&' if ios else '?'}body={urllib.parse.quote(text)}", f"Text {target}")
        return f"Message ready on your {where}; tap Send."
    if action == "open_url":
        await _link(s, target if "://" in target else "https://" + target, "Open link")
        return f"Link sent to your {where}."
    if action in ("torch_on", "torch_off") and not ios:
        await s.emit_raw({"type": "client_action", "action": {"kind": "torch", "on": action == "torch_on",
                                                              "label": "Flashlight"}})
        return f"Flashlight {'on' if action == 'torch_on' else 'off'}."
    if action == "shortcut" and ios:
        url = "shortcuts://run-shortcut?name=" + urllib.parse.quote(target)
        if text:
            url += "&input=text&text=" + urllib.parse.quote(text)
        await _link(s, url, f"Run '{target}'")
        return f"Asked the iPad to run the '{target}' shortcut."
    if action in ("timer", "alarm", "whatsapp") and ios:
        name = {"timer": "Max Timer", "alarm": "Max Alarm", "whatsapp": "Max Message"}[action]
        payload = text if action != "whatsapp" else f"{target}|{text}"
        url = ("shortcuts://run-shortcut?name=" + urllib.parse.quote(name) + "&input=text&text="
               + urllib.parse.quote(payload))
        await _link(s, url, name)
        return f"Asked the iPad to run the '{name}' shortcut."
    if action == "share":
        p = ctx.services.jobs.find_image(target)
        if p is None:
            raise ToolFailure("No such image in the gallery.")
        await s.emit_raw({"type": "client_action", "action": {"kind": "share", "url": f"/media/images/{p.name}",
                                                              "label": f"Share {p.name}"}})
        return "Share sheet ready."
    raise ToolFailure(f"That needs the MAX app on your {where} (the browser version can't do '{action}').")


async def phone_action(action: str, ctx: ToolContext, target: str = "", text: str = "", device: str = "") -> str:
    s = pick_device(ctx, device)
    if action in ("call", "sms", "whatsapp") and target and not any(ch.isdigit() for ch in target):
        c = ctx.services.contacts.resolve(target).contact  # the phone also looks names up in its own contacts
        number = c.phone if c and c.phone else ""
    else:
        number = ""
    if s.kind == "android-app":
        ok, msg = await ctx.services.device_request(
            s, {"kind": action, "target": target, "number": number, "text": text,
                "cc": ctx.services.cfg.messaging.default_country_code})
        if not ok:
            raise ToolFailure(msg)
        return msg
    return await _web_fallback(s, action, number or target, text, ctx)


def register(reg: Registry) -> None:
    reg.tool("phone_action",
             "Do something on the user's phone or iPad, from any device. action: open_app (target=app name), "
             "call/sms/whatsapp (target=contact name or number, text=message), alarm (text='07:30 label'), "
             "timer (text=seconds), torch_on/off, open_url, play_music (text=query), media (text=play_pause/next/"
             "previous), volume (text=0-100), ring (find my phone), click (text=button label), type, back, home, "
             "shortcut (iPad), share (target=gallery image). device: 'phone' or 'ipad' (empty = the one in use, "
             "else the phone).",
             params({"action": {"type": "string", "enum": ACTIONS}, "target": {"type": "string"},
                     "text": {"type": "string"}, "device": {"type": "string"}}, ["action"]),
             os=ALL_OS, guard_when_tainted=True, direct=True,
             summary=lambda a: f"{a.get('action')} {a.get('target', '')} on your {a.get('device') or 'phone'}")(
        phone_action)
