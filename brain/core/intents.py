"""Deterministic parser for common laptop commands.

"open VS Code and set volume to 30" runs instantly and reliably without the LLM.
If ANY clause isn't recognised (or names an app/window that doesn't exist) the whole
request goes to the LLM instead, so this can only make things faster, never wrong-er.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

Check = Callable[[str], bool]


@dataclass
class Intent:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)


_LEAD = re.compile(r"^(?:(?:hey|hi|ok|okay)\s+)?(?:max\b[\s,]*)?(?:please\s+|can you\s+|could you\s+|would you\s+|will you\s+)*",
                   re.I)
_SPLIT = re.compile(r"\s*(?:,\s*(?:and\s+)?(?:then\s+)?|\s+and\s+then\s+|\s+and\s+|\s+then\s+|;\s*)\s*", re.I)
_PCT = r"(?:\s*%|\s+percent)?"
_NUM = r"(\d{1,3})"
_BAD_APP_WORDS = re.compile(
    r"\b(file|folder|document|website|site|url|link|tab|image|photo|picture|chat|conversation|email|mail|"
    r"timer|alarm|reminder|note|game of|door|window of)\b|https?:|www\.|[\\/]|\.\w{2,4}$", re.I)

RULES: list[tuple[re.Pattern[str], Callable[[re.Match[str]], Intent]]] = []


def rule(pattern: str):
    def deco(fn: Callable[[re.Match[str]], Intent]):
        RULES.append((re.compile(pattern, re.I), fn))
        return fn
    return deco


def _int(s: str | None, default: int) -> int:
    return int(s) if s else default


# volume
rule(rf"^(?:set|change|put|turn)?\s*(?:the\s+)?(?:volume|sound)(?:\s+level)?\s+(?:to|at)\s+{_NUM}{_PCT}$")(
    lambda m: Intent("set_volume", {"level": int(m.group(1))}))
rule(rf"^(?:volume|sound)\s+{_NUM}{_PCT}$")(lambda m: Intent("set_volume", {"level": int(m.group(1))}))
rule(rf"^(?:turn|bring)\s+(?:the\s+)?(?:volume|sound)\s+(up|down)(?:\s+by\s+{_NUM}{_PCT})?$")(
    lambda m: Intent("set_volume", {"change": _int(m.group(2), 10) * (1 if m.group(1).lower() == "up" else -1)}))
rule(rf"^(?:turn|bring)\s+(up|down)\s+(?:the\s+)?(?:volume|sound)(?:\s+by\s+{_NUM}{_PCT})?$")(
    lambda m: Intent("set_volume", {"change": _int(m.group(2), 10) * (1 if m.group(1).lower() == "up" else -1)}))
rule(rf"^(?:volume|sound)\s+(up|down)(?:\s+by\s+{_NUM}{_PCT})?$")(
    lambda m: Intent("set_volume", {"change": _int(m.group(2), 10) * (1 if m.group(1).lower() == "up" else -1)}))
rule(r"^(?:make it\s+)?(louder|quieter|softer)$")(
    lambda m: Intent("set_volume", {"change": 10 if m.group(1).lower() == "louder" else -10}))
rule(r"^(?:mute|silence)(?:\s+(?:the\s+)?(?:sound|audio|volume|laptop|computer|speakers?))?$")(
    lambda m: Intent("set_volume", {"mute": True}))
rule(r"^unmute(?:\s+(?:the\s+)?(?:sound|audio|volume|laptop|computer|speakers?))?$")(
    lambda m: Intent("set_volume", {"mute": False}))
# brightness
rule(rf"^(?:set|change|put|turn)?\s*(?:the\s+)?(?:screen\s+)?brightness\s+(?:to|at)\s+{_NUM}{_PCT}$")(
    lambda m: Intent("set_brightness", {"level": int(m.group(1))}))
rule(rf"^(?:turn|bring)\s+(?:the\s+)?(?:screen\s+)?brightness\s+(up|down)(?:\s+by\s+{_NUM}{_PCT})?$")(
    lambda m: Intent("set_brightness", {"change": _int(m.group(2), 20) * (1 if m.group(1).lower() == "up" else -1)}))
rule(rf"^(?:screen\s+)?brightness\s+(up|down)(?:\s+by\s+{_NUM}{_PCT})?$")(
    lambda m: Intent("set_brightness", {"change": _int(m.group(2), 20) * (1 if m.group(1).lower() == "up" else -1)}))
rule(r"^(dim|brighten)\s+(?:the\s+)?(?:screen|display)$")(
    lambda m: Intent("set_brightness", {"change": -20 if m.group(1).lower() == "dim" else 20}))
# media
rule(r"^(?:play|pause|resume|unpause)(?:\s+(?:the\s+)?(?:music|song|media|playback|video|track))?$")(
    lambda m: Intent("media_control", {"action": "play_pause"}))
rule(r"^(?:next|skip)(?:\s+(?:this\s+)?(?:track|song))?$|^(?:play\s+)?(?:the\s+)?next\s+(?:track|song)$")(
    lambda m: Intent("media_control", {"action": "next"}))
rule(r"^(?:previous|last)(?:\s+(?:track|song))?$|^(?:play\s+)?(?:the\s+)?previous\s+(?:track|song)$")(
    lambda m: Intent("media_control", {"action": "previous"}))
rule(r"^stop\s+(?:the\s+)?(?:music|playback|song|video)$")(lambda m: Intent("media_control", {"action": "stop"}))
# screen / power
rule(r"^(?:take|grab|capture)\s+(?:a\s+|me\s+a\s+)?screen\s?shot(?:\s+of\s+(?:the|my)\s+screen)?$|^screen\s?shot$")(
    lambda m: Intent("take_screenshot"))
rule(r"^lock(?:\s+(?:the|my))?(?:\s+(?:laptop|computer|pc|screen|workstation))?$")(lambda m: Intent("power", {"action": "lock"}))
rule(r"^(?:shut\s?down|power\s+off|turn\s+off)(?:\s+(?:the|my))?(?:\s+(?:laptop|computer|pc|system))?$")(
    lambda m: Intent("power", {"action": "shutdown"}))
rule(r"^(?:restart|reboot)(?:\s+(?:the|my))?(?:\s+(?:laptop|computer|pc|system))?$")(lambda m: Intent("power", {"action": "restart"}))
rule(r"^(?:put\s+(?:the\s+|my\s+)?(?:laptop|computer|pc)\s+to\s+sleep|sleep\s+(?:the\s+)?(?:laptop|computer|pc))$")(
    lambda m: Intent("power", {"action": "sleep"}))
rule(r"^cancel\s+(?:the\s+)?(?:shut\s?down|restart|reboot)$")(lambda m: Intent("power", {"action": "cancel_shutdown"}))
# mode (inside a compound command)
rule(r"^(?:go|switch\s+to|turn|change\s+to)\s+(online|offline)(?:\s+mode)?$")(
    lambda m: Intent("set_mode", {"mode": m.group(1).lower()}))

# ---- phone / iPad ("on my phone") ---------------------------------------------
_DEV = r"(?:my\s+|the\s+)?(phone|mobile|android|ipad|tablet)"


def _dev(word: str) -> str:
    return "ipad" if word.lower() in ("ipad", "tablet") else "phone"


rule(rf"^(?:open|launch|start)\s+(?:the\s+|my\s+)?(.+?)\s+(?:app\s+)?on\s+{_DEV}$")(
    lambda m: Intent("phone_action", {"action": "open_app", "target": m.group(1).strip(), "device": _dev(m.group(2))}))
rule(rf"^(?:turn|switch)\s+(on|off)\s+(?:the\s+|my\s+)?(?:flash\s?light|torch)(?:\s+on\s+{_DEV})?$")(
    lambda m: Intent("phone_action", {"action": f"torch_{m.group(1).lower()}", "device": "phone"}))
rule(rf"^(?:turn|switch)\s+(?:the\s+|my\s+)?(?:flash\s?light|torch)\s+(on|off)$")(
    lambda m: Intent("phone_action", {"action": f"torch_{m.group(1).lower()}", "device": "phone"}))
rule(r"^(?:find|ring|locate)\s+my\s+(?:phone|mobile)$")(lambda m: Intent("phone_action", {"action": "ring", "device": "phone"}))
rule(r"^(?:call|dial|ring)\s+(?!me\b|us\b|it\b)([a-z][\w .'-]{0,40}?|\+?[\d\s-]{6,20})(?:\s+on\s+(?:my\s+)?(?:phone|mobile))?$")(
    lambda m: Intent("phone_action", {"action": "call", "target": m.group(1).strip(), "device": "phone"}))


def _timer(m: re.Match[str]) -> Intent:
    n = int(m.group(1))
    unit = m.group(2).lower()
    secs = n * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)
    return Intent("set_timer", {"seconds": secs})


rule(r"^(?:set|start)\s+(?:a\s+)?timer\s+for\s+(\d{1,4})\s*(hours?|hrs?|minutes?|mins?|seconds?|secs?)$")(_timer)
rule(r"^(?:set\s+)?(?:a\s+)?(\d{1,4})[\s-]*(hours?|hrs?|minutes?|mins?|seconds?|secs?)\s+timer$")(_timer)


def _alarm(m: re.Match[str]) -> Intent:
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower().replace(".", "")
    if ap.startswith("p") and h < 12:
        h += 12
    if ap.startswith("a") and h == 12:
        h = 0
    label = (m.group(4) or "").strip()
    return Intent("set_alarm", {"time_of_day": f"{h:02d}:{mi:02d}", **({"label": label} if label else {})})


rule(r"^(?:set|create)\s+(?:an\s+)?alarm\s+(?:for|at)\s+(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?"
     r"(?:\s+(?:to|for|called|named)\s+(.+))?$")(_alarm)
rule(r"^remind\s+me\s+(?:to\s+|about\s+)?(.+?)\s+in\s+(\d{1,4})\s*(hours?|hrs?|minutes?|mins?)$")(
    lambda m: Intent("remind_me", {"text": m.group(1).strip(),
                                   "in_minutes": int(m.group(2)) * (60 if m.group(3).lower().startswith("h") else 1)}))
rule(r"^remind\s+me\s+in\s+(\d{1,4})\s*(hours?|hrs?|minutes?|mins?)\s+(?:to\s+|about\s+)?(.+)$")(
    lambda m: Intent("remind_me", {"text": m.group(3).strip(),
                                   "in_minutes": int(m.group(1)) * (60 if m.group(2).lower().startswith("h") else 1)}))
_CLOCK = r"(\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?)"
rule(rf"^remind\s+me\s+(?:at|by)\s+{_CLOCK}\s+(?:to\s+|about\s+)(.+)$")(
    lambda m: Intent("remind_me", {"text": m.group(2).strip(), "at": m.group(1).strip()}))
rule(rf"^remind\s+me\s+(?:to\s+|about\s+)(.+?)\s+(?:at|by)\s+{_CLOCK}$")(
    lambda m: Intent("remind_me", {"text": m.group(1).strip(), "at": m.group(2).strip()}))
rule(r"^(?:cancel|stop|delete)\s+(?:the\s+|my\s+|all\s+(?:the\s+|my\s+)?)?(timers?|alarms?|reminders?)$")(
    lambda m: Intent("cancel_timer", {"which": m.group(1).lower().rstrip("s")}))
rule(r"^wake\s+me\s+(?:up\s+)?at\s+(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?()$")(_alarm)

# ---- websites, search, play ----------------------------------------------------------
_BROWSER = r"(chrome|google chrome|edge|microsoft edge|firefox|brave|opera)"
_SITES = (r"(youtube music|youtube|google images|images|google maps|maps|google|amazon|flipkart|wikipedia|github|"
          r"reddit|stack ?overflow|spotify|gmail|drive|linkedin|instagram|netflix|chatgpt|perplexity|x|twitter|news)")
rule(rf"^(?:search|look\s+up|find)\s+(?:for\s+)?(.+?)\s+(?:on|in)\s+{_SITES}(?:\s+(?:in|on|using)\s+{_BROWSER})?$")(
    lambda m: Intent("search_site", {"site": _site(m.group(2)), "query": m.group(1).strip(),
                                     **({"browser": m.group(3)} if m.group(3) else {})}))
rule(rf"^(?:search|open)\s+{_SITES}\s+(?:for|and\s+search(?:\s+for)?)\s+(.+?)(?:\s+(?:in|on|using)\s+{_BROWSER})?$")(
    lambda m: Intent("search_site", {"site": _site(m.group(1)), "query": m.group(2).strip(),
                                     **({"browser": m.group(3)} if m.group(3) else {})}))
rule(r"^google\s+(?!chrome\b|maps\b|drive\b|docs\b)(.+)$")(lambda m: Intent("web_search", {"query": m.group(1).strip()}))
rule(r"^(?:play|put\s+on|stream)\s+(.+?)\s+(?:on|in|from)\s+(youtube music|youtube|yt music|spotify)"
     rf"(?:\s+(?:in|on|using)\s+{_BROWSER})?$")(
    lambda m: Intent("play_media", {"query": m.group(1).strip(), "service": m.group(2).lower().replace("yt music", "youtube music"),
                                    **({"browser": m.group(3)} if m.group(3) else {})}))
rule(r"^(?:play|put\s+on)\s+(?!(?:the\s+|some\s+)?(?:music|songs?|media|video|track|playback|it|this|that)$)"
     r"(?!(?:the\s+)?(?:next|previous|last)\b)(.{2,80})$")(
    lambda m: Intent("play_media", {"query": m.group(1).strip()}))
rule(r"^(?:open|go\s+to|visit)\s+((?:https?://)?(?:www\.)?[\w-]+(?:\.[\w-]+)*\.(?:com|in|org|net|io|dev|ai|app|co|me|"
     r"edu|gov|tv|xyz|info|so|gg)(?:/\S*)?)$")(lambda m: Intent("open_url", {"url": _site_url(m.group(1))}))
rule(rf"^(?:open|go\s+to|launch)\s+(.+?)\s+(?:in|on|using|with)\s+{_BROWSER}$")(
    lambda m: Intent("open_url", {"url": _site_url(m.group(1)), "browser": m.group(2)}))

# ---- windows, typing, keys -----------------------------------------------------------
rule(r"^(minimi[sz]e|maximi[sz]e|restore)\s+(?:this|the|this\s+window|the\s+window|it|(?:the\s+)?(.+?)(?:\s+window)?)$")(
    lambda m: Intent("window_control", {"action": m.group(1).lower().replace("mise", "mize"),
                                        **({"name": m.group(2)} if m.group(2) else {})}))
rule(r"^(?:show\s+(?:the\s+)?desktop|minimi[sz]e\s+(?:all|everything)(?:\s+windows)?)$")(
    lambda m: Intent("window_control", {"action": "show_desktop"}))
rule(r"^(?:open\s+)?(?:a\s+)?new\s+tab$")(lambda m: Intent("window_control", {"action": "new_tab"}))
rule(r"^close\s+(?:(?:this|the|current)\s+)?tab$")(lambda m: Intent("window_control", {"action": "close_tab"}))
rule(r"^(?:close\s+(?:this|the\s+current|the)\s+window)$")(lambda m: Intent("window_control", {"action": "close"}))
rule(r"^(?:refresh|reload)(?:\s+(?:the\s+|this\s+)?(?:page|tab))?$")(lambda m: Intent("window_control", {"action": "reload"}))
rule(r"^(?:full\s?screen|go\s+full\s?screen)$")(lambda m: Intent("window_control", {"action": "fullscreen"}))
rule(r"^type\s+(?:out\s+)?[\"“']?(.+?)[\"”']?$")(lambda m: Intent("type_text", {"text": m.group(1)}))
rule(r"^(?:press|hit)\s+((?:(?:ctrl|control|alt|shift|win|windows|cmd)\s*\+?\s*)*(?:enter|return|escape|esc|tab|space|"
     r"backspace|delete|del|up|down|left|right|home|end|page ?up|page ?down|f\d{1,2}|[a-z0-9]))$")(
    lambda m: Intent("hotkey", {"keys": re.sub(r"\s*\+\s*|\s+", "+", m.group(1).strip().lower()).replace("page+", "page")}))

_SITE_ALIASES = {"stack overflow": "stackoverflow", "stackoverflow": "stackoverflow", "google images": "images",
                 "google maps": "maps", "twitter": "x"}


def _site(s: str) -> str:
    s = s.lower().strip()
    return _SITE_ALIASES.get(s, s)


def _site_url(name: str) -> str:
    from urllib.parse import quote_plus

    n = name.lower().strip().removeprefix("the ")
    known = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com",
             "chatgpt": "https://chatgpt.com", "github": "https://github.com", "netflix": "https://www.netflix.com",
             "instagram": "https://www.instagram.com", "whatsapp": "https://web.whatsapp.com",
             "whatsapp web": "https://web.whatsapp.com", "facebook": "https://www.facebook.com",
             "linkedin": "https://www.linkedin.com", "amazon": "https://www.amazon.in", "maps": "https://maps.google.com",
             "google maps": "https://maps.google.com", "drive": "https://drive.google.com", "x": "https://x.com",
             "twitter": "https://x.com", "spotify": "https://open.spotify.com", "reddit": "https://www.reddit.com"}
    if n in known:
        return known[n]
    if re.fullmatch(r"[\w-]+(\.[\w-]+)+(/\S*)?", n):
        return "https://" + n
    return "https://www.google.com/search?q=" + quote_plus(name)


# files and notes
_KINDS = {"pdf": "pdf", "pdfs": "pdf", "photo": "", "photos": "", "picture": "", "pictures": "", "image": "", "images": "",
          "document": "", "documents": "", "doc": "", "docs": "", "file": "", "files": "", "folder": "", "spreadsheet": "",
          "presentation": "", "slides": "", "excel": "xls", "word": "doc", "powerpoint": "ppt"}


def _find(m: re.Match[str]) -> Intent:
    name = m.group(1).strip()
    kind = (m.group(2) or "").lower()
    ext = _KINDS.get(kind, "")
    return Intent("find_file", {"name": f"{name} {ext}".strip()})


rule(r"^(?:find|search\s+for|look\s+for|locate|where(?:'s|\s+is))\s+(?:my\s+|the\s+|a\s+)?(.+?)\s+"
     r"(pdfs?|photos?|pictures?|images?|documents?|docs?|files?|folder|spreadsheet|presentation|slides|excel|word|powerpoint)"
     r"(?:\s+file)?$")(_find)


def _note(m: re.Match[str]) -> Intent:
    title, text = (m.group(1) or "").strip(), m.group(2).strip()
    if not title:
        title = " ".join(text.split()[:5])
    return Intent("create_note", {"title": title, "text": text})


# ---- messages -------------------------------------------------------------------------------
_APP = r"(whatsapp|whats\s?app|telegram|sms|text(?:\s+message)?|e-?mail|gmail|discord|slack)"
_VIA = rf"(?:\s+(?:on|via|through|using|in|over)\s+{_APP})?"
_FROM_PHONE = r"(?:\s+(?:from|on|using|via|through|with)\s+(?:my\s+|the\s+)?(phone|mobile))?"
_LEAD_PHONE = re.compile(r"^(?:from|on|using|via|through|with)\s+(?:my\s+|the\s+)?(?:phone|mobile)\s+", re.I)
# "send the file to Teja" is about a thing, not a message. After "saying"/"that" anything goes.
_NOT_TEXT_OBJ = re.compile(r"^(?:(?:a|an|the|my|this|that|these|those|some)\s+)?(?:messages?|texts?|e-?mails?|mails?|"
                           r"files?|photos?|pictures?|pics?|images?|screenshots?|locations?|documents?|docs?|pdfs?|"
                           r"videos?|links?|reports?|attachments?|folders?|it|this|that|them)$", re.I)
_NOT_TEXT_START = re.compile(r"^(?:the|this|that|these|those)\s", re.I)
_NOT_PERSON = re.compile(r"^(?:me|us|you|him|her|them|everyone|everybody|a joke|a story|the time|myself|what|how|why)$|"
                         r"\b(?:and|then|also)\b", re.I)


def _app_of(a: str | None) -> str:
    a = (a or "").lower().replace(" ", "").replace("-", "")
    return {"whatsapp": "whatsapp", "telegram": "telegram", "sms": "sms", "text": "sms", "textmessage": "sms",
            "email": "email", "gmail": "email", "discord": "discord", "slack": "slack"}.get(a, "")


def _msg(contact: str, text: str, app: str | None, phone: bool = False, explicit: bool = False) -> Intent | None:
    contact, text = contact.strip(" ,.:'\""), text.strip(" ,'\"“”")
    if not contact or not text or _NOT_TEXT_OBJ.search(text) or _NOT_PERSON.search(contact):
        return None
    if not explicit and _NOT_TEXT_START.search(text):
        return None
    if len(contact.split()) > 3 or len(text) > 600:
        return None
    args: dict[str, Any] = {"contact": contact, "text": text}
    if _app_of(app):
        args["app"] = _app_of(app)
    if phone:
        args["device"] = "phone"
    return Intent("send_message", args)


def _split_known(rest: str, known: Check | None) -> tuple[str, str] | None:
    """'mom I'm on my way' -> ('mom', "I'm on my way") when 'mom' is in the contacts book."""
    words = rest.split()
    if known is None:
        return None
    for n in (3, 2, 1):
        if len(words) > n and known(" ".join(words[:n])):
            body = " ".join(words[n:])
            return " ".join(words[:n]), re.sub(r"^(?:that|saying|:)\s+", "", body, flags=re.I)
    return None


