"""The contacts book: who "Teja" or "Mom" is, with numbers and emails.

Filled by `save_contact` ("Teja's number is 98480 12345"), by the Android app (it syncs the phone's contacts),
or by importing a vCard / Google Contacts CSV (`max contacts import contacts.vcf`).
Lookups are forgiving: first names, nicknames, spelling variants (Teja / Theja) and STT slips all match.
"""
from __future__ import annotations

import csv
import difflib
import io
import re
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, aliases TEXT NOT NULL DEFAULT '',
  phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual',
  used INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS idx_contacts_name ON contacts(name COLLATE NOCASE);
"""


@dataclass
class Contact:
    id: int
    name: str
    phone: str = ""
    email: str = ""
    aliases: list[str] = field(default_factory=list)
    source: str = "manual"
    used: int = 0

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "phone": self.phone, "email": self.email,
                "aliases": self.aliases, "source": self.source}


@dataclass
class Match:
    contact: Contact | None
    score: float
    ambiguous: bool
    candidates: list[Contact]


def clean_phone(raw: str) -> str:
    """Keep digits and one leading '+'."""
    raw = (raw or "").strip()
    digits = re.sub(r"\D", "", raw)
    return ("+" + digits) if raw.startswith("+") and digits else digits


def international(phone: str, country_code: str = "") -> str:
    """Digits in international form without '+', as WhatsApp links want ('919848012345')."""
    p = clean_phone(phone)
    if p.startswith("+"):
        return p[1:]
    if p.startswith("00"):
        return p[2:]
    if country_code and len(p) == 11 and p.startswith("0"):
        return country_code + p[1:]
    if country_code and len(p) == 10:
        return country_code + p
    return p


def _norm(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^a-z0-9ऀ-ൿ ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _sound(s: str) -> str:
    """Rough phonetic key so Teja/Theja, Krishna/Krisna, Shiva/Siva, Vijay/Wijay compare equal."""
    s = _norm(s).replace(" ", "")
    for a, b in (("th", "t"), ("dh", "d"), ("bh", "b"), ("kh", "k"), ("gh", "g"), ("ph", "f"), ("sh", "s"),
                 ("ch", "c"), ("ee", "i"), ("oo", "u"), ("aa", "a"), ("w", "v"), ("z", "s"), ("y", "i"),
                 ("q", "k"), ("ck", "k")):
        s = s.replace(a, b)
    s = re.sub(r"(.)\1+", r"\1", s)        # double letters
    return s.rstrip("ah") or s           # Krishna / Krishnaa / Krishnah


def score_name(query: str, name: str) -> float:
    q, n = _norm(query), _norm(name)
    if not q or not n:
        return 0.0
    if q == n:
        return 1.0
    words = n.split()
    if q == words[0]:
        return 0.93                       # first name
    if q in words:
        return 0.88                       # last / middle name
    if _sound(q) == _sound(n) or _sound(q) == _sound(words[0]):
        return 0.86                       # same sound, different spelling
    if n.startswith(q) and len(q) >= 3:
        return 0.8
    r = difflib.SequenceMatcher(None, _sound(q), _sound(words[0])).ratio()
    r = max(r, difflib.SequenceMatcher(None, q, n).ratio())
    return r * 0.8


class Contacts:
    def __init__(self, db: sqlite3.Connection, lock: threading.RLock) -> None:
        self.db = db
        self.lock = lock
        with self.lock:
            self.db.executescript(SCHEMA)
            self.db.commit()

    # ---- reading -----------------------------------------------------------
    def _row(self, r: sqlite3.Row) -> Contact:
        aliases = [a for a in (r["aliases"] or "").split("|") if a]
        return Contact(r["id"], r["name"], r["phone"], r["email"], aliases, r["source"], r["used"])

    def all(self) -> list[Contact]:
        with self.lock:
            rows = self.db.execute("SELECT * FROM contacts ORDER BY used DESC, name COLLATE NOCASE").fetchall()
        return [self._row(r) for r in rows]

    def count(self) -> int:
        with self.lock:
            return int(self.db.execute("SELECT COUNT(*) FROM contacts").fetchone()[0])

    def get(self, cid: int) -> Contact | None:
        with self.lock:
            r = self.db.execute("SELECT * FROM contacts WHERE id=?", (cid,)).fetchone()
        return self._row(r) if r else None

    def hint_names(self, limit: int = 40) -> list[str]:
        """Most used names first: given to speech recognition so names are spelled right."""
        with self.lock:
            rows = self.db.execute("SELECT name FROM contacts ORDER BY used DESC, updated DESC LIMIT ?",
                                   (limit,)).fetchall()
        return [r["name"] for r in rows]

    def find(self, query: str, limit: int = 5) -> list[tuple[float, Contact]]:
        q = query.strip()
        if not q:
            return []
        scored = []
        for c in self.all():
            s = max([score_name(q, c.name)] + [score_name(q, a) for a in c.aliases])
            digits = re.sub(r"\D", "", q)
            if len(digits) >= 6 and digits in re.sub(r"\D", "", c.phone):
                s = 1.0
            if s >= 0.6:
                scored.append((s + min(c.used, 20) * 0.002, c))  # tie-break toward people you message often
        scored.sort(key=lambda x: -x[0])
        return scored[:limit]

    def resolve(self, query: str) -> Match:
        hits = self.find(query)
        if not hits:
            return Match(None, 0.0, False, [])
        best_s, best = hits[0]
        close = [c for s, c in hits[1:] if s >= best_s - 0.04 and s >= 0.8]
        ambiguous = bool(close) or best_s < 0.85
        return Match(best, best_s, ambiguous, [best, *close])

    # ---- writing -----------------------------------------------------------
    def upsert(self, name: str, phone: str = "", email: str = "", aliases: Iterable[str] = (),
               source: str = "manual") -> Contact:
        name = re.sub(r"\s+", " ", name).strip()
        if not name or len(name) > 80:
            raise ValueError("contact name must be 1-80 characters")
        phone, email = clean_phone(phone), (email or "").strip()
        new_aliases = [a.strip() for a in aliases if a and a.strip()]
        with self.lock:
            r = self.db.execute("SELECT * FROM contacts WHERE name=? COLLATE NOCASE", (name,)).fetchone()
            if r:
                old = self._row(r)
                merged = list(dict.fromkeys(old.aliases + new_aliases))
                self.db.execute("UPDATE contacts SET phone=?, email=?, aliases=?, updated=? WHERE id=?",
                                (phone or old.phone, email or old.email, "|".join(merged), time.time(), old.id))
                cid = old.id
            else:
                cur = self.db.execute(
                    "INSERT INTO contacts(name,aliases,phone,email,source,updated) VALUES(?,?,?,?,?,?)",
                    (name, "|".join(new_aliases), phone, email, source, time.time()))
                cid = int(cur.lastrowid)
            self.db.commit()
        c = self.get(cid)
        assert c is not None
        return c

    def mark_used(self, cid: int) -> None:
        with self.lock:
            self.db.execute("UPDATE contacts SET used=used+1 WHERE id=?", (cid,))
            self.db.commit()

    def delete(self, cid: int) -> bool:
        with self.lock:
            n = self.db.execute("DELETE FROM contacts WHERE id=?", (cid,)).rowcount
            self.db.commit()
        return n > 0

    def bulk(self, items: Iterable[dict[str, Any]], source: str) -> int:
        n = 0
        for it in items:
            name = str(it.get("name") or "").strip()
            if not name:
                continue
            phones = it.get("phones") or [it.get("phone") or ""]
            emails = it.get("emails") or [it.get("email") or ""]
            try:
                self.upsert(name, str(phones[0] if phones else ""), str(emails[0] if emails else ""),
                            it.get("aliases") or (), source=source)
                n += 1
            except ValueError:
                continue
        return n

    # ---- import --------------------------------------------------------------
    def import_file(self, path: Path) -> int:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        if "BEGIN:VCARD" in text.upper():
            return self.bulk(parse_vcf(text), source="vcard")
        return self.bulk(parse_csv(text), source="csv")


def parse_vcf(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    # unfold folded lines
    text = re.sub(r"\r?\n[ \t]", "", text)
    for line in text.splitlines():
        key, _, val = line.partition(":")
        k = key.split(";")[0].upper()
        if k == "BEGIN":
            cur = {"name": "", "phones": [], "emails": []}
        elif k == "END" and cur is not None:
            if cur["name"]:
                out.append(cur)
            cur = None
        elif cur is not None:
            if k == "FN":
                cur["name"] = val.strip()
            elif k == "N" and not cur["name"]:
                parts = [p for p in val.split(";") if p]
                cur["name"] = " ".join(reversed(parts[:2])).strip()
            elif k == "TEL":
                cur["phones"].append(val.strip())
            elif k == "EMAIL":
                cur["emails"].append(val.strip())
            elif k == "NICKNAME":
                cur.setdefault("aliases", []).extend(v.strip() for v in val.split(","))
    return out


def parse_csv(text: str) -> list[dict[str, Any]]:
    """Google Contacts / Outlook CSV exports, or a simple name,phone,email file."""
    rows = list(csv.DictReader(io.StringIO(text)))
    out = []
    for r in rows:
        low = {k.lower().strip(): (v or "").strip() for k, v in r.items() if k}
        name = low.get("name") or " ".join(x for x in (low.get("first name") or low.get("given name"),
                                                         low.get("middle name"), low.get("last name")
                                                         or low.get("family name")) if x)
        phone = next((v for k, v in low.items() if ("phone" in k and "value" in k) or k in ("phone", "mobile")
                      and v), "")
        email = next((v for k, v in low.items() if ("e-mail" in k or "email" in k) and "value" in k and v),
                     low.get("email", ""))
        nick = low.get("nickname", "")
        if name.strip():
            out.append({"name": name.strip(), "phone": phone.split(":::")[0].strip(),
                        "email": email.split(":::")[0].strip(), "aliases": [nick] if nick else []})
    return out
