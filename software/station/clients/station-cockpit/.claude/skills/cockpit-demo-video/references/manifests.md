# The project's files, field by field

Contents: [the folder](#the-folder) · [video.json](#videojson) · [a cut](#a-cut-cutspartjson) ·
[a caption spec](#a-caption-spec-captionspartjson) · [voice.json](#voicejson) · [cards.json](#cardsjson) ·
[sound.json](#soundjson) · [a map spec](#a-map-spec) · [what the scripts write](#what-the-scripts-write) ·
[a small project, end to end](#a-small-project-end-to-end)

Paths inside any of these are relative to the project folder unless they start with `/`. Times are seconds.
"The recording's time" is a take's own clock as the picture shows it; "the cut's time" is after a cut has left
stretches out and sped others up; "final time" is in the finished video.

## The folder

```
PROJECT/                      somewhere durable: not a temp or scratch directory
  video.json  sound.json  cards.json  voice.json      you write these
  cuts/PART.json  captions/PART.json  map.json        you write these
  capture.json  captions.json  moves.json             written by capture.py and captions.py
  takes/NAME/{screen.mp4, marks.json, before/}        one folder per take, never reused
  audio/voice/LINE.mp3 (+ made.json, LINE-vN.mp3)     filed by voice.py
  audio/...                                           music beds and effects
  cards/  fonts/  parts/                              drawn, converted and rendered by the scripts
  out/{NAME.mp4, NAME-voice.mp4, cues.json}           the working outputs, overwritten by every run
  versions/LABEL/                                     what keep.py froze; never overwritten
```

## video.json

Read by `assemble.py`; `captions.py` reads its timing fields and part order.

| Field | Default | Meaning |
|---|---|---|
| `out` | `out/video.mp4` | the assembled picture (no sound yet) |
| `cues` | beside `out` | where the cues go |
| `size`, `fps` | `[1920, 1080]`, `60` | the finished frame. A take is scaled whole to fit and centred on `background` |
| `background` | Carbon field `#05080f` | a Carbon name or `#rrggbb` |
| `crossfade` | `0.6` | between parts |
| `overlay_fade` | `0.35` | captions and title, in and out |
| `lead` | `0.3` | a caption is on screen this long before its line starts |
| `gap` | `0.5` | least quiet between two lines; closer stops the assembler |
| `overrun` | `0.3` | a line may be read this long past its caption; longer stops the assembler |
| `card_at` | `0.5` | a card's first line starts this far into the card |
| `fade_in`, `fade_out` | `0.5`, `0.8` | from and to black at the ends |
| `voice`, `voice_dir` | `voice.json`, `audio/voice` | the lines and their audio |
| `captions`, `moves` | `captions.json`, `moves.json` | what `captions.py` wrote |
| `cards_dir`, `parts_dir` | `cards`, `parts` | drawn cards; rendered parts |
| `quality` | `{"parts_crf": 12, "crf": 18, "preset": "slow"}` | parts are encoded nearly lossless, the whole once more |
| `parts` | | the video, in order; each is one of the three kinds below |

**A take part**

```json
{"name": "tour", "take": "takes/tour-3", "cut": "cuts/tour.json",
 "title": {"card": "title", "line": "title", "at": 0.5, "min_hold": 3.0, "linger": 0.75}}
```

`name` is also the `clip` of its captions and moves. `take` is the take's folder or a video file. `cut` is a file, an
inline `{"segments": [...], "fade": 0.4}`, or left out for the whole recording. With `title`, the take's first frame is
held under that card until the title's line has been read and `gap` has passed before the first caption's line (never
shorter than `min_hold`); the card stays `linger` seconds into the moving picture. Use a `title`-type card: it is
transparent.

**A card part**

```json
{"name": "motion", "card": "motion", "line": "motion", "min": 3.2, "accent": true}
```

`card` is a PNG in `cards_dir`. `line` (or `lines`, read one after another, `gap` apart) names voice lines; none is
fine. `accent: true` puts the part's start among the `cards` moments for a sound. Its length is the first of:
`length` (fixed); `runs_on` (so long after its last line *starts*: the line is read on over the next part);
`tail` (so long after its last line *ends*; the default, 1.3, when it is the last part or the next part reads nothing);
otherwise until the next part's first line may start. Never shorter than `min`.

**A made clip**

```json
{"name": "map", "video": "parts/map.mp4",
 "make": ["{scripts}/map_card.py", "map.json", "{times}", "{out}"],
 "lines": ["x0a", "x0b", "x1"], "runs_on": 2.5, "accent": true,
 "moments": {"bench": ["x0a", 1.5], "agent": ["x0b", 1.7], "link": ["x0b", 2.1], "second": ["x1", 0.15]}}
```

`video` is the clip's file. With `make`, the assembler first writes `parts/NAME.times.json` (`length`, and each
moment's seconds from the clip's start) and runs the command; `{scripts}` is this skill's script folder, `{times}` that
file, `{out}` the clip, `{project}` the project. A `.py` command runs under the same Python. Without `make` the file is
used as it is (and, with no lines, for its own length). `moments` hang a time on a line: `["x0a", 1.5]` is 1.5 s after
line `x0a` starts, which is how a place lights up as it is named. Each also goes to the cues as `NAME.MOMENT`.
Length rules are a card's.

## A cut (`cuts/PART.json`)

```json
{"notes": "model 1.5-10.6 real time; rise 10.6-34.6 at 2x; home 98.2-129 at 3x",
 "fade": 0.4,
 "segments": [[1.5, 10.6, 1.0, null], [10.6, 34.6, 2.0, "cut"], [98.2, 129.0, 3.0, "fade"]]}
```

Each segment is `[from, to, speed, join]` in the recording's time. `join` is `null` for the first, `"cut"` where the
take simply runs on (a change of speed, no seam), `"fade"` where it skips ahead (a crossfade of `fade` seconds, which
shortens the cut by that much). Write in `notes` what each stretch shows and why its speed: the next person to touch
the cut needs it. `cut.py CUT.json` prints the table.

## A caption spec (`captions/PART.json`)

```json
{"clip": "tour", "take": "takes/tour-3", "cut": "cuts/tour.json",
 "lag": 0.6, "margin": 0.1, "last": {"before_end": 1.0},
 "captions": [
   {"name": "c1", "mark": "c1 ", "tag": "views_camera"},
   {"name": "c2", "mark": "c2 ", "shift": 1.4, "tag": "bench_place"},
   {"name": "m1", "source": 0.7, "tag": "console_describe"},
   {"name": "x3b", "mark": "k5c ", "text": "72% CPU, 53 °C", "tag": "recorded"},
   {"name": "w5", "mark": "w5 ", "motion": true, "tag": "servos_pose"},
   {"name": "x1", "source": 2.4, "voice": false, "tag": "sites_add"}],
 "moves": [{"mark": "c1 ", "what": "first fly-over"}]}
```

| Field | Meaning |
|---|---|
| `clip` | the part's name in `video.json` |
| `take`, `cut` | the take's folder (for `marks.json`) and the cut |
| `lag` | picture time minus mark time; default the take's own, else 0.6 |
| `margin` | spare quiet between two lines on top of `gap` (0.1: the assembler checks at the limit itself) |
| `last` | when the last caption goes off: `{"before_end": 1.0}` of the cut, or `{"source": T}` in the recording |
| caption `name` | the voice line it shows; its text is the line's without the last full stop |
| caption `mark` or `source` | where it comes on: the first mark that starts with this, or a moment of the recording |
| caption `shift` | seconds added to that |
| caption `text` | its own words where they should differ from the spoken ones |
| caption `tag` | the small line under it: the tool call, or a fact ("recorded 13:46") |
| caption `motion` | `true` while something real moves: the accent bar turns amber |
| caption `speed` | a badge such as `"2×"`; left out, it is set when the caption starts in a sped-up stretch; `null` for none |
| caption `voice` | `false`: shown here, but its line is read by another part (a card whose line `runs_on`) |
| `moves` | camera moves for the whooshes: a mark (or `source`) and what it is |

## voice.json

```json
{"voice": "Brian", "endpoint": "elevenlabs/tts/eleven-v4",
 "settings": {"stability": 0.6, "language_code": "en", "output_format": "mp3_44100_192"},
 "lines": [{"name": "title", "text": "The words exactly as they are to be read."}]}
```

`lines` in reading order; names are short and unique (they name audio files, captions and card PNGs). `voice.py`
notes in `audio/voice/made.json` which words each audio file was made from; the assembler stops when a line's words
have changed since.

## cards.json

```json
{"size": [1920, 1080],
 "caption": {"centre": [959, 962], "wrap": 1480},
 "cards": [
  {"name": "title",  "type": "title",   "word": "PRODUCT", "title": "Console", "sub": "What this video is"},
  {"name": "motion", "type": "chapter", "word": "MOTION",  "title": "Then, the real bench", "colour": "warn"},
  {"name": "end",    "type": "end",     "word": "PRODUCT", "sub": "The line to remember", "links": ["example.org"]}]}
```

`caption.centre` is the middle of the caption pill in the finished frame and `wrap` its widest text line; both depend
on where the timeline (or whatever the pill may cover) sits in the fitted picture, so find them with `--over`.
`title` cards are transparent (`dim`, 0.7, is how far the picture under them is darkened); `chapter` and `end` are
opaque. `colour` is the small word's: `live`, `pulse`, `warn`, `ink`, `muted` or `#rrggbb`.

## sound.json

Read by `mix.py`.

| Field | Default | Meaning |
|---|---|---|
| `video` | the one the cues name | the picture to put sound under |
| `cues` | `out/cues.json` | from `assemble.py` |
| `out` | the video's name with `-voice` | the mixed video |
| `voice_dir` | `audio/voice` | |
| `music_db` | `-14` | music against the voice, before the final loudness pass |
| `duck_db` | `8` | how far music drops under a line (down over 0.3 s before it, back over 0.6 s after) |
| `target_lufs` | `-16` | |
| `beds` | | music, in order |
| `swells` | | rises into a part |
| `hits` | | short effects on moments |

**A bed**: `{"file", "from", "lead", "splice", "cross", "lift", "fade_in", "fade_out"}`. It starts `lead` (0.3) before
the part `from` names (`"start"` for the top) and plays to its own end. `cross: 1.5` makes it take over from the bed
before it over that many seconds; without it the earlier bed is expected to end by itself. `splice: [AT, TO]` goes on
from `TO` on reaching `AT` (later: leaves music out; earlier: repeats some). `lift: [DB, UNTIL, RAMP]` raises a bed's
quiet opening. Fades default to 1.5 s for the first bed, 0.3 in and 1.2 out for later ones.

**A swell**: `{"file", "peak_on", "peak", "db"}`: a piece that rises from silence, placed so that the moment `peak`
seconds into it lands where part `peak_on` starts, and faded out 1.5 s after. It bridges the end of one bed and the
start of the next under a chapter card.

**A hit**: `{"file", "on", "db", "shift"}`. `on` is `"captions"` (each caption coming on), `"moves"` (camera moves),
`"cards"` (parts with `accent`), a moment's name such as `"map.bench"`, or a list mixing names and plain seconds.
`shift: -0.25` starts a whoosh a little before its move. Levels that sat well: blip on captions -18, whoosh -12,
blip on map places -14, accent on cards -10.

## A map spec

For `map_card.py`; the head of the script has the full example.

| Field | Meaning |
|---|---|
| `word`, `title` | the small tracked word and the large line |
| `places` | name → `{lon, lat, name, what, colour, label}`; `label` is `above` or `below` to overrule the choice |
| `links` | `{name, from, to, lift, takes, dashed, packets, distance, distance_at, after}` |
| `region` | `{"lon": [west, east], "lat": [south, north]}`; left out, fitted round the places |

Times (`parts/NAME.times.json`, or a file of your own for `--still`): `length`, each place's name, optionally each
link's name. A link with no time of its own starts `after` (0.3) seconds after the later of its two places.

## What the scripts write

**capture.json** (`capture.py find`): `{"screen": N, "crop": [w, h, left, top], "fps", "bitrate", "app", "scale",
"match_error"}`. Set `"app": null` to stop a take from bringing the console to the front.

**takes/NAME/marks.json** (`take.py`): `{"marks": [[seconds, "what"], ...], "recorded", "capture", "lag", "began"}`.
`began` is the number of the console's latest change when the take started (`cockpit.py back N` goes back to it), and
`before/` beside it is the console's state then, as `snapshot.py` saves it, for after a restart.

**captions.json**: `[{"name", "clip", "from", "to", "text", "tag", "speed"?, "motion"?, "voice"?}]`, `from`/`to` in the
recording's time. **moves.json**: `[{"clip", "at", "what"}]`. Both may be edited by hand, but `captions.py` rewrites a
clip's entries whole.

**out/cues.json** (`assemble.py`), everything in final time:

```json
{"total": 253.787, "video": "/.../out/demo.mp4",
 "sections": [{"name": "tour", "kind": "take", "from": 0.0, "to": 119.3}],
 "captions": [{"name": "c1", "at": 7.15, "to": 11.94, "part": "tour"}],
 "voice":    [{"name": "title", "at": 0.5, "to": 3.65, "part": "tour"}],
 "moments":  {"moves": [7.15, 12.44], "cards": [118.8], "map.bench": 209.467}}
```

A section's `to` is its own end, which overlaps the next section's `from` by the crossfade.

## A small project, end to end

```sh
S=.claude/skills/cockpit-demo-video/scripts          # from the station-cockpit package
A=.claude/skills/cockpit-agent/scripts
P=~/video/console-demo                               # the project: somewhere that lasts

python3 -I $A/try_states.py $P/states.py $P/tries --profile PROFILE      # look at every picture in tries/
python3 -I $S/capture.py find $P --profile PROFILE && python3 -I $S/capture.py test $P
python3 -I $P/take_tour.py                           # your take script; writes takes/tour-1
python3 -I $S/sheet.py $P/takes/tour-1/screen.mp4 $P/takes/tour-1/sheet.jpg --marks $P/takes/tour-1
python3 -I $S/cut.py $P/cuts/tour.json               # after writing the cut
python3 -I $S/voice.py $P requests                   # generate these, then: voice.py $P took NAME FILE
python3 -I $S/captions.py $P captions/tour.json
python3 -I $S/cards.py $P
python3 -I $S/assemble.py $P --dry && python3 -I $S/assemble.py $P
python3 -I $S/mix.py $P --dry && python3 -I $S/mix.py $P
python3 -I $S/sheet.py $P/out/demo-voice.mp4 $P/out/sheet.jpg --cues $P/out/cues.json
python3 -I $S/listen.py $P/out/demo-voice.mp4 $P/out/cues.json
python3 -I $S/keep.py $P v1 "first cut"
```

A take script for it, with nothing bench-specific written in:

```python
import sys
sys.path.insert(0, '.claude/skills/cockpit-demo-video/scripts')
from take import Take, at, orbit, weighted

BENCH = {'kind': 'bench', 'options': {'camera': 'main'}}
HOME = {'column': [weighted(BENCH, 3), {'kind': 'signals'}, {'kind': 'timeline'}]}

with Take('/path/to/project/takes/tour-1', profile='/path/to/profile') as take:
    c = take.console
    ARM = {'robot': 'Lamp'}            # by the label the screen shows, never a written-down key; a label two robots
                                       # of a site share is refused with their keys (`cockpit.py keys` lists them)
    c.ask('layout.set', HOME)                                # pre-roll: the opening screen
    c.ask('views.camera', {'camera': 'main', 'orbit': orbit([at(30, 34, 1.0)], travel=0)})
    take.start('recording: the bench as the station says it')
    take.hold(3)
    take.do('c1 fly-over: once round the bench', ('views.camera', {'camera': 'main', 'orbit': orbit(
        [at(30, 34, 1.0), at(-60, 22, 0.8), at(-150, 30, 0.85), at(-240, 34, 0.9), at(-330, 34, 1.0)], travel=2.6)}))
    take.until(17)
    take.do('c2 crane over the arm', ('views.camera', {'camera': 'main', 'orbit': orbit(
        [at(20, 8, 0.75, target=ARM), at(20, 62, 0.75, target=ARM)], travel=4.5, dwell=0.6)}))
    take.until(25)
    take.do('c3 back out to the bench', ('views.camera', {'camera': 'main', 'orbit': orbit([at(30, 34, 1.0)], travel=3)}))
    take.hold(5)
```

The `orbit` builder makes an orbit that is walked once and rests at its end (the console's own default goes round for
good); the camera first glides to the orbit's first point over `travel`. A screenshot taken during a glide waits up to
3 s for the latest change unless told not to; `../cockpit-agent` has the rest of what the console expects.