_SEND_SAYING = re.compile(rf"^(?:send|write)\s+(?:a\s+|an\s+)?(?:{_APP}\s+)?(?:message|msg|text|note)?\s*to\s+(.+?)\s*"
                          rf"(?:saying|that says|that|with|:|,)\s+(.+?){_VIA}{_FROM_PHONE}$", re.I | re.S)
_SEND_TO = re.compile(rf"^(send|text|whatsapp|message)\s+(.+)\s+to\s+(.+?){_VIA}{_FROM_PHONE}$", re.I | re.S)
_VERB_SAYING = re.compile(rf"^(message|text|whatsapp|ping|dm|tell)\s+(.+?)\s+(?:saying|that says|that|:|,)\s+(.+?)"
                          rf"{_VIA}{_FROM_PHONE}$", re.I | re.S)
_VERB_VIA = re.compile(rf"^(message|text|whatsapp|ping|dm|tell)\s+(.+?)\s+(?:on|via|through|using|over|in)\s+{_APP}"
                       rf"{_FROM_PHONE}(\s*(?:saying|that says|that|:|,))?\s+(.+?){_FROM_PHONE}$", re.I | re.S)
_VERB_REST = re.compile(rf"^(message|text|whatsapp|ping|dm|tell)\s+(.+?){_VIA}{_FROM_PHONE}$", re.I | re.S)
_OPEN_CHAT_APP = re.compile(rf"^(?:open|launch|go\s+to)\s+{_APP}\s*(?:,\s*|\s+)(?:and\s+(?:then\s+)?|then\s+)(.+)$",
                            re.I | re.S)
