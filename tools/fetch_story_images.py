#!/usr/bin/env python3
"""Fetch a thumbnail image per Bollywood Buzz story and record it in data.json.

For each story missing a local image, fetches the first/primary source URL
(short timeout, browser User-Agent), extracts the publisher's og:image (or
twitter:image), downloads it, resizes to ~1600px wide JPEG (quality 85), and
stores it as images/<story-id>.jpg. Records in the story entry:
  "image": "images/<id>.jpg"          (relative path, served from the repo)
  "image_credit": "<Outlet>"          (publisher the thumbnail came from)
  "image_kind": "photo" | "placeholder"

If og:image is missing/unreachable/blocked, falls back to a per-topic
branded placeholder graphic (clearly a graphic, never a fake "news" photo).

Thumbnails are the publishers' own images shown small and linking back to
their articles (standard aggregator practice) — always attributed, always
self-hosted (never hotlinked).

Usage:
    python3 fetch_story_images.py            # backfill all stories in data.json
    python3 fetch_story_images.py --ids a b  # only these story ids
Can also be imported: from fetch_story_images import ensure_images; ensure_images(stories)

Requires: Python standard library + Pillow.
"""
from __future__ import annotations

import html as ihtml
import io
import json
import os
import re
import sys
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_JSON = os.path.join(BASE, "data.json")
IMG_DIR = os.path.join(BASE, "images")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
TIMEOUT = 10
TARGET_W = 1600
JPEG_Q = 85

OG_RE = re.compile(
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE)
OG_RE2 = re.compile(
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
    re.IGNORECASE)
TW_RE = re.compile(
    r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE)
TW_RE2 = re.compile(
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']twitter:image["\']',
    re.IGNORECASE)

TOPIC_COLORS = {
    "bollywood": ((74, 10, 24), (140, 20, 45)),
    "hollywood": ((20, 16, 48), (70, 50, 140)),
    "box-office": ((90, 55, 5), (180, 120, 20)),
    "trailer": ((60, 10, 70), (130, 30, 140)),
    "celeb": ((100, 15, 40), (190, 60, 90)),
    "ott": ((10, 50, 70), (25, 120, 160)),
    "music": ((70, 20, 90), (150, 70, 180)),
    "tv": ((15, 70, 60), (35, 150, 130)),
    "general": ((50, 10, 20), (120, 25, 45)),
}


def fetch(url: str) -> tuple[bytes, str] | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Accept-Language": "en-IN,en;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            ctype = r.headers.get("Content-Type", "")
            data = r.read(12_000_000)  # 12MB cap (HD originals)
        return data, ctype
    except Exception as e:
        print(f"    fetch failed: {e}", file=sys.stderr)
        return None


def og_image_url(page_html: str) -> str | None:
    for rx in (OG_RE, OG_RE2, TW_RE, TW_RE2):
        m = rx.search(page_html)
        if m:
            return ihtml.unescape(m.group(1)).strip()
    return None


def resize_jpeg(raw: bytes, dest: str) -> bool:
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as e:
        print(f"    not an image: {e}", file=sys.stderr)
        return False
    w, h = im.size
    # Reject tiny/generic icons (e.g. aggregator logos from RSS redirects) —
    # they make poor 16:9 thumbnails. Caller tries the next source.
    if w < 400 or h < 200:
        print(f"    image too small ({w}x{h}) — skipping", file=sys.stderr)
        return False
    if w > TARGET_W:
        im = im.resize((TARGET_W, int(h * TARGET_W / w)), Image.LANCZOS)
    im.save(dest, "JPEG", quality=JPEG_Q, optimize=True, progressive=True)
    return True


