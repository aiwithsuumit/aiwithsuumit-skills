---
name: aiwithsuumit-documentary
description: "Turn any script into a narrated history-documentary video (MP4) that switches visual style line by line: Maps (vintage parchment maps, glowing countries, routes), Evidence board (typed titles, polaroids, red stamps), Vintage (old-film archive look), Vox-style (colour panel + photo + caption), keyword Slams, paper Cards, Diagrams, Timelines and Counters. Use whenever someone shares a script or topic and wants a documentary, history, geography, biography, 'how X became Y' or explainer video for YouTube or Shorts. By AI with Suumit."
---

# AI with Suumit Documentary

The person gives you a **script** (or just a topic). You turn it into a documentary video where every line of
narration gets the visual style that suits it, like professional history channels. Everything is drawn in Python
(Pillow + numpy) and encoded with ffmpeg: no paid tools, no AI video generator.

The people using this skill are usually **beginners**. Talk to them in plain language, no jargon, and do the
technical work yourself. Never ask them to edit code.

**Before writing code, read `examples/dubai/dubai_doc.py`.** It is a complete, tested 60-second documentary
("How a Pearl Village Became Dubai") that uses every style. Copy its structure for new videos.

## Step 0 · Set up (once, silently)
```bash
pip install pillow numpy imageio-ffmpeg
```
`imageio-ffmpeg` brings its own ffmpeg (no Homebrew, no admin password). If pip refuses ("externally managed"):
`python3 -m venv ~/.venvs/doc && ~/.venvs/doc/bin/pip install pillow numpy imageio-ffmpeg`, then use
`~/.venvs/doc/bin/python`. Fonts and world map data are already inside the skill (`fonts/`, `data/`).
Do not tell the person about this step unless it fails.

## Step 1 · The script
- If they pasted a script, use it **word for word**. Split it into one sentence per line. Fix only obvious typos,
  and say what you changed.
- If they gave only a topic, write a script: 60-120 seconds, short spoken sentences, a hook in the first line,
  a turning point ("Then, in the 1930s… disaster."), and a strong last line.
- **Fact-check** dates, numbers and names. Tell them about anything wrong or uncertain. Never invent facts.
- Make a project folder named after the video (e.g. `Dubai Documentary/`) with `script/script.txt`,
  `assets/photos/`, `voiceover/` and `renders/`.

## Step 2 · The SHOT PLAN table (always; then wait for their OK)
Before any code, show the plan as a table, one row per script line:

| # | Narration (short) | Style | What appears on screen | Picture needed? |
|---|---|---|---|---|
| 1 | "In 1833, about 800 people left Abu Dhabi…" | 🗺️ Maps | Gulf map zooms to the UAE coast, pin on Abu Dhabi, red route to Dubai, "1833" chip | No, drawn automatically |
| 3 | "…the Al Maktoum family, still rule it today." | 🗂️ Evidence board | Typed title "THE AL MAKTOUM FAMILY", polaroid, stamp "RULING SINCE 1833" | Optional photo |
| 4 | "…Dubai lived on one thing: pearls." | 💥 Slam | Huge word PEARLS on crimson, a pearl drops in | No |
| 5 | "Divers held their breath…" | 🎞️ Vintage | Old-film shot of pearl divers, scratches, caption "Pearl diving, early 1900s" | Photo recommended |
| 12 | "He borrowed money to dredge the creek…" | 🟥 Vox-style | Red panel types "He borrowed the money", ships on the right | Photo recommended |

Then add one short line: **"Reply OK to make the video, or tell me what to change."**

### The styles: which line gets which
| Style | Use it for | Function |
|---|---|---|
| 🗺️ **Maps** | places, journeys, trade routes, borders, wars, empires growing. About 35-45% of shots. | `map_shot` |
| 🗂️ **Evidence board** | people, treaties, agreements, documents, key dates ("THE TRIPARTITE PACT, 27 SEPT 1940") | `board_shot` |
| 🎞️ **Vintage** | atmosphere and real moments from the past (people, streets, ships) | `vintage_shot` |
| 🟥 **Vox-style** | a person's decision or action, short punchy facts ("He noticed", "Nobody listened") | `vox_shot` |
| 💥 **Slam** | the single most important word of a line ("PEARLS", "BROKE", "~1%") | `slam_shot` |
| 📜 **Card** | transitions and suspense ("Then… disaster.", "But there was a problem.") | `card_shot` |
| 🔗 **Diagram** | causes and effects, alliances, "A + B led to C" | `diagram_shot` |
| 📅 **Timeline** | several dates in one line | `timeline_shot` |
| 🔢 **Counter** | big numbers that change (800 → 3.5 million) | custom, see `counter_shot` in the example |
| ⬛ **Sober** | death, war, tragedy: plain text, no effects, no music hits | `sober_shot` |