_VERB_APP = {"text": "sms", "whatsapp": "whatsapp"}


def parse_message(t: str, contact_known: Check | None = None) -> Intent | None:
    """Message requests: 'send hi to Teja', 'whatsapp mom I'm on my way', 'tell Sai that I'm late on telegram'."""
    app_hint = None
    m = _OPEN_CHAT_APP.match(t)
    if m:  # "open whatsapp and tell Teja I'm late": sending opens the app anyway
        app_hint, t = m.group(1), m.group(2).strip()
    known = contact_known or (lambda _n: False)

    def done(it: Intent | None) -> Intent | None:
        if it is not None and app_hint and "app" not in it.args and _app_of(app_hint):
            it.args["app"] = _app_of(app_hint)
        return it

    if m := _SEND_SAYING.match(t):
        return done(_msg(m.group(2), m.group(3), m.group(4) or m.group(1), bool(m.group(5)), explicit=True))
    if m := _SEND_TO.match(t):
        it = _msg(m.group(3), m.group(2), m.group(4) or _VERB_APP.get(m.group(1).lower()), bool(m.group(5)))
        if it is not None:
            return done(it)
    if (m := _VERB_VIA.match(t)) and (known(m.group(2)) or " " not in m.group(2).strip()):
        # "tell Rahul on WhatsApp that the meeting moved"
        return done(_msg(m.group(2), m.group(6), m.group(3), bool(m.group(4) or m.group(7)), explicit=True))  # None: LLM
    if m := _VERB_SAYING.match(t):
        verb = m.group(1).lower()
        if verb != "tell" or known(m.group(2)) or m.group(4) or app_hint:
            it = _msg(m.group(2), m.group(3), m.group(4) or _VERB_APP.get(verb), bool(m.group(5)), explicit=True)
            if it is not None:
                return done(it)
    if m := _VERB_REST.match(t):
        verb, rest = m.group(1).lower(), m.group(2)
        split = _split_known(rest, known)
        if split is None and (m.group(3) or app_hint or verb in ("whatsapp", "text", "message")):
            words = rest.split(maxsplit=1)   # unknown name: take one word ("whatsapp Ravi good morning")
            if len(words) == 2 and (words[0][:1].isalpha() or re.fullmatch(r"\+?\d{6,15}", words[0])):
                split = (words[0], re.sub(r"^(?:that|saying)\s+", "", words[1], flags=re.I))
        if split is not None:
            body, lead = split[1], _LEAD_PHONE.match(split[1])   # "text Teja on my phone I'm here"
            if lead:
                body = body[lead.end():]
            return done(_msg(split[0], body, m.group(3) or _VERB_APP.get(verb), bool(m.group(4) or lead)))
    return None


