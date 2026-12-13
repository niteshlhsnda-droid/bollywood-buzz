# Bollywood Buzz — Instagram Format Spec

**Status:** NEW (13 Dec 2026 pivot from @sia.aesthetic_baddie). Modelled on Patna Pulse's
NEW-FORMAT-45S.md and on the *format* of large Bollywood buzz pages (e.g. @instantbollywood:
celebrity photo posts, carousels, short emotional/tag-a-friend captions, few hashtags,
many posts a day). We model the format only — never copy their content, photos or captions.

**Brand:** Bollywood Buzz. Bollywood first (~80%), Hollywood second (~20%).
**Site:** https://niteshlhsnda-droid.github.io/bollywood-buzz/ (full stories with sources — link in bio)
**Account:** @sia.aesthetic_baddie (id 17841470266245379) until the founder changes the handle in-app.

## What posts (convertible-story gate)

A story posts ONLY if it is verified/corroborated in `data.json` (2+ independent outlets)
AND carries ONE concrete forwardable fact a fan would send to a friend:

1. **Trailer/teaser/first-look drops** — film + release date.
2. **Box-office numbers** — opening/day-1/weekend collection figure.
3. **Casting / film announcements** — who signed what, release date.
4. **Viral celeb moments** — verified, with a real photo of the actual moment.
5. **OTT release dates** — what drops where, when.
6. **Awards / records / milestones** — the number or the win.

Routine gossip, PR fluff, horoscopes, "spotted at airport" with no fact, and single-source
rumours NEVER fill a slot. If nothing convertible exists, hold — silence beats filler.
Hollywood stories post only when genuinely big for an Indian audience (Marvel, Oscars,
a star Indians follow) — Bollywood keeps ~4 of every 5 posts.

**Denial/rumour check (ship time):** before posting, search the headline; if a principal
or outlet has denied/corrected it, kill the post. Death/health stories: two-wire dateline
check, never an aggregator crawl date; no method detail ever; self-harm guard + Tele-MANAS
14416 line carried over from Patna Pulse.

## Formats (rotate; photo post is the workhorse)

### A. Photo post (default, instantbollywood-style)
- ONE real, relevant HD photo of the actual subject (the star/film/event in the headline),
  sourced from existing media: story's stored `images/<id>.jpg` if it plainly matches and is
  a real photo (not placeholder), else image_search / outlet site / official handles.
  ≥1080px long edge; reject composite graphics with baked-in banners; LOOK at it before use.
  NEVER AI-generated celebrity imagery, NEVER an unrelated/old stock photo presented as the event.
- Square 1080×1080 or portrait 1080×1350 crop; small "BOLLYWOOD BUZZ" gold-on-maroon chip
  bottom-left is allowed on our own graphic treatment, but NO photo credit on the image —
  credit goes in the caption only (founder rule).
- Caption: hook line (question or emotional/tag-a-friend), 1–2 lines of fact, send line,
  reason-to-follow line, ≤5 hashtags, credit line last.

### B. Carousel (2–5 slides)
For box-office journeys, iconic scenes, then-vs-now, cast reveals. Slide 1 = biggest face +
hook text; last slide = question + follow reason. Same photo rules per slide.

### C. Reel ≤45s (Patna Pulse structure)
Hook (first 2s, question) → Lock-in (≤5s, why fans care) → Body 1 → Rehook → Body 2 →
(Rehook → Body 3) → End card (~8s, FOLLOW pill + WhatsApp send line + reason-to-follow).
Hindi/Hinglish voiceover (TTS), never music-only; real HD photos full-screen 1080×1920,
slow Ken Burns; maroon `#2b060f`→`#5c0e22` gradient + gold `#e8b33d` bars overlay;
chip segment names: `BOX OFFICE DHAMAKA`, `TRAILER ALERT`, `CELEB BUZZ`, `OTT UPDATE`,
`HOLLYWOOD BUZZ`, else `BOLLYWOOD BUZZ`. Verify ffprobe: H.264, 1080×1920, AAC present,
≥2.5 Mbps, >1 MB. Extract + LOOK at one frame per segment before posting.

## Caption template (Hinglish, hook-first)

```
🎬 <hook: question ya tag-a-friend line> 👇
<1–2 lines: the forwardable fact, film/star names as searchable keywords>
पूरी ख़बर sources के साथ — link in bio 📰
<ONE prompt: story-specific debate question YA 'Aap kis star ke sabse bade fan ho? 👇' — rotate>
⚠️ Bollywood fan dost ko ye zaroor bhejo 📤
<reason-to-follow line — rotate, never same as previous post:
 (1) 'Follow Bollywood Buzz — agli badi khabar sabse pehle yahin 🎬'
 (2) 'Kal ka box office update miss na ho — Follow Bollywood Buzz 📊'
 (3) 'Is film ka agla update yahin aayega — Follow Bollywood Buzz ✅'
 Name the next concrete thing when known (trailer date, release Friday).>
<MAX 5 hashtags, rotate sets, never same set as previous post:
 Set 1: #Bollywood #BollywoodNews #HindiCinema #BollywoodBuzz #Entertainment
 Set 2: #BoxOffice #Bollywood #MovieUpdate #BollywoodBuzz #Cinema
 Set 3: #Celebrity #BollywoodStars #FilmNews #BollywoodBuzz #Trending>
📸 Photo: <outlet>   ← final line, caption only, never on the image; omit if unknown, never guess
```

## Cadence & caps

- Poster cron every 3 hours in waking hours (see cron body); **max 4 non-breaking posts/day**,
  breaking (big trailer drop, record box office, major verified celeb news) may post immediately.
- Publish budget is a budget, not a target: protect the evening prime window (~19:00–21:00 IST).
- Dead hours 00:00–06:30 IST: non-breaking holds to morning.

## Dedupe & verification (non-negotiable, from Patna Pulse)

- State in `~/workspace/goals/bollywood-buzz-sia-profile-pivot/hidden_files/`:
  `posted_story_ids.json`, `recent_posts.json`.
- Before posting: `instagram-cli posts --account-id 17841470266245379 --limit 10`, read FULL
  captions; same incident already live (even different wording) = mark seen, drop.
  Note previous post's reason-line variant + hashtag set for rotation.
- Post ONCE per run, no --retries. Verify read-back (`posts --limit 10`, caption match;
  new reels can rank below older posts — never judge by rank 1). Only then mark ids seen.
- Clean read-back showing nothing live = ids stay eligible. Ambiguous outcome = mark seen,
  fail closed, report. Rate-limit/write-lock = stop, report, no retry this run.
- rc=0 / media id alone is NEVER proof of posting.

## Hard rules

- Real sourced photos only; never AI fake celebrity imagery; never unrelated photos;
  credit in caption only.
- Never copy @instantbollywood (or any page's) photos, captions or edits.
- No copyrighted music/video clips re-uploaded; trailer stills/posters via outlet photos only.
- Old Sia-era posts: do not delete/archive without founder decision.
