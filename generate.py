#!/usr/bin/env python3
"""Bollywood Buzz — story collector and genuineness scorer.

Collects Bollywood (first) + Hollywood news from:
  1. RSS feeds (Google News RSS for Patna/Bihar queries + outlet feeds) — no API key needed.
  2. curated.json — hand-verified items collected via web/social search tools,
     each with real source URLs.

Stories are clustered by headline keyword overlap. Genuineness is a
corroboration heuristic based ONLY on the number of *independent outlets*
reporting the same story:
    3+ outlets -> "verified"
    2 outlets  -> "corroborated"
    1 outlet   -> "single"

This is NOT absolute truth — see README.md and the on-site disclaimer.

Usage:
    python3 generate.py            # writes data.json
    python3 generate.py --no-rss   # curated items only (offline)

Requires only the Python standard library.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

BASE = dt.datetime.now(dt.timezone.utc)
SEVEN_DAYS_AGO = BASE - dt.timedelta(days=7)

RSS_FEEDS = [
    ("Google News — Bollywood",
     "https://news.google.com/rss/search?q=Bollywood&hl=en-IN&gl=IN&ceid=IN%3Aen"),
    ("Google News — Hindi cinema",
     "https://news.google.com/rss/search?q=%22Hindi+cinema%22+OR+%22Hindi+film%22&hl=en-IN&gl=IN&ceid=IN%3Aen"),
    ("Google News — Bollywood (Hindi)",
     "https://news.google.com/rss/search?q=%E0%A4%AC%E0%A5%89%E0%A4%B2%E0%A5%80%E0%A4%B5%E0%A5%81%E0%A4%A1&hl=hi-IN&gl=IN&ceid=IN%3Ahi"),
    ("Google News — Hollywood",
     "https://news.google.com/rss/search?q=Hollywood&hl=en-IN&gl=IN&ceid=IN%3Aen"),
    ("Bollywood Hungama", "https://www.bollywoodhungama.com/feed/"),
    ("Koimoi", "https://www.koimoi.com/feed/"),
    ("The Indian Express", "https://indianexpress.com/section/entertainment/feed/"),
    ("Hindustan Times", "https://www.hindustantimes.com/feeds/rss/entertainment/rssfeed.xml"),
    ("Times of India", "https://timesofindia.indiatimes.com/rssfeeds/1081479906.cms"),
    ("The Hollywood Reporter", "https://www.hollywoodreporter.com/feed/"),
    ("Variety", "https://variety.com/feed/"),
]

# Merge rules for near-duplicate clusters the keyword clustering splits
# (same event, different headline phrasing, or different languages).
# Format: (date, [keywords], into, headline_override)
#   into=None            -> merge matching RSS-only clusters into one story
#   into=<curated slug>  -> merge matching RSS-only clusters into that
#                          hand-verified curated story
#   headline_override    -> headline to use for a merged story (None = keep)
MANUAL_MERGES = []

# RSS-only clusters need at least this many independent outlets to be shown.
# (Curated items are hand-verified, so they are always shown.)
MIN_RSS_OUTLETS = 2

STOPWORDS = set("""
a an the and or of to in on for with at by from as is are was were be been has
have had will would can could should who what when where how why this that these
those it its into over after before between during over under news today live
bollywood hollywood film movie cinema s
""".split())

TOPIC_KEYWORDS = {
    "bollywood": ["bollywood", "hindi cinema", "hindi film", "mumbai film"],
    "hollywood": ["hollywood", "oscars", "oscar", "marvel", "disney", "warner", "paramount", "universal pictures"],
    "box-office": ["box office", "box-office", "collection", "crore worldwide", "opening day", "advance booking"],
    "trailer": ["trailer", "teaser", "first look", "poster launch", "motion poster"],
    "celeb": ["actor", "actress", "star", "celebrity", "wedding", "birthday", "spotted", "airport look"],
    "ott": ["ott", "netflix", "prime video", "amazon prime", "disney+ hotstar", "hotstar", "zee5", "sonyliv", "jiohotstar"],
    "music": ["song", "music", "album", "soundtrack", "singer", "concert"],
    "tv": ["tv show", "television", "bigg boss", "serial", "reality show", "web series"],
}


def fetch_rss():
    """Return list of {title, link, published(datetime|None), outlet}."""
    items = []
    for feed_name, url in RSS_FEEDS:
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "bollywood-buzz/1.0"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                root = ET.fromstring(resp.read())
            for it in root.iter("item"):
                title = (it.findtext("title") or "").strip()
                link = (it.findtext("link") or "").strip()
                src_el = it.find("source")
                outlet = (src_el.text.strip() if src_el is not None and src_el.text
                          else feed_name)
                pub = None
                pub_txt = it.findtext("pubDate")
                if pub_txt:
                    try:
                        pub = parsedate_to_datetime(pub_txt)
                    except Exception:
                        pub = None
                if title and link:
                    items.append({"title": title, "link": link,
                                  "published": pub, "outlet": outlet,
                                  "feed": feed_name})
            print(f"  RSS ok: {feed_name} ({len(items)} total so far)",
                  file=sys.stderr)
        except Exception as exc:  # network / parse failure -> skip feed
            print(f"  RSS failed: {feed_name}: {exc}", file=sys.stderr)
    return items


def tokens(text):
    words = re.findall(r"[a-zA-Z\u0900-\u097F]{4,}", text.lower())
    return {w for w in words if w not in STOPWORDS}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def cluster_items(items):
    """Single-link clustering of RSS items by headline token overlap."""
    clusters, used = [], [False] * len(items)
    toks = [tokens(i["title"]) for i in items]
    for i, item in enumerate(items):
        if used[i]:
            continue
        used[i] = True
        cluster = [item]
        changed = True
        while changed:
            changed = False
            for j, other in enumerate(items):
                if used[j]:
                    continue
                if any(jaccard(toks[j], tokens(m["title"])) >= 0.25
                       for m in cluster):
                    used[j] = True
                    cluster.append(other)
                    toks[j] = toks[j] | tokens(other["title"])
                    changed = True
        clusters.append(cluster)
    return clusters


def tag_topics(text):
    low = text.lower()
    found = []
    for t, kws in TOPIC_KEYWORDS.items():
        if any(re.search(r"\b" + re.escape(k) + r"\w*", low) for k in kws):
            found.append(t)
    return found or ["bollywood"]


def outlet_key(outlet):
    """Normalize outlet names so the same outlet isn't double-counted."""
    o = outlet.lower()
    o = re.sub(r"\s*\(.*?\)\s*", " ", o)   # drop parentheticals
    o = re.sub(r"^(facebook|instagram|youtube|x|threads)\s+", "", o)
    o = re.sub(r"[^a-z0-9 ]", "", o)
    return re.sub(r"\s+", " ", o).strip()


