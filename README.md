# Bollywood Buzz

A static, mobile-friendly dashboard of Bollywood (first) and Hollywood news, published via GitHub Pages.
No build step, no API keys, no backend — just Python (standard library only) + static files.
Modelled on Patna Pulse (same collector/scorer/dashboard pattern, cinema branding).

**Live site:** https://niteshlhsnda-droid.github.io/bollywood-buzz/
**Instagram:** https://www.instagram.com/sia.aesthetic_baddie/ (pivot in progress — handle change is a founder in-app tap)

## What it shows

- Newest stories first (Bollywood before Hollywood-only stories on the same day; roughly 80/20 focus),
  covering the last 7 days.
- Every story card shows its headline, date, topic tags (bollywood, hollywood, box-office,
  trailer, celeb, ott, music, tv), a thumbnail credited to its publisher, and every source link found.
- A **genuineness badge** based purely on how many *independent outlets* reported the same story:
  - 🟢 **Verified** — 3 or more independent outlets
  - 🟡 **Corroborated** — 2 independent outlets
  - ⚪ **Single source** — 1 outlet; treat with caution

**Important:** corroboration counts how many outlets reported a story. It is *not* proof
the story is true. Always open the source links and judge for yourself. This disclaimer is also shown on the site.

## How it works

```
python3 generate.py              # collects RSS + merges curated.json -> data.json (+ images/)
python3 tools/publish_data_json.py  # pushes data.json + new images/ to this repo
```

1. **RSS collection** — Google News RSS (Bollywood, Hindi cinema, Bollywood in Hindi, Hollywood)
   plus direct outlet feeds (Bollywood Hungama, Koimoi, Indian Express entertainment,
   Hindustan Times entertainment, Times of India entertainment, Hollywood Reporter, Variety).
   Items from the last 7 days are clustered by headline keyword overlap.
2. **Hand-verified items** — `curated.json` (starts empty) holds stories collected via web/social
   search, each with real source URLs. These are always shown, even when single-source.
3. **Scoring** — outlets deduplicated, badge assigned from distinct-outlet count.
   Auto-collected clusters with only one outlet are dropped.
4. **Thumbnails** — publisher `og:image` fetched per story into `images/` (direct outlet
   URLs tried before Google News redirects), branded placeholder graphic as fallback.
   Thumbnails are credited to their publisher on the site and link back to the article.

`index.html` + `styles.css` + `app.js` render `data.json` with topic chips, genuineness
filters, search, and WhatsApp-first share buttons (UTM-tagged).

## Files

| File | Purpose |
|---|---|
| `generate.py` | Collector, deduper, scorer (stdlib only) |
| `curated.json` | Hand-verified stories with real source URLs |
| `data.json` | Generated feed consumed by the page |
| `images/` | Per-story thumbnails (publisher og:image or branded placeholder) |
| `index.html` / `styles.css` / `app.js` | The dashboard |
| `tools/publish_data_json.py` | Hourly sync of data.json + images to GitHub |
| `tools/fetch_story_images.py` | Thumbnail fetcher used by generate.py |
| `NEW-FORMAT.md` | Instagram reel/post format spec for the poster cron |

## Credit & originality

News, headlines and photos belong to their publishers. Bollywood Buzz aggregates and
links out; it never copies article text, never AI-generates celebrity imagery, and credits
the outlet for every thumbnail (site) and photo (Instagram caption).