Rules: never the same style more than twice in a row; something must move in every shot; the first shot is
usually a map or a slam (a strong hook); the last shot is an ending card with the title.

### Pictures: honest by default
Maps, boards, slams, cards, diagrams, timelines and counters need **no pictures**: they are drawn automatically.
Vintage, Vox-style and polaroids look best with a real photo:
- Ask the person for photos (put them in `assets/photos/`), or suggest **public-domain** photos (Wikimedia
  Commons, national archives, Library of Congress). Remind them to check the licence.
- Without a photo, use the built-in `illustration(kind)` stand-ins (fort, dhow, diver, creek, skyline, oil,
  port, plane) and caption them "(illustration)", or pick a picture-free style instead.
- **Never** present AI-generated or drawn images as real historical photos, and never draw or generate a
  likeness of a real person. Label any AI image "AI illustration".

## Step 3 · Voice and timing
Ask once: *"Do you have a voiceover? You can record your own voice, or make an AI voice (e.g. ElevenLabs,
Epidemic Sound) from the script. If not, I'll make the video timed to the script and you can add the voice later."*
- **With a voiceover** saved as `voiceover/voiceover.mp3` (or .wav): run
  `python <skill>/scripts/align.py script/script.txt voiceover/voiceover.mp3` and move the `timing.json` it writes
  into `voiceover/`. Scenes now follow the real voice. The text in `script.txt` must match what is spoken.
- **Without one**: `estimate_timing(lines)` (about 2.6 words per second) is used automatically.
- Write times inside shots as fractions of the line length (`D[i] * 0.6`), so they still land once a voiceover arrives.

## Step 4 · Build the video file
Copy `examples/dubai/dubai_doc.py` into the project folder as `video.py` and change the BLOCKS (one block per line,
same order as the script), places, title and music moods. Its first lines find the skill's `scripts/` folder;
add the skill's real path there if needed.
```python
from docengine import *            # sys.path must include <skill>/scripts
from docaudio import Score
BLOCKS = [dict(style=map_shot, kinetic=True, args=dict(cam_from=Cam(53, 25.2, 22), cam_to=Cam(54.85, 24.85, 4.4), ...)), ...]
doc = Doc(BLOCKS, TIMING)
doc.cli("my_documentary", music=music, voiceover=VO_or_None)
```
`kinetic=True` puts the narration words on screen (good on maps and vintage shots, not on boards, slams or Vox).

## Step 5 · Check, then render
1. `python video.py stills`: a contact sheet with the middle of every shot. **Look at it yourself** and fix text
   cut off or overlapping, labels outside the frame, highlights on the wrong country, unreadable colours.
2. `python video.py part 0 20`: a quick 20-second test with sound.
3. `python video.py`: the full video in `renders/<name>.mp4`. It uses all CPU cores and takes several minutes;
   run it in the background if your tool has a time limit.
   - **Slow computer or Claude web app?** Prefix with `DRAFT=1` (720p, 24 fps, about 3× faster).
   - **YouTube Shorts / Reels?** Prefix with `VERTICAL=1` (1080×1920; recheck the stills, since layouts are tighter).
4. Pull 3-4 frames from the final MP4 to confirm it, then tell the person where the file is and what they could
   improve next (real photos, their own voice, music volume).

## Toolkit reference (scripts/docengine.py)

**Maps:** `map_shot(img, c, cam_from, cam_to, highlights, labels, pins, routes, year, stamp_spec, distance, move, style)`
- `Cam(lon, lat, span)`: centre and how many degrees of longitude fit across the screen (world ≈ 300,
  a region ≈ 20-40, a country ≈ 5-15, a city ≈ 1-2). The camera glides from `cam_from` to `cam_to`.
- `highlights=[dict(area="JPN", at=1.2, color=RED)]`: countries by ISO3 code or name, regions as `"ARE/Dubay"`.
  `list_areas("ARE")` lists a country's region names (Natural Earth spellings).