# a message followed by another command: "send hi to Teja and open chrome"
_TAIL_CMD = re.compile(r"\s+(?:and\s+then|and|then)\s+(?=(?:open|close|launch|start|set|turn|play|pause|mute|unmute|"
                       r"increase|decrease|raise|lower|take|lock|show|minimi[sz]e|maximi[sz]e|search|google|call|"
                       r"switch|go\s+to)\b)", re.I)


# Rules that must see the whole request (their free text may contain "and").
WHOLE_RULES: list[tuple[re.Pattern[str], Callable[[re.Match[str]], Intent]]] = [
    (re.compile(r"^(?:make|take|create|write|add|save)\s+(?:a\s+)?note(?:\s+(?:titled|called|named)\s+(.+?))?"
                r"\s*[:,—-]\s*(.+)$", re.I | re.S), _note),
    (re.compile(r"^note\s*[:—-]\s*()(.+)$", re.I | re.S), _note),
]

_SCREEN = re.compile(r"\b(?:my|the|this)\s+(?:screen|display|monitor)\b", re.I)
_SCREEN_VERB = re.compile(r"\b(read|look|see|what|what's|whats|explain|describe|check|tell|help|fix|error|says?)\b", re.I)
_NOT_SCREEN = re.compile(r"\b(screenshot|brightness|dim|brighten|lock|record)\b", re.I)


