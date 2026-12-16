"""Timers, alarms and reminders that MAX keeps itself.

They work with no phone connected: when one is due MAX says it out loud on the device that set it (and shows it
on every open screen). They are saved to data/timers.json, so a reminder survives a restart of MAX.
An alarm goes to the phone's own clock app when the MAX Android app is connected, because the phone rings
even when the laptop is asleep.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable

from brain.tools.registry import Registry, ToolContext, ToolFailure, ToolResult, params

log = logging.getLogger("max.timers")
ALL_OS = ("win32", "linux", "darwin")


@dataclass
class Timer:
    id: str
    due: float           # epoch seconds
    label: str
    device: str
    kind: str = "timer"  # timer | reminder | alarm

    def left(self) -> float:
        return max(0.0, self.due - time.time())


class Timers:
    def __init__(self, path: Path, announce: Callable[[str, str], Awaitable[None]]) -> None:
        self.path = path
        self.announce = announce
        self.items: dict[str, Timer] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    # ---- persistence ----------------------------------------------------------------
    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        now = time.time()
        for d in raw if isinstance(raw, list) else []:
            try:
                t = Timer(**d)
            except TypeError:
                continue
            if t.due > now - 3600:   # missed by less than an hour while MAX was off: still say it
                self._arm(t)

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps([asdict(t) for t in self.items.values()], indent=1), encoding="utf-8")
        except OSError as e:
            log.warning("could not save timers: %s", e)

    # ---- scheduling -----------------------------------------------------------------
    def _arm(self, t: Timer) -> None:
        self.items[t.id] = t
        self._tasks[t.id] = asyncio.get_running_loop().create_task(self._run(t))

    async def _run(self, t: Timer) -> None:
        try:
            await asyncio.sleep(t.left())
            text = {"timer": f"Your {t.label + ' ' if t.label else ''}timer is done.",
                    "alarm": f"It's {datetime.now():%I:%M %p}. {t.label or 'Alarm'}.".replace(" 0", " ", 1),
                    "reminder": f"Reminder: {t.label}"}.get(t.kind, t.label)
            await self.announce(t.device, text)
        except asyncio.CancelledError:
            return
        except Exception:  # noqa: BLE001
            log.exception("timer %s failed", t.id)
        finally:
            self.items.pop(t.id, None)
            self._tasks.pop(t.id, None)
            self._save()

    def add(self, seconds: float, label: str, device: str, kind: str) -> Timer:
        t = Timer(uuid.uuid4().hex[:8], time.time() + seconds, label.strip(), device, kind)
        self._arm(t)
        self._save()
        return t

    def cancel(self, which: str = "") -> list[Timer]:
        w = which.lower().strip()
        hit = [t for t in self.items.values()
               if not w or w in ("all", "every", "everything") or w in t.label.lower() or w == t.kind or w == t.id]
        for t in hit:
            task = self._tasks.pop(t.id, None)
            if task:
                task.cancel()
            self.items.pop(t.id, None)
        self._save()
        return hit

    def stop(self) -> None:
        for task in self._tasks.values():
            task.cancel()


# ---- helpers ------------------------------------------------------------------------
def spoken_duration(s: float) -> str:
    s = int(round(s))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    parts = [f"{h} hour{'s' * (h != 1)}" if h else "", f"{m} minute{'s' * (m != 1)}" if m else "",
             f"{sec} second{'s' * (sec != 1)}" if sec and not h else ""]
    return " and ".join(p for p in parts if p) or "0 seconds"


_TIME = re.compile(r"^\s*(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\s*$", re.I)


def next_time(at: str, now: datetime | None = None) -> datetime:
    """'18:30', '6:30 pm', '7 am' -> the next moment with that clock time."""
    m = _TIME.match(at)
    if not m:
        raise ToolFailure(f"I couldn't read the time '{at}'. Say it like 6:30 pm.")
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower().replace(".", "")
    if ap.startswith("p") and h < 12:
        h += 12
    if ap.startswith("a") and h == 12:
        h = 0
    if h > 23 or mi > 59:
        raise ToolFailure(f"'{at}' is not a valid time.")
    now = now or datetime.now()
    due = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if due <= now:
        due += timedelta(days=1)
    return due


def _timers(ctx: ToolContext) -> Timers:
    t = getattr(ctx.services, "timers", None)
    if t is None:
        raise ToolFailure("Timers are not available right now.")
    return t


def _android_app(ctx: ToolContext) -> Any:
    hub = getattr(ctx.services, "hub", None)
    s = hub.find("phone") if hub is not None else None
    return s if s is not None and getattr(s, "kind", "") == "android-app" else None


# ---- tools --------------------------------------------------------------------------
async def set_timer(seconds: int = 0, minutes: float = 0, label: str = "", device: str = "",
                    ctx: ToolContext | None = None) -> ToolResult:
    assert ctx is not None
    total = int(seconds) + int(round(float(minutes) * 60))
    if total <= 0:
        raise ToolFailure("How long should the timer be?")
    if total > 7 * 86400:
        raise ToolFailure("Timers can be at most a week long.")
    if device in ("phone", "ipad"):
        from brain.tools.clients.mobile import phone_action
        return await phone_action("timer", text=str(total), device=device, ctx=ctx)
    t = _timers(ctx).add(total, label, ctx.device, "timer")
    return ToolResult(True, f"Timer set for {spoken_duration(total)}{' for ' + t.label if t.label else ''}.")


async def set_alarm(time_of_day: str, label: str = "", device: str = "", ctx: ToolContext | None = None) -> ToolResult:
    assert ctx is not None
    due = next_time(time_of_day)
    when = f"{due:%I:%M %p}".lstrip("0") + (" tomorrow" if due.date() != datetime.now().date() else "")
    if device != "laptop" and (device in ("phone", "ipad") or _android_app(ctx) is not None):
        from brain.tools.clients.mobile import phone_action
        try:
            return await phone_action("alarm", text=f"{due:%H:%M} {label}".strip(), device=device or "phone", ctx=ctx)
        except ToolFailure:
            if device in ("phone", "ipad"):
                raise
    _timers(ctx).add((due - datetime.now()).total_seconds(), label, ctx.device, "alarm")
    return ToolResult(True, f"Alarm set for {when}. I'll say it out loud here.")


async def remind_me(text: str, in_minutes: float = 0, at: str = "", ctx: ToolContext | None = None) -> ToolResult:
    assert ctx is not None
    if at:
        due = next_time(at)
        secs = (due - datetime.now()).total_seconds()
        when = f"at {due:%I:%M %p}".replace("at 0", "at ") + (" tomorrow" if due.date() != datetime.now().date() else "")
    elif in_minutes and float(in_minutes) > 0:
        secs = float(in_minutes) * 60
        when = f"in {spoken_duration(secs)}"
    else:
        raise ToolFailure("When should I remind you?")
    _timers(ctx).add(secs, text, ctx.device, "reminder")
    return ToolResult(True, f"Okay, I'll remind you {when}: {text}.")


async def list_timers(ctx: ToolContext | None = None) -> ToolResult:
    assert ctx is not None
    items = sorted(_timers(ctx).items.values(), key=lambda t: t.due)
    if not items:
        return ToolResult(True, "No timers or reminders are running.")
    lines = [f"{t.kind} {('“' + t.label + '” ') if t.label else ''}in {spoken_duration(t.left())}" for t in items]
    return ToolResult(True, "; ".join(lines) + ".")


async def cancel_timer(which: str = "", ctx: ToolContext | None = None) -> ToolResult:
    assert ctx is not None
    hit = _timers(ctx).cancel(which)
    if not hit:
        return ToolResult(True, "There was nothing to cancel.")
    return ToolResult(True, f"Cancelled {len(hit)} {'timer' if len(hit) == 1 else 'timers'}.")


def register(reg: Registry) -> None:
    reg.tool("set_timer", "Start a countdown timer. MAX says it out loud when it ends. device='phone' uses the phone's "
             "clock app instead.",
             params({"seconds": {"type": "integer"}, "minutes": {"type": "number"}, "label": {"type": "string"},
                     "device": {"type": "string", "enum": ["", "laptop", "phone", "ipad"]}}, []),
             os=ALL_OS, direct=True)(set_timer)
    reg.tool("set_alarm", "Set an alarm for a clock time like '6:30 am'. Uses the phone's clock when the MAX phone app "
             "is connected, otherwise MAX announces it.",
             params({"time_of_day": {"type": "string"}, "label": {"type": "string"},
                     "device": {"type": "string", "enum": ["", "laptop", "phone", "ipad"]}}, ["time_of_day"]),
             os=ALL_OS, direct=True)(set_alarm)
    reg.tool("remind_me", "Remind the user of something later: in_minutes from now, or at a clock time ('18:30').",
             params({"text": {"type": "string"}, "in_minutes": {"type": "number"}, "at": {"type": "string"}}, ["text"]),
             os=ALL_OS, direct=True)(remind_me)
    reg.tool("list_timers", "List running timers, alarms and reminders.", params({}, []), os=ALL_OS)(list_timers)
    reg.tool("cancel_timer", "Cancel timers/reminders: by label, 'timer', 'alarm', 'reminder', or all.",
             params({"which": {"type": "string"}}, []), os=ALL_OS, direct=True)(cancel_timer)
