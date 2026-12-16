"""Render MAX's logo (apps/web/icons/*.svg) to every PNG/ICO the apps need.

Uses headless Edge or Chrome (already on Windows) so the PNGs look exactly like the SVGs, gradients included.
    python setup/make_icons.py
Writes: apps/web/icons/{icon-192,icon-512,icon-maskable-512,apple-touch-icon}.png, apps/windows/max.ico,
apps/android/app/src/main/res/mipmap-*/ic_launcher*.png
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ICONS = ROOT / "apps" / "web" / "icons"
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "msedge", "google-chrome", "chromium", "chrome"]
ANDROID_RES = ROOT / "apps" / "android" / "app" / "src" / "main" / "res"
DENSITIES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}


def browser() -> str:
    for b in BROWSERS:
        if Path(b).exists() or shutil.which(b):
            return b
    sys.exit("Edge or Chrome is needed to render the icons.")


def render(svg: Path, size: int, tmp: Path) -> Image.Image:
    """SVG -> RGBA image of size x size (rendered at 2x, then downscaled for clean edges)."""
    big = size * 2 if size < 1024 else size
    page = tmp / f"{svg.stem}-{big}.html"
    page.write_text(f"""<!doctype html><html><head><style>html,body{{margin:0;background:transparent}}
img{{display:block;width:{big}px;height:{big}px}}</style></head><body><img src="{svg.as_uri()}"></body></html>""",
                    encoding="utf-8")
    out = tmp / f"{svg.stem}-{big}.png"
    subprocess.run([browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    "--default-background-color=00000000", f"--window-size={big},{big}",
                    f"--screenshot={out}", page.as_uri()], check=True, capture_output=True, timeout=60)
    img = Image.open(out).convert("RGBA").crop((0, 0, big, big))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        icon, logo, mask = ICONS / "icon.svg", ICONS / "logo.svg", ICONS / "icon-maskable.svg"
        square = tmp / "square.svg"   # full-bleed version for iOS (it rounds the corners itself)
        square.write_text(icon.read_text(encoding="utf-8").replace('rx="116"', 'rx="0"'), encoding="utf-8")

        render(icon, 192, tmp).save(ICONS / "icon-192.png")
        render(icon, 512, tmp).save(ICONS / "icon-512.png")
        render(mask, 512, tmp).save(ICONS / "icon-maskable-512.png")
        render(square, 180, tmp).convert("RGB").save(ICONS / "apple-touch-icon.png")

        win = ROOT / "apps" / "windows"
        win.mkdir(parents=True, exist_ok=True)
        big = render(icon, 256, tmp)
        big.save(win / "max.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
        render(logo, 256, tmp).save(win / "orb.png")

        for name, px in DENSITIES.items():
            d = ANDROID_RES / f"mipmap-{name}"
            d.mkdir(parents=True, exist_ok=True)
            render(icon, px, tmp).save(d / "ic_launcher.png")
            render(logo, px, tmp).save(d / "ic_launcher_round.png")
    print("icons written to", ICONS, "apps/windows and", ANDROID_RES)


if __name__ == "__main__":
    main()