def _screen_question(t: str) -> Intent | None:
    if _SCREEN.search(t) and _SCREEN_VERB.search(t) and not _NOT_SCREEN.search(t):
        return Intent("read_screen", {"question": t})
    return None

_OPEN = re.compile(r"^(?:open|launch|start|run|fire\s+up|bring\s+up)(?:\s+up)?\s+(?:the\s+|my\s+)?(.+?)"
                   r"(?:\s+(?:app|application|program))?$", re.I)
_CLOSE = re.compile(r"^(?:close|quit|exit)\s+(?:the\s+|my\s+)?(.+?)(?:\s+(?:app|application|program|window))?$", re.I)
_CLOSE_ALL = re.compile(r"^close\s+all\s+(?:the\s+|my\s+)?(?:open\s+)?(.+?)\s+windows$", re.I)
_SWITCH = re.compile(r"^(?:switch|go|change|jump)\s+(?:back\s+)?to\s+(?:the\s+|my\s+)?(.+?)(?:\s+(?:app|window))?$", re.I)


def _clean(text: str) -> str:
    t = text.strip().strip(" .!?")
    t = _LEAD.sub("", t, count=1).strip()
    t = re.sub(r"[,\s]+please$", "", t, flags=re.I)
    return t.strip(" ,.!?")


