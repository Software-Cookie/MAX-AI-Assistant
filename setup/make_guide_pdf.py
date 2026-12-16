"""Build the MAX guide as one PDF: cover, contents, and every guide in docs/ with screenshots.

    python setup\\make_guide_pdf.py                       # -> dist\\MAX_Complete_Project_Guide.pdf
    python setup\\make_guide_pdf.py "D:\\Guides\\MAX.pdf"   # any output path

Only the standard library is used. The Markdown files are turned into one HTML book, which Microsoft Edge
(or Chrome) prints to PDF, so edit the .md files and run this again to update the PDF.
"""
from __future__ import annotations

import html
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
IMAGES = DOCS / "images"

# (id, file, title, intro) in reading order
CHAPTERS = [
    ("readme", ROOT / "README.md", "Overview and quick start",
     "What MAX is, what it can do, and the short version of setting it up on all three devices."),
    ("architecture", DOCS / "ARCHITECTURE.md", "Plan of action and how MAX works",
     "The problems the design fixes, the parts, how a request is handled, and how the devices stay connected."),
    ("setup", DOCS / "SETUP.md", "Setup, step by step",
     "Every step for the laptop, the Android phone and the iPad, with the reasons behind them."),
    ("usage", DOCS / "USAGE.md", "Using MAX", "Everything you can say, and where it happens."),
    ("troubleshooting", DOCS / "TROUBLESHOOTING.md", "Troubleshooting", "Symptoms and their fixes."),
    ("images", DOCS / "IMAGES.md", "Appendix: Image models", "Image presets, models per graphics card, and cloud backups."),
]
FILE_TO_CH = {path.name.lower(): cid for cid, path, _t, _i in CHAPTERS}
CH_TITLE = {cid: title.removeprefix("Appendix: ") for cid, _p, title, _i in CHAPTERS}

# Screenshots placed after the first block of a section: heading id -> [(file, caption)]
FIGURES = {
    "readme-3-connect-your-android-phone": [("app-phone.png", "The same app on the phone. Tap the orb and talk.")],
    "usage-talking-to-max": [("orb-states.png", "The orb, left to right: waiting, listening, working, "
                              "speaking loudly, speaking softly. It changes shape with the voice.")],
    "usage-messages-and-calls": [("app-conversation.png", "Common commands are answered instantly, without an "
                                  "AI model. The chip above each answer shows the action that ran.")],
    "setup-6-contacts": [("app-contacts.png", "Contacts: add people by hand, import a .vcf file, or sync from "
                          "the phone app.")],
    "setup-8-the-android-app": [("app-devices.png", "Devices: every connected device, with Add device to pair "
                                 "a new one and a link to the Android app.")],
}


# ---- Markdown (the subset the guides use) -> HTML -------------------------------------------
def slug(text: str) -> str:
    t = re.sub(r"<[^>]+>", "", text).lower()
    t = re.sub(r"[^\w\- ]", "", t)
    return t.strip().replace(" ", "-")


def link_target(href: str, ch: str) -> str | None:
    if re.match(r"^(https?:|mailto:)", href):
        return href
    if href.startswith("#"):
        return f"#{ch}-{href[1:]}"
    m = re.match(r"^(?:\./)?(?:docs/)?([\w.-]+\.md)(?:#(.*))?$", href)
    if m and m.group(1).lower() in FILE_TO_CH:
        target = FILE_TO_CH[m.group(1).lower()]
        return f"#{target}-{m.group(2)}" if m.group(2) else f"#ch-{target}"
    return None   # a file in the repository: keep the text, drop the link


def inline(text: str, ch: str) -> str:
    codes: list[str] = []

    def keep(m: re.Match[str]) -> str:
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep, text)
    text = html.escape(text, quote=False).replace("\\|", "|")
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)

    def link(m: re.Match[str]) -> str:
        href = link_target(html.unescape(m.group(2)), ch)
        label = m.group(1)
        f = re.fullmatch(r"(?:docs/)?([\w-]+\.md)", re.sub(r"<[^>]+>", "", label))
        if f and f.group(1).lower() in FILE_TO_CH:   # "docs/USAGE.md" reads as the chapter's name in the book
            label = CH_TITLE[FILE_TO_CH[f.group(1).lower()]]
        return f'<a href="{html.escape(href)}">{label}</a>' if href else label

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


LIST_RX = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")


def figure(file: str, caption: str, cls: str = "") -> str:
    p = IMAGES / file
    if not p.exists():
        return ""
    return (f'<figure class="{cls}"><img src="{p.as_uri()}" alt="{html.escape(caption)}">'
            f"<figcaption>{html.escape(caption)}</figcaption></figure>")