def make_placeholder(topic: str, dest: str) -> None:
    from PIL import Image, ImageDraw
    W, H = 1600, 900
    c1, c2 = TOPIC_COLORS.get(topic, TOPIC_COLORS["general"])
    im = Image.new("RGB", (W, H), c1)
    px = im.load()
    for y in range(H):
        t = y / H
        for x in range(0, W, 4):
            r = int(c1[0] + (c2[0] - c1[0]) * t)
            g = int(c1[1] + (c2[1] - c1[1]) * t)
            b = int(c1[2] + (c2[2] - c1[2]) * t)
            for dx in range(4):
                if x + dx < W:
                    px[x + dx, y] = (r, g, b)
    d = ImageDraw.Draw(im)
    label = topic.upper() if topic else "NEWS"
    try:
        from PIL import ImageFont
        f_big = ImageFont.load_default(size=44)
        f_med = ImageFont.load_default(size=30)
        f_small = ImageFont.load_default(size=20)
    except Exception:
        f_big = f_med = f_small = None
    d.rectangle([0, H - 34, W, H], fill=(255, 255, 255))
    d.text((40, H // 2 - 70), "BOLLYWOOD BUZZ", fill=(255, 255, 255), font=f_big)
    d.text((40, H // 2 + 5), label, fill=(255, 226, 170), font=f_med)
    d.text((40, H - 28), "Illustrative graphic — photo: see source links",
           fill=(90, 100, 140), font=f_small)
    im.save(dest, "JPEG", quality=JPEG_Q, optimize=True)


def story_image(story: dict, force: bool = False) -> tuple[str, str]:
    """Fetch/build the story image. Returns (image_path, kind)."""
    sid = story["id"]
    dest = os.path.join(IMG_DIR, f"{sid}.jpg")
    rel = f"images/{sid}.jpg"
    if not force and os.path.exists(dest) and os.path.getsize(dest) > 0:
        return rel, story.get("image_kind", "photo")

    os.makedirs(IMG_DIR, exist_ok=True)
    sources = story.get("sources") or []
    for src in sorted(sources, key=lambda s: 'news.google.com' in (s.get('url') or ''))[:4]:  # direct outlet URLs first (Google News redirects hide og:image)
        url = src.get("url") or ""
        if not url.startswith("http"):
            continue
        print(f"  trying {src.get('outlet')}: {url[:70]}")
        got = fetch(url)
        if not got:
            continue
        page, ctype = got
        if "html" not in ctype and not page[:200].lower().lstrip().startswith(b"<"):
            # URL was itself an image/document — use directly
            if resize_jpeg(page, dest):
                story["image_credit"] = src.get("outlet", "")
                return rel, "photo"
            continue
        try:
            html_text = page.decode("utf-8", errors="ignore")
        except Exception:
            continue
        img_url = og_image_url(html_text)
        if not img_url:
            print("    no og:image found", file=sys.stderr)
            continue
        if img_url.startswith("//"):
            img_url = "https:" + img_url
        got2 = fetch(img_url)
        if not got2:
            continue
        if resize_jpeg(got2[0], dest):
            story["image_credit"] = src.get("outlet", "")
            return rel, "photo"
        print("    image download/resize failed", file=sys.stderr)

    # fallback: branded topic placeholder
    topic = (story.get("topics") or ["general"])[0]
    make_placeholder(topic, dest)
    return rel, "placeholder"


def ensure_images(stories: list[dict], only_ids: set[str] | None = None,
                  force: bool = False) -> dict:
    """Ensure every story has an image; updates story dicts in place.
    Returns counts {'photo': n, 'placeholder': n, 'skipped': n}."""
    counts = {"photo": 0, "placeholder": 0, "skipped": 0}
    for st in stories:
        if only_ids is not None and st["id"] not in only_ids:
            counts["skipped"] += 1
            continue
        dest = os.path.join(IMG_DIR, f"{st['id']}.jpg")
        if not force and os.path.exists(dest) and st.get("image"):
            counts["skipped"] += 1
            continue
        print(f"[{st['id']}] {st['headline'][:60]}")
        rel, kind = story_image(st, force=force)
        st["image"] = rel
        st["image_kind"] = kind
        counts[kind] += 1
    return counts


def main() -> int:
    ids = None
    force = False
    args = [a for a in sys.argv[1:] if not a.startswith("-") or True]
    if "--force" in sys.argv:
        force = True
    pos = [a for a in sys.argv[1:] if not a.startswith("--")]
    if pos:
        ids = set(pos)
    with open(DATA_JSON, encoding="utf-8") as f:
        data = json.load(f)
    counts = ensure_images(data["stories"], only_ids=ids, force=force)
    with open(DATA_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("done:", counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