def parse_clause(c: str, app_exists: Check, window_exists: Check) -> Intent | None:
    c = c.strip(" ,.!?")
    if not c:
        return None
    for rx, make in RULES:
        m = rx.match(c)
        if m:
            return make(m)
    m = _CLOSE_ALL.match(c)
    if m:
        name = m.group(1).strip()
        return Intent("close_app", {"name": name, "all_windows": True}) if window_exists(name) else None
    for rx, tool, check in ((_OPEN, "open_app", app_exists), (_CLOSE, "close_app", window_exists),
                            (_SWITCH, "switch_window", window_exists)):
        m = rx.match(c)
        if m:
            name = m.group(1).strip()
            if not name or len(name.split()) > 4 or _BAD_APP_WORDS.search(name):
                return None
            return Intent(tool, {"name": name}) if check(name) else None
    return None


_ON_DEVICE = re.compile(rf"^(.+?)\s+(?:on|in)\s+{_DEV}$", re.I)


def _to_device(it: Intent | None, dev: str) -> Intent | None:
    """A laptop-style intent, asked for on the phone/iPad: 'set a timer for 5 minutes on my phone'."""
    if it is None:
        return None
    a = it.args
    if it.tool in ("set_timer", "set_alarm"):
        return Intent(it.tool, {**a, "device": dev})
    if dev != "phone":
        return None   # the iPad can't take media keys or volume from another app
    if it.tool == "play_media" and a.get("service") in (None, "youtube", "spotify", "youtube music"):
        return Intent("phone_action", {"action": "play_music", "text": a["query"], "device": dev})
    if it.tool == "media_control":
        key = {"play_pause": "play pause", "next": "next", "previous": "previous", "stop": "stop"}.get(a.get("action", ""))
        return Intent("phone_action", {"action": "media", "text": key, "device": dev}) if key else None
    if it.tool == "set_volume":
        spec = ("mute" if a.get("mute") else "unmute" if a.get("mute") is False else
                str(a["level"]) if "level" in a else "up" if a.get("change", 0) > 0 else "down")
        return Intent("phone_action", {"action": "volume", "text": spec, "device": dev})
    return None