def type_for_url(url, declared="news"):
    """Map a source URL to the frontend's source-type vocabulary so social
    links render with their platform icon/label instead of a generic link."""
    u = (url or "").lower()
    if "facebook.com" in u or "fb.watch" in u:
        return "facebook"
    if "instagram.com" in u:
        return "instagram"
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    if "x.com" in u or "twitter.com" in u:
        return "x"
    if "threads.com" in u or "threads.net" in u:
        return "threads"
    return declared or "news"


def genuineness(source_count):
    if source_count >= 3:
        return "verified", "Verified"
    if source_count == 2:
        return "corroborated", "Corroborated"
    return "single", "Single source"


DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def _strip_outlet_suffix(h: str) -> str:
    """Remove trailing ' - Outlet' / ' | Outlet' style suffixes."""
    h = h.strip()
    for sep in (" | ", " — ", " – "):
        if sep in h:
            h = h.rsplit(sep, 1)[0].strip()
    m = re.search(r"\s+-\s+([A-Z][A-Za-z. ]{1,40})$", h)
    if m and len(h) - m.start() < 45:
        h = h[: m.start()].strip()
    return h


def _sentence_case(s: str) -> str:
    s = s.strip()
    if not s:
        return s
    return s[0].upper() + s[1:] if not DEVANAGARI.search(s) else s


def _ensure_period(s: str) -> str:
    s = s.rstrip()
    if not s.endswith((".", "!", "?", "।")):
        s += "।" if DEVANAGARI.search(s) else "."
    return s


def _reporting_line(outlets: list, hindi: bool) -> str:
    uniq = list(dict.fromkeys(outlets))
    n = len(uniq)
    if hindi:
        if n == 1:
            return f"अब तक {uniq[0]} ने इस ख़बर को प्रकाशित किया है।"
        if n == 2:
            return f"इसे {uniq[0]} और {uniq[1]} ने रिपोर्ट किया है।"
        return (f"इसे {n} मीडिया संस्थानों ने कवर किया है, जिनमें "
                f"{uniq[0]} और {uniq[1]} शामिल हैं।")
    if n == 1:
        return f"So far carried by {uniq[0]}."
    if n == 2:
        return f"Covered by {uniq[0]} and {uniq[1]}."
    return f"Covered by {n} outlets, including {uniq[0]} and {uniq[1]}."


