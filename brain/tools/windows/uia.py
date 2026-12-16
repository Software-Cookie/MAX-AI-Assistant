"""Operate any app's buttons and fields through Windows UI Automation (the accessibility tree).

list_ui shows what can be clicked or typed into in a window; click_ui presses an element by its label;
fill_ui types into a field. window_control minimises, maximises, snaps or closes windows.
"""
from __future__ import annotations

import time

from brain.tools.matching import score
from brain.tools.registry import Registry, ToolFailure, params

INTERACTIVE = {"ButtonControl", "MenuItemControl", "HyperlinkControl", "ListItemControl", "TabItemControl",
               "CheckBoxControl", "RadioButtonControl", "EditControl", "ComboBoxControl", "DataItemControl",
               "TreeItemControl", "SplitButtonControl"}
FIELDS = {"EditControl", "ComboBoxControl", "DocumentControl"}


def _auto():  # noqa: ANN202
    import uiautomation as auto

    auto.SetGlobalSearchTimeout(2)
    return auto


def _target_window(window: str = ""):  # noqa: ANN202
    from brain.tools.windows.apps import _matching_windows
    from brain.tools.windows.winapi import focus_window, list_windows, user32

    if window:
        hits = _matching_windows(window)
        if not hits:
            raise ToolFailure(f"No open window matches '{window}'.")
        w = hits[0]
        focus_window(w.hwnd)
        time.sleep(0.2)
        return w
    fg = int(user32.GetForegroundWindow() or 0)
    wins = list_windows()
    w = next((x for x in wins if x.hwnd == fg), None)
    if w is None or "max" == w.title.lower().strip():
        w = next((x for x in wins if x.title.lower() != "max"), None)  # skip MAX's own window
    if w is None:
        raise ToolFailure("No window is open.")
    return w


def _elements(window: str = "", fields_only: bool = False, limit: int = 400):  # noqa: ANN202
    auto = _auto()
    w = _target_window(window)
    root = auto.ControlFromHandle(w.hwnd)
    out = []
    for c, _d in auto.WalkControl(root, maxDepth=45):
        ct = c.ControlTypeName
        if (ct in FIELDS) if fields_only else (ct in INTERACTIVE):
            name = (c.Name or "").strip()
            if not name and ct not in FIELDS:
                continue
            try:
                if c.IsOffscreen:
                    continue
            except Exception:  # noqa: BLE001
                pass
            out.append((c, name, ct.removesuffix("Control")))
            if len(out) >= limit:
                break
    return w, out


def list_ui(window: str = "") -> dict:
    w, els = _elements(window)
    seen, items = set(), []
    for _c, name, kind in els:
        key = (name[:60], kind)
        if key in seen:
            continue
        seen.add(key)
        items.append(f"{kind}: {name[:80]}")
        if len(items) >= 80:
            break
    return {"window": w.title[:80], "elements": items}


def _best(els, label: str):  # noqa: ANN001, ANN202
    scored = [(score(label, name), i, c, name) for i, (c, name, _k) in enumerate(els) if name]
    scored = [s for s in scored if s[0] >= 0.55]
    if not scored:
        return None
    scored.sort(key=lambda s: (-s[0], s[1]))
    return scored[0]


def click_ui(label: str, window: str = "") -> str:
    w, els = _elements(window)
    hit = _best(els, label)
    if hit is None:
        raise ToolFailure(f"I don't see anything labelled '{label}' in {w.title[:60]}. Try list_ui first.")
    _s, _i, c, name = hit
    for act in (lambda: c.GetInvokePattern().Invoke(), lambda: c.GetSelectionItemPattern().Select(),
                lambda: c.GetTogglePattern().Toggle(), lambda: c.Click(simulateMove=False)):
        try:
            act()
            return f"Clicked '{name[:60]}'."
        except Exception:  # noqa: BLE001 - not every element supports every pattern
            continue
    raise ToolFailure(f"'{name[:60]}' couldn't be clicked.")


def fill_ui(field: str, text: str, window: str = "", submit: bool = False) -> str:
    from brain.tools.windows.chat_apps import Clipboard, _keys, _press

    w, els = _elements(window, fields_only=True)
    hit = _best(els, field) if field else None
    if hit is None:
        if not els:
            raise ToolFailure(f"No text field in {w.title[:60]}.")
        c, name = els[0][0], els[0][1]
    else:
        c, name = hit[2], hit[3]
    c.Click(simulateMove=False)
    time.sleep(0.1)
    with Clipboard() as cb:
        _keys("ctrl", "a")
        cb.paste(text)
    if submit:
        _press("enter")
    return f"Typed into '{(name or field or 'the field')[:50]}'" + (" and pressed Enter." if submit else ".")


SW = {"minimize": 6, "maximize": 3, "restore": 9}


def window_control(action: str, name: str = "") -> str:
    import pyautogui

    from brain.tools.windows.winapi import close_window, focus_window, user32

    w = _target_window(name)
    if action in SW:
        user32.ShowWindow(w.hwnd, SW[action])
        return f"{action.title()}d {w.title[:60]}."
    if action == "close":
        close_window(w.hwnd)
        return f"Closed {w.title[:60]}."
    focus_window(w.hwnd)
    keys = {"snap_left": ("win", "left"), "snap_right": ("win", "right"), "fullscreen": ("f11",),
            "show_desktop": ("win", "d"), "next_tab": ("ctrl", "tab"), "close_tab": ("ctrl", "w"),
            "new_tab": ("ctrl", "t"), "reload": ("f5",)}.get(action)
    if keys is None:
        raise ToolFailure(f"Unknown window action {action}.")
    pyautogui.hotkey(*keys)
    return f"Done: {action.replace('_', ' ')}."


def register(reg: Registry) -> None:
    reg.tool("list_ui", "List the buttons, links, tabs and fields in a laptop window (default: the front window) so "
             "you can click_ui or fill_ui them.",
             params({"window": {"type": "string", "description": "app or window title; empty = front window"}}),
             untrusted_output=True)(list_ui)
    reg.tool("click_ui", "Click a button, link, tab, menu item or list item by its label in a laptop window.",
             params({"label": {"type": "string"}, "window": {"type": "string"}}, ["label"]),
             guard_when_tainted=True, direct=True)(click_ui)
    reg.tool("fill_ui", "Type text into a field (by its label) in a laptop window; submit=true presses Enter.",
             params({"field": {"type": "string"}, "text": {"type": "string"}, "window": {"type": "string"},
                     "submit": {"type": "boolean"}}, ["text"]), guard_when_tainted=True, direct=True)(fill_ui)
    reg.tool("window_control", "Minimize, maximize, restore, close, snap or fullscreen a window, or browser tab "
             "actions (new_tab, close_tab, next_tab, reload). name = app/window (empty = front window).",
             params({"action": {"type": "string", "enum": ["minimize", "maximize", "restore", "close", "snap_left",
                                                           "snap_right", "fullscreen", "show_desktop", "new_tab",
                                                           "close_tab", "next_tab", "reload"]},
                     "name": {"type": "string"}}, ["action"]), guard_when_tainted=True, direct=True)(window_control)