_ON_LAPTOP = re.compile(r"^((?:open|close|launch|start|quit|exit|kill|minimi[sz]e|maximi[sz]e|restore|switch\s+to|focus|"
                        r"play|pause|resume|type|press|set|turn|mute|unmute|take|show|search|google|go\s+to|new|"
                        r"reload|refresh|volume|brightness)\b.*?)\s+(?:on|in)\s+(?:the|my|this)\s+(?:laptop|computer|pc)$",
                        re.I)


def parse(text: str, app_exists: Check, window_exists: Check,
          contact_known: Check | None = None) -> list[Intent] | None:
    t = _clean(text)
    if not t:
        return None
    msg = parse_message(t, contact_known)
    if msg is not None:
        return [msg]
    for cut in reversed(list(_TAIL_CMD.finditer(t))):   # message + more commands
        head = parse_message(t[:cut.start()], contact_known)
        if head is not None:
            tail = parse(t[cut.end():], app_exists, window_exists, contact_known)
            if tail:
                return [head, *tail]
    for rx, make in WHOLE_RULES:
        m = rx.match(t)
        if m:
            return [make(m)]
    screen = _screen_question(t)
    if screen is not None:
        return [screen]
    if "?" in text or len(t) > 160:
        return None
    clauses = [c for c in _SPLIT.split(t) if c and c.strip()]
    if not clauses or len(clauses) > 4:
        return None
    out = []
    for c in clauses:
        if lap := _ON_LAPTOP.match(c):   # "minimize chrome on the laptop", said from the phone
            c = lap.group(1)
        it = parse_clause(c, app_exists, window_exists)
        if (it is None or it.tool != "phone_action") and (on := _ON_DEVICE.match(c)):
            it = _to_device(parse_clause(on.group(1), app_exists, window_exists), _dev(on.group(2)))
        if it is None:
            return None
        out.append(it)
    return out