def _topic_line(topics: list, hindi: bool) -> str | None:
    """One safe context line derived ONLY from the tagged topic — no new facts."""
    if not topics:
        return None
    t = topics[0]
    notes = {
        "bollywood": "बॉलीवुड से जुड़ी ख़बर।" if hindi else "A Bollywood story.",
        "hollywood": "हॉलीवुड से जुड़ी ख़बर।" if hindi else "A Hollywood story.",
        "box-office": "बॉक्स ऑफ़िस से जुड़ी ख़बर।" if hindi else "A box-office story.",
        "trailer": "ट्रेलर/टीज़र से जुड़ी ख़बर।" if hindi else "A trailer/teaser story.",
        "celeb": "सेलेब्रिटी से जुड़ी ख़बर।" if hindi else "A celebrity story.",
        "ott": "OTT से जुड़ी ख़बर।" if hindi else "An OTT story.",
        "music": "संगीत से जुड़ी ख़बर।" if hindi else "A music story.",
        "tv": "TV से जुड़ी ख़बर।" if hindi else "A TV story.",
    }
    return notes.get(t)


def build_brief(story: dict) -> str:
    """2-3 sentence brief in the story's own language, derived ONLY from
    collected story data (headline, outlets, topics). Never copies source
    text; never invents facts beyond the data."""
    headline = story.get("headline", "").strip()
    hindi = bool(DEVANAGARI.search(headline))
    core = _strip_outlet_suffix(headline)
    s1 = _ensure_period(_sentence_case(core))
    outlets = [s.get("outlet", "").strip() for s in story.get("sources", [])]
    outlets = [o for o in outlets if o]
    parts = [s1]
    topic = _topic_line(story.get("topics", []), hindi)
    if topic and len(s1) < 140:
        parts.append(topic)
    parts.append(_reporting_line(outlets, hindi))
    return " ".join(parts)


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:60] or "story"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-rss", action="store_true",
                    help="skip RSS fetching, use curated items only")
    args = ap.parse_args()

    curated = json.load(open("curated.json", encoding="utf-8"))
    print(f"Loaded {len(curated)} curated items", file=sys.stderr)

    rss_items = [] if args.no_rss else fetch_rss()
    fresh = [i for i in rss_items
             if i["published"] is None or i["published"] >= SEVEN_DAYS_AGO]
    print(f"{len(fresh)} RSS items within 7 days", file=sys.stderr)

    stories = []
    for c in curated:
        stories.append({
            "headline": c["headline"],
            "summary": c["summary"],
            "date": c["date"],
            "topics": c.get("topics") or tag_topics(
                c["headline"] + " " + c["summary"]),
            "sources": [{"outlet": s["outlet"],
                         "type": type_for_url(s["url"], s.get("type")),
                         "url": s["url"]} for s in c["sources"]],
            "curated_tokens": tokens(c["headline"]),
        })

    # Attach fresh RSS items to matching curated stories, else new clusters.
    matched = [False] * len(fresh)
    for s in stories:
        for i, r in enumerate(fresh):
            if matched[i]:
                continue
            if jaccard(s["curated_tokens"], tokens(r["title"])) >= 0.25:
                if not any(src["url"] == r["link"] for src in s["sources"]):
                    s["sources"].append({
                        "outlet": r["outlet"], "type": "news",
                        "url": r["link"]})
                matched[i] = True

    unmatched = [r for i, r in enumerate(fresh) if not matched[i]]
    for cluster in cluster_items(unmatched):
        rep = max(cluster, key=lambda x: len(x["title"]))
        pub_dates = [x["published"] for x in cluster if x["published"]]
        stories.append({
            "headline": rep["title"],
            "summary": "",
            "date": (max(pub_dates).date().isoformat() if pub_dates
                     else BASE.date().isoformat()),
            "topics": sorted(set(tag_topics(" ".join(x["title"] for x in cluster)) + (["hollywood"] if any("Hollywood" in x.get("feed","") for x in cluster) else ["bollywood"]))),
            "sources": [{"outlet": x["outlet"], "type": "news",
                         "url": x["link"]} for x in cluster],
            "curated_tokens": tokens(rep["title"]),
            "is_curated": False,
        })
    for s in stories:
        s.setdefault("is_curated", True)

    # Manual near-duplicate merges (RSS-only stories).
    def mergeable(s):
        return not s["is_curated"]

    def do_merge(base, others):
        for other in others:
            base["sources"].extend(other["sources"])
            base["topics"] = sorted(set(base["topics"]) | set(other["topics"]))
            if not base["summary"] and other["summary"]:
                base["summary"] = other["summary"]
            stories.remove(other)
        # Recompute topics from the final headline so merged topic unions
        # don't accumulate noise.
        base["topics"] = tag_topics(base["headline"] + " " + base["summary"])

    for mdate, keywords, into, headline_override in MANUAL_MERGES:
        if into:
            targets = [s for s in stories
                       if s["is_curated"]
                       and slugify(s["headline"]).startswith(into)]
            group = [s for s in stories
                     if mergeable(s) and s["date"] == mdate
                     and all(k in s["headline"].lower() for k in keywords)]
            if targets and group:
                do_merge(targets[0], group)
                print(f"  merged {len(group)} RSS clusters into curated "
                      f"'{targets[0]['headline'][:60]}'", file=sys.stderr)
        else:
            group = [s for s in stories
                     if mergeable(s) and s["date"] == mdate
                     and all(k in s["headline"].lower() for k in keywords)]
            if len(group) > 1:
                if headline_override:
                    group[0]["headline"] = headline_override
                do_merge(group[0], group[1:])
                print(f"  merged {len(group)} clusters on {mdate} {keywords}",
                      file=sys.stderr)

    # Drop thin RSS-only clusters; keep every hand-verified curated story.
    def outlet_count(s):
        return len({outlet_key(x["outlet"]) for x in s["sources"]})
    before = len(stories)
    stories = [s for s in stories
               if s["is_curated"] or outlet_count(s) >= MIN_RSS_OUTLETS]
    print(f"  filtered {before} -> {len(stories)} stories "
          f"(RSS-only need >={MIN_RSS_OUTLETS} outlets)", file=sys.stderr)

    # Score + shape final stories.
    out_stories = []
    for s in stories:
        seen_urls, uniq_sources = set(), []
        for src in s["sources"]:
            if src["url"] in seen_urls:
                continue
            seen_urls.add(src["url"])
            uniq_sources.append(src)
        outlets = {outlet_key(x["outlet"]) for x in uniq_sources}
        g_key, g_label = genuineness(len(outlets))
        story_out = {
            "id": slugify(s["headline"]),
            "headline": s["headline"],
            "summary": s["summary"],
            "date": s["date"],
            "topics": s["topics"],
            "sources": uniq_sources,
            "source_count": len(outlets),
            "genuineness": g_key,
            "genuineness_label": g_label,
        }
        story_out["brief"] = build_brief(story_out)
        out_stories.append(story_out)

    out_stories.sort(key=lambda x: (x["date"], 0 if "hollywood" in x["topics"] and "bollywood" not in x["topics"] else 1), reverse=True)

    # Disambiguate duplicate ids. slugify() strips non-ASCII, so two Hindi
    # headlines from the same outlet can collapse to one id (e.g. two
    # "dainik-bhaskar" stories), which makes the dedupe list swallow a story
    # that was never posted. Group by base id, keep the first (by headline
    # sort, deterministic across runs) unchanged so existing seen-ids stay
    # valid, and give the rest a short headline-hash suffix.
    by_id: dict[str, list[dict]] = {}
    for st in out_stories:
        by_id.setdefault(st["id"], []).append(st)
    for base, group in by_id.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda st: st["headline"])
        for st in group[1:]:
            digest = hashlib.sha1(st["headline"].encode("utf-8")).hexdigest()[:6]
            st["id"] = f"{base}-{digest}"
    # Absolute fallback: numbered suffixes if a hash still collides.
    used: dict[str, int] = {}
    for st in out_stories:
        if st["id"] in used:
            used[st["id"]] += 1
            st["id"] = f"{st['id']}-{used[st['id']]}"
        else:
            used[st["id"]] = 1

    data = {
        "generated_at": BASE.strftime("%Y-%m-%d %H:%M UTC"),
        "generated_at_ist": (BASE + dt.timedelta(hours=5, minutes=30)
                             ).strftime("%d %b %Y, %I:%M %p IST"),
        "story_count": len(out_stories),
        "method": ("RSS (Google News) + hand-verified web/social collection; "
                   "genuineness = count of independent outlets per story"),
        "stories": out_stories,
    }
    json.dump(data, open("data.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    counts = {}
    for st in out_stories:
        counts[st["genuineness"]] = counts.get(st["genuineness"], 0) + 1
    print(f"Wrote data.json: {len(out_stories)} stories {counts}",
          file=sys.stderr)

    # Thumbnail images: fetch og:image per story (self-hosted in images/),
    # branded placeholder fallback. Only new stories need fetching — existing
    # ids keep their images. Re-save data.json so new image keys persist.
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                        "tools"))
        from fetch_story_images import ensure_images
        img_counts = ensure_images(out_stories)
        json.dump(data, open("data.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print(f"Story images: {img_counts}", file=sys.stderr)
    except Exception as e:
        print(f"Story images skipped: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