- `labels=[(lon, lat, "Persia", at, dict(size=60, italic=False))]`, `pins=[(lon, lat, "Abu Dhabi", at)]`,
  `routes=[([(lon, lat), ...], at, duration, dict(dashed=True))]`, `year=("1833", at)`,
  `distance=((lon, lat), (lon, lat), "8,900 km", at)`, `style="vintage" | "night" | "clean"`.
- Map borders are modern (Natural Earth). For historical borders, say so on screen or use labels and routes instead.

**Other styles:**
- `board_shot(title, photos=[(photo, x, y, width, at, angle, caption)], stamp_spec=(x, y, text, at, {}), subtitle)`
- `vintage_shot(photo, caption, zoom, focus)`
- `vox_shot(photo, caption, sub=None, color=(178,40,30), side="left")`: a PNG with transparency (cut-out person
  or object) sits on paper with a shadow; a normal photo fills the right side.
- `slam_shot(word, pre, color, graphic, at)` · `card_shot(txt)` · `sober_shot(txt)` · `photo_shot(photo, zoom, focus, caption)`
- `diagram_shot(nodes={key: (x, y, label, at, color)}, links=[(a, b, at, dashed)], title)`
- `timeline_shot(events=[(year, label, at, photo_or_None)])`: with photos, each date gets a small polaroid above it.
- Extras to layer on any shot (see `uae_oil_shot` in the example): `flag(img, cx, cy, width, p, stripes, hoist, t=c["T"])`
  draws a waving national flag (UAE: `stripes=[(0,115,47), WHITE, BLACK], hoist=((239,51,64), 0.25)`);
  `ships(img, cam, [(lon, lat), ...], c["t"], start, n, speed, size)` sails bobbing ships along a sea route
  (trade, oil exports, fleets, migrations). Keep ship lanes clear of labels.
- `sequence_shot(parts=[(0.0, vintage_shot, {...}), (0.5, anim_shot, {...})])`: two or more styles inside one line
  (e.g. a real photo that dissolves into an animation).
- `anim_shot(kind="diver" | "creek" | "dhows", caption)`: animated drawn scenes in the same sepia archive look
  (diver dropping to the seabed, dhows sailing a creek town and a cargo ship arriving, a dhow fleet at sea).
  Pair them with real photos so the video mixes archive images and motion. Caption them "(animation)".
- **Photos of real people:** use only real, licensed photos, and check identity carefully (many rulers share names:
  compare with a second trusted source such as an official stamp or archive photo). Write the source in assets/photos/CREDITS.txt
  and remind the person that CC BY / CC BY-SA photos need a credit in the video description.
- Positions are in 1920×1080 units, times in seconds from the start of the line.

**Pieces for custom styles** (`def my_shot(img, c): ...`): `paper_texture()`, `crimson_bg()`, `glass_bg()`,
`draw_text(img, xy, text, font(kind, size, weight), ...)` (kinds: serif, italic, type, bold, cond), `stamp()`,
`polaroid()`, `marker_underline()`, `year_chip()`, `pin()`, `route()`, `map_label()`, `pearl()`,
`illustration(kind)`, `load_photo(path)` (archive grade: black & white + warm tint), `cover()`.
In a shot, `c["t"]` = seconds into the shot, `c["dur"]` = shot length, `prog(t, start, duration)` = eased 0→1.

**Doc** handles crossfades (`cut=True` on a block = hard cut), film grain, vignette, fades, parallel rendering,
stills, part renders and the final mix.

## Music and sound (scripts/docaudio.py)
`Score(duration)`, then `mood(t0, t1, name)` per section (curious, calm, tense, dark, hopeful, epic) and
effects on cue: `whoosh` (cuts), `impact` (slams), `stamp`, `typewriter(t0, t1)`, `paper` (polaroids), `pop` (pins),
`riser(t0, t1)` (build-ups), `chime`. With a voiceover the music sits quietly underneath, loudness-normalised for YouTube.

## Quality checklist (before you hand over the video)
- Shot plan was shown and approved; every fact checked; uncertain ones flagged.
- Styles change with the content; no style more than twice in a row; every shot moves.
- No text cut off or covering photos; map labels inside the frame; the right countries highlighted.
- Real photos are licensed; stand-ins and AI images are labelled; no fake photos of real people.
- Serious topics treated soberly.
- Final MP4 checked (frames + duration), and the path given to the person.