class Doc:
    def __init__(self, ch: str) -> None:
        self.ch = ch
        self.toc: list[tuple[str, str]] = []   # (id, text) of level-2 headings
        self.pending_fig: list[tuple[str, str]] = []

    def blocks(self, lines: list[str], depth: int = 0) -> str:
        out: list[str] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            s = line.strip()
            if not s or s == "---" or s in ("<br>", "</div>", "</p>") or s.startswith(("<div", "<sub", "<!--")) \
                    or s.startswith(("![", "[![")) or re.match(r"^\*\*\[.+\]\(#.+\*\*$", s):   # badges, link bar
                i += 1
                continue
            if s.startswith(("<img", "<p")):
                m = re.search(r'<img src="([^"]+)" alt="([^"]*)"', s)
                if m and (ROOT / m.group(1)).exists() and "banner" not in m.group(1) and "footer" not in m.group(1):
                    out.append(figure(Path(m.group(1)).name, m.group(2), "wide"))
                i += 1
                continue
            if s.startswith("```"):
                indent = len(line) - len(line.lstrip())
                body = []
                i += 1
                while i < len(lines) and not lines[i].strip().startswith("```"):
                    body.append(lines[i][indent:] if lines[i][:indent].strip() == "" else lines[i].lstrip())
                    i += 1
                i += 1
                out.append(f"<pre><code>{html.escape(chr(10).join(body))}</code></pre>")
                self._figs(out)
                continue
            if m := re.match(r"^(#{1,4})\s+(.*)$", s):
                level, text = len(m.group(1)), m.group(2).strip()
                i += 1
                if level == 1 and depth == 0:
                    continue   # the chapter title replaces the file's own title
                hid = f"{self.ch}-{slug(text)}"
                if level == 2:
                    self.toc.append((hid, text))
                out.append(f'<h{level} id="{hid}">{inline(text, self.ch)}</h{level}>')
                self.pending_fig = FIGURES.get(hid, [])
                continue
            if s.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(lines[i].strip())
                    i += 1
                out.append(self.table(rows))
                self._figs(out)
                continue
            if LIST_RX.match(line):
                j, region = i, []
                while j < len(lines):
                    ln = lines[j]
                    if not ln.strip():
                        nxt = next((x for x in lines[j + 1:] if x.strip()), "")
                        if nxt and (nxt.startswith((" ", "\t")) or LIST_RX.match(nxt)):
                            region.append(ln)
                            j += 1
                            continue
                        break
                    if ln.startswith((" ", "\t")) or LIST_RX.match(ln):
                        region.append(ln)
                        j += 1
                        continue
                    break
                out.append(self.list_html(region, depth))
                i = j
                self._figs(out)
                continue
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4}\s|```|\||<)", lines[i].strip()) \
                    and not LIST_RX.match(lines[i]):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{inline(' '.join(para), self.ch)}</p>")
            self._figs(out)
        return "\n".join(out)

    def _figs(self, out: list[str]) -> None:
        for f, cap in self.pending_fig:
            out.append(figure(f, cap, "phone" if "phone" in f else ""))
        self.pending_fig = []

    def table(self, rows: list[str]) -> str:
        def cells(r: str) -> list[str]:
            return [c.strip() for c in re.split(r"(?<!\\)\|", r.strip().strip("|"))]
        head, body = cells(rows[0]), [cells(r) for r in rows[2:]]
        th = "".join(f"<th>{inline(c, self.ch)}</th>" for c in head)
        trs = "".join("<tr>" + "".join(f"<td>{inline(c, self.ch)}</td>" for c in r) + "</tr>" for r in body)
        cls = ' class="cmd"' if len(head) == 2 and head[0].lower().startswith(("say", "symptom", "where")) else ""
        return f"<table{cls}><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>"

    def list_html(self, region: list[str], depth: int) -> str:
        base = len(region[0]) - len(region[0].lstrip())
        ordered = region[0].strip()[0].isdigit()
        items: list[list[str]] = []
        for ln in region:
            m = LIST_RX.match(ln)
            if m and len(m.group(1)) == base:
                content_indent = len(m.group(1)) + len(m.group(2)) + 1
                items.append([" " * content_indent + m.group(3)])
                items[-1].append(f"\x01{content_indent}")
            elif items:
                items[-1].append(ln)
        parts = []
        for it in items:
            ci = int(next(x for x in it if x.startswith("\x01"))[1:])
            body = [x for x in it if not x.startswith("\x01")]
            body = [x[ci:] if x[:ci].strip() == "" else x.lstrip() for x in body]
            inner = Doc(self.ch)
            rendered = inner.blocks(body, depth + 1)
            if rendered.count("<p>") == 1 and rendered.startswith("<p>") and rendered.endswith("</p>"):
                rendered = rendered[3:-4]
            parts.append(f"<li>{rendered}</li>")
        tag = "ol" if ordered else "ul"
        return f"<{tag}>{''.join(parts)}</{tag}>"


# ---- the book ---------------------------------------------------------------------------
CSS = """
@page { size: A4; margin: 20mm 17mm 20mm 17mm;
  @bottom-left { content: "MAX guide"; font: 8.5pt 'Segoe UI', sans-serif; color: #8a90a6; }
  @bottom-right { content: counter(page); font: 8.5pt 'Segoe UI', sans-serif; color: #8a90a6; } }
@page cover { margin: 0; @bottom-left { content: none } @bottom-right { content: none } }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; font-family: 'Segoe UI Variable Text', 'Segoe UI', system-ui, sans-serif; font-size: 10.4pt;
  line-height: 1.55; color: #161b2e; }
.cover { page: cover; width: 210mm; height: 297mm; background: #0d1222; color: #eef0f8; position: relative;
  overflow: hidden; display: flex; flex-direction: column; justify-content: center; padding: 0 22mm; }
.cover .glow { position: absolute; width: 170mm; height: 170mm; left: -40mm; top: 40mm; border-radius: 50%;
  background: radial-gradient(circle, rgba(116,104,242,.38), rgba(116,104,242,0) 65%); }
.cover svg { width: 46mm; height: 46mm; position: relative; }
.cover h1 { font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif; font-size: 58pt; font-weight: 700;
  letter-spacing: .02em; margin: 10mm 0 2mm; position: relative; }
.cover .sub { font-size: 17pt; color: #c9cee0; margin: 0 0 4mm; position: relative; max-width: 150mm; line-height: 1.35; }
.cover .what { font-size: 11pt; color: #8f96b2; max-width: 140mm; position: relative; }
.cover .meta { position: absolute; bottom: 20mm; left: 22mm; right: 22mm; font-size: 9.5pt; color: #8f96b2;
  display: flex; justify-content: space-between; border-top: 1px solid #2a3150; padding-top: 4mm; }
.contents { break-before: page; }
.contents h2 { font-size: 20pt; margin: 0 0 6mm; }
.contents ol { list-style: none; padding: 0; margin: 0; counter-reset: ch; }
.contents > ol > li { margin: 0 0 4.5mm; break-inside: avoid; }
.contents .ct { font-weight: 600; font-size: 12pt; color: #161b2e; text-decoration: none; }
.contents .num { display: inline-block; width: 9mm; color: #7468f2; font-weight: 700; }
.contents .intro { color: #5b6378; margin: .5mm 0 1.2mm 9mm; font-size: 9.6pt; }
.contents ul { columns: 2; column-gap: 8mm; margin: 0 0 0 9mm; padding: 0; list-style: none; font-size: 9.3pt; }
.contents ul a { color: #3a4160; text-decoration: none; }
section.chapter { break-before: page; }
.chap-head { border-bottom: 2px solid #e3e5f2; padding-bottom: 5mm; margin-bottom: 7mm; }
.chap-head .n { color: #7468f2; font-weight: 700; font-size: 10pt; letter-spacing: .04em; }
.chap-head h1 { font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif; font-size: 25pt; line-height: 1.15;
  margin: 1mm 0 2mm; font-weight: 700; }
.chap-head p { color: #5b6378; margin: 0; font-size: 11pt; }
h2 { font-family: 'Segoe UI Variable Display', 'Segoe UI', sans-serif; font-size: 15pt; margin: 9mm 0 2.5mm;
  break-after: avoid; color: #1d2240; }
h3 { font-size: 12pt; margin: 6mm 0 2mm; break-after: avoid; color: #1d2240; }
h4 { font-size: 10.5pt; margin: 5mm 0 1.5mm; break-after: avoid; }
p { margin: 0 0 2.6mm; orphans: 3; widows: 3; }
a { color: #4b44c9; text-decoration: none; }
ul, ol { margin: 0 0 3mm; padding-left: 6mm; }
li { margin: 0 0 1.4mm; }
li > p { margin-bottom: 1.4mm; }
strong { font-weight: 600; color: #10142a; }
code { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 8.9pt; background: #f1f2f8; border-radius: 3px;
  padding: .2mm 1mm; color: #2c2f6b; }
pre { background: #121729; color: #e6e9f5; border-radius: 6px; padding: 3.2mm 4mm; margin: 0 0 3.5mm;
  white-space: pre-wrap; word-break: break-word; break-inside: avoid; }
pre code { background: none; color: inherit; padding: 0; font-size: 8.2pt; line-height: 1.5; }
table { width: 100%; border-collapse: collapse; margin: 1mm 0 4mm; font-size: 9.4pt; line-height: 1.45; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { text-align: left; font-weight: 600; background: #eef0fa; color: #1d2240; padding: 1.8mm 2.4mm;
  border-bottom: 1px solid #d5d8ea; }
td { padding: 1.8mm 2.4mm; border-bottom: 1px solid #e6e8f2; vertical-align: top; }
table.cmd td:first-child { width: 42%; font-weight: 500; }
figure { margin: 2mm 0 5mm; break-inside: avoid; text-align: center; }
figure img { max-width: 100%; border-radius: 6px; border: 1px solid #dfe2ee; }
figure img { width: 86%; }
figure.wide img { width: 92%; }
figure.phone img { width: 52mm; }
figcaption { font-size: 8.8pt; color: #5b6378; margin-top: 1.6mm; }
"""

LOGO = """<svg viewBox="0 0 512 512" xmlns="http://www.w3.org/2000/svg"><defs><radialGradient id="o" cx="0.36" cy="0.32"
r="0.78"><stop offset="0" stop-color="#9DF6F2"/><stop offset="0.28" stop-color="#3CD6DC"/><stop offset="0.62"
stop-color="#7468F2"/><stop offset="1" stop-color="#2A1E86"/></radialGradient></defs><circle cx="256" cy="256" r="246"
fill="url(#o)"/><path d="M146 348V180q0-28 23-13l87 92 87-92q23-15 23 13v168" fill="none" stroke="#fff"
stroke-width="42" stroke-linecap="round" stroke-linejoin="round"/></svg>"""


def version() -> str:
    m = re.search(r'^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else ""


def build_html() -> str:
    chapters, contents = [], []
    for n, (cid, path, title, intro) in enumerate(CHAPTERS, 1):
        if not path.exists():
            continue
        doc = Doc(cid)
        body = doc.blocks(path.read_text(encoding="utf-8").splitlines())
        label = "Appendix" if title.startswith("Appendix") else f"Chapter {n}"
        name = title.removeprefix("Appendix: ")
        chapters.append(f'<section class="chapter" id="ch-{cid}"><div class="chap-head"><div class="n">{label}</div>'
                        f"<h1>{html.escape(name)}</h1><p>{html.escape(intro)}</p></div>{body}</section>")
        subs = "".join(f'<li><a href="#{h}">{inline(t, cid)}</a></li>' for h, t in doc.toc)
        num = "A" if label == "Appendix" else str(n)
        contents.append(f'<li><span class="num">{num}</span><a class="ct" href="#ch-{cid}">{html.escape(name)}</a>'
                        f'<div class="intro">{html.escape(intro)}</div><ul>{subs}</ul></li>')
    today = date.today().strftime("%B %Y")
    cover = (f'<section class="cover"><div class="glow"></div>{LOGO}<h1>MAX</h1>'
             '<p class="sub">Complete guide: setup, everyday use and how it works</p>'
             '<p class="what">One voice assistant for your Windows laptop, Android phone and iPad. It opens apps, '
             'sends WhatsApp messages and texts, sets alarms, controls windows and answers questions, on whichever '
             'device you mean.</p>'
             f'<div class="meta"><span>Version {version()}</span><span>{today}</span></div></section>')
    toc = f'<section class="contents"><h2>Contents</h2><ol>{"".join(contents)}</ol></section>'
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>MAX guide</title>'
            f"<style>{CSS}</style></head><body>{cover}{toc}{''.join(chapters)}</body></html>")


def browser() -> str:
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if Path(p).exists():
            return p
    sys.exit("Microsoft Edge or Google Chrome is needed to print the PDF.")


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = Path(args[0]) if args else ROOT / "dist" / "MAX_Complete_Project_Guide.pdf"
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "guide.html"
        page.write_text(build_html(), encoding="utf-8")
        if "--html" in sys.argv:
            (out.with_suffix(".html")).write_text(page.read_text(encoding="utf-8"), encoding="utf-8")
        subprocess.run([browser(), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        "--allow-file-access-from-files", f"--user-data-dir={Path(tmp) / 'profile'}",
                        "--virtual-time-budget=4000", f"--print-to-pdf={out}", page.as_uri()],
                       check=True, capture_output=True, timeout=180)
    if not out.exists() or out.stat().st_size < 10_000:
        print("The browser didn't write the PDF.", file=sys.stderr)
        return 1
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
