---
name: cockpit-demo-video
description: Make a narrated demo or promo video of NormaCore Cockpit in which an agent drives the console over its agent link while the screen is recorded, then cut, caption, voice and score it. Use this whenever someone wants a video, screen recording, clip, demo reel, GIF, trailer, walkthrough or "something to post" that shows the console, a bench, an arm or a station at work, and also for any one stage of that on its own - recording a take of the console, re-cutting or speeding up footage, adding captions, a voice-over, music or sound effects, a title, chapter, map or end card, or fixing the pacing, wording or sound of an existing cut. Reach for it even when the request is only "record what the agent does" or "show the team how this looks".
---

# A demo video of the console, made by the agent that drives it

The console films itself. A script (a *take*) works the console through its agent link while the window is recorded
at full frame rate, and writes a *mark* for every step. Everything after that hangs on the marks and on the length of
the narration's audio: the cut, the captions, how long each card stays, where each sound falls. Nothing is placed by
hand, so changing a line, re-shooting a take or dropping a stretch re-flows the whole video by running the scripts again.

Read `../cockpit-agent/SKILL.md` first for how to talk to the console, and `../cockpit-motion/SKILL.md` before any take
in which something real moves. This skill does not repeat them.

## Before anything is filmed

**Put the project somewhere that lasts.** One folder holds everything (layout in `scripts/common.py`): manifests,
takes, audio, cards, outputs, versions. Ask where it should live; never a temp or scratch directory. Takes are
gigabytes and a bench take cannot be shot again without the bench and a person beside it; the first video made this way
lived in a temp folder and was one reboot from gone.

**Agree what may be seen and said.** The console shows things people may not want published: the station's address
in the site tab, bus ports and serials in lane names and settings, whatever the bench cameras see, and a map card
names cities. A desktop notification can drop into a recording too (one did, with a private message in it). Ask the
owner what is fine to show, rename labels in the console where needed, record only the window (`capture.py`), switch
notifications off for the recording, and look at the first and last seconds of every take.

**Say only what is true.** The title of the first video was "Every move in this video is made by an AI agent", and it
had to be: every change on screen came from a call in a take script, nothing was clicked by hand or composited. Speed a
wait up and say so with a badge. A stand-in is named as one ("this station has no arm today, so the agent stands in a
virtual one"). No sound that could pass as recorded: screen capture is silent, and an invented servo whine would be a
small lie about the hardware.

**A person owns the bench.** Only a person turns Motion on; a console restart turns it off again. Lights, cameras and
what stands on the bench are theirs. Plan so they are needed once, not five times.

## The pipeline

| Step | What | With |
|---|---|---|
| 1 | Storyboard: beats, each a line, a picture and a call | a table in the project folder |
| 2 | Try every state on the console and look at it | `../cockpit-agent/scripts/try_states.py` |
| 3 | Find the window on the screen | `scripts/capture.py find`, `test` |
| 4 | Record takes with marks | `scripts/take.py` (library) |
| 5 | Look at each take | `scripts/sheet.py --marks`, `take.py lag` |
| 6 | Cut: stretches and speeds | `cuts/PART.json`, `scripts/cut.py` |
| 7 | Narration words and audio | `voice.json`, `scripts/voice.py`, a speech model |
| 8 | Captions from the marks; cards | `scripts/captions.py`, `scripts/cards.py`, `scripts/map_card.py` |
| 9 | Assemble the picture | `video.json`, `scripts/assemble.py` (`--dry` first) |
| 10 | Sound | `sound.json`, `scripts/mix.py` |
| 11 | Review, keep the version, show it | `scripts/sheet.py --cues`, `scripts/listen.py`, `scripts/keep.py` |

Every script prints its usage when run with no arguments; `references/manifests.md` has every field of every JSON file
with a complete small example. Run them with `python3 -I`. They need ffmpeg, Pillow and fontTools with brotli (the
cards use the console's own typefaces, converted from the package's `src/assets/fonts` into the project when first
needed).

### 1. Storyboard

Write the story before touching the console: three or four chapters, each with one claim, each beat a row of *what is
said*, *what moves on screen while it is said*, and *which call makes it move*. Then check every row against two
questions that the first video's reviewer asked again and again:

- **Is something moving while this is said?** A line over a still screen loses the viewer. If the story is longer than
  the action, film more action: a take whose only job is to keep the dashboard alive (views switching, panels growing,
  the camera travelling) while the story is told. Camera fly-overs, glides and layout changes are the most watchable
  thing the console does; the data is the proof underneath.
- **Does the line name the thing as it happens?** "A crane up, and a dolly back out" read over the crane is wrong
  for half its length. Make it two lines, each starting with its own move.

Tell what really happened. The best chapter of the first video was not planned: the agent found that the 3D model had a
camera on the wrong arm, by rolling three wrists and watching which picture moved, and corrected the model. That true
story replaced a staged one. Keep the ending short and strong, and leave the closing line to the owner: it is their
voice (they changed ours).

### 2. Try every state, and look

Each beat's screen is a *state*: a layout, a view, pinned lanes. Put them in a states file and run `try_states.py`,
which sets each and takes the console's own picture of it, and prints every refusal and anything a call was taken
with but could not do. Read every picture. A call that is accepted says nothing about how the screen looks: views
came out blank, a name sat on top of the wrong robot, a panel was too small to read at video size. Framing is found here, by trying azimuths and distances and looking, not during a take.

Make each take start on the screen the one before ends on, and say so in both scripts. Then the cut between them is
invisible and either can be shot again alone.

### 3. Find the window

Size the console's window first: it sets the resolution, and a larger window on a high-density screen gave a sharper
video than any upscaling. Then `capture.py find PROJECT --profile DIR` locates the window's content on the screens
and writes `capture.json`; look at `capture-check.jpg` (four clean edges). `capture.py test PROJECT` records three
seconds and tells whether frames are dropped. Run `find` again whenever the window moves or a display changes.

Record the real screen. The console's own `screenshot` call is for looking, not filming: polled, it gave a few frames a
second and skipped every glide, and that first recording was rightly sent back as "mostly still frames".

### 4. Takes

A take script imports `Take` (see the head of `scripts/take.py` for the whole pattern): a pre-roll that puts the
console in the opening state, `take.start()`, then steps by the clock (`take.until(t)`) so that a slow call does not
shift the rest, each step a `take.do('k3 what the viewer sees', (method, params), ...)`. Start every mark with a short
name of its own; the captions find steps by it. A call names a robot, a joint or a station camera by its label
(`{'robot': 'Lamp'}`), so no key is ever written down.

The window has to be showing: a console whose window was closed is hidden in the menu bar and still answers every
call, which makes a take of the desktop behind it. Choose Show console in its tray menu first.

- **One chapter, one take**, and a new folder per take. Nothing is overwritten; the cut decides later which is used.
- **Rehearse without recording** (`Take(..., record=False)`) until the marks come out clean, then record.
- **Waits belong in the take.** `take.wait_for(...)` marks when a history is sampled or lanes have filled from a far
  station; the cut speeds the wait up afterwards. Do not hide a wait by cutting it out if the line talks about it.
- **Two changes on one frame** are asked ahead and made by the console at their moment (`at_ms`; the head of
  `scripts/take.py` has the pattern), where two `take.do` calls would land a call's length apart.
- **Start fresh for a long take.** The console's 3D drawing has degraded over long sessions; a restart
  (`../cockpit-agent/scripts/launch.sh PROFILE --restart --sampled`) cures it, but turns Motion off and drops kinds made
  on the way and pinned lanes, so save first (`snapshot.py`) and restore after, and tell the person Motion is off.
- **Motion in a take** goes through the motion skill: `plan = take.motion.plan(take.console, spec)` before the
  recording starts, `take.gesture(plan)` during it. Make the movement readable at video size: several joints, a gesture
  with a shape (a look, a bow, a nod), not twenty ticks of one servo. Decide the last physical frame on purpose: an arm
  released while leaning falls, which is not an ending anyone wants on film.
- A take leaves the console as it ends, for looking at, and prints the change it began at: put the console back
  with `../cockpit-agent/scripts/cockpit.py back N` when done. `take.start()` also saved the state in `TAKE/before`,
  for a console that was restarted in between (`snapshot.py restore TAKE/before`).

### 5. Look at the take

`sheet.py TAKE/screen.mp4 sheet.jpg --marks TAKE` puts a frame at every mark on one picture. Check each step shows,
nothing foreign is in frame, the cameras have a picture, and read the marks for `REFUSED`, `NOT ALL DONE`, `STOPPED`
or `NOT within`.
The picture shows a step a little after its mark (about 0.6 s where this was built; `take.py lag TAKE 'k2 '` measures
it on a step that changes the screen at once). A take with a flaw in one stretch is often still the take: cut round it.

### 6. Cut

A cut (`cuts/PART.json`) lists the stretches used, each with a speed and how it joins the one before; `cut.py` prints
the table and converts times. Keep what the viewer came for at real speed (the first fly-over, the moment a model
snaps into place, an arm arriving). Speed up what is only waiting: a long travel back at 2-3x, "waiting for samples" at
2.5x. One fly-over is enough; a second pass round the same bench was cut on review. Captions that start in a sped-up
stretch get a speed badge automatically, and `captions.py` names any sped-up stretch that has none.

### 7. Words and voice

`voice.json` holds the narration, one short line per beat. Write for the ear: one idea a line, the subject first,
numbers and initialisms spelled the way they should be said ("M C P", "seventy-two percent"). Be exact about what is
model and what is real: "one on the gripper" was heard as a real camera when it was the model's; the fix was to name
each thing every time. `voice.py PROJECT requests` prints the speech requests for the lines that need audio (nothing
is sent by the script); generate them with the session's speech tool, download to a folder of their own, and file each
with `voice.py PROJECT took NAME FILE`, which keeps the audio it replaces. Voice, model and settings that worked are
in `references/sound.md`. Captions were added first and a voice second in the first video; the reviewer asked for the
voice at once, so plan for it from the start.

### 8. Captions and cards

`captions.py PROJECT captions/PART.json` places each caption where its step shows in the picture, pushes a caption
on when the line before it is still being read, and holds it until just before the next. The caption is the line's
own words, so viewer and listener get the same sentence; give a caption its own `text` only where digits read better
than words. Under each line sits the tool call that did it, which is what makes the video a demo of an agent.

`cards.py PROJECT` draws the caption pills and the title, chapter and end cards from `cards.json`. Put the pill
where it covers nothing: over the timeline's lanes at the bottom worked in every layout; the top left of the 3D view
covered a robot's head and was sent back. Check with `cards.py PROJECT --over FRAME NAME OUT.png` on frames of
different layouts. `map_card.py` makes an animated card of places and links for a "this is not all in one room"
moment; its places light up as the narration names them.

### 9. Assemble

`video.json` lists the parts in order: takes with their cuts, cards with their lines, made clips. Run
`assemble.py PROJECT --dry` until it prints a schedule without complaint, then without `--dry`. It refuses to encode
when two lines are closer than half a second or a line outlasts its caption; the cure is in the captions, the cut or
the words. Cards last as long as their lines need, the opening take's first frame is held under the title while the
title is read, and `cues.json` comes out beside the video for the sound. `--keep PART,PART` skips parts that have not
changed.

### 10. Sound

`sound.json` names music beds per chapter, an optional swell into a chapter, and short effects on cue lists (captions,
camera moves, cards, named moments). `mix.py PROJECT --dry` shows where each falls; without `--dry` it mixes: music
ducked 8 dB under every line, everything brought to -16 LUFS by a single gain. A bed must end where its chapter ends,
so ask the music model for that length, and fit it with a splice of whole bars when the cut changes later. Prompts and
levels that worked, and what was deliberately left out, are in `references/sound.md`.

### 11. Review, keep, show

- `sheet.py OUT.mp4 sheet.jpg --cues out/cues.json`: a frame under every caption. Is each caption over what it tells of?
- `listen.py OUT-voice.mp4 out/cues.json`: lengths, loudness, every line present and clear of the music, no hole.
- Watch the opening and the end at full size for anything that should not be there.
- `keep.py PROJECT v3 "what changed"` before anyone sees it. Feedback arrives as "the earlier one was better at the
  start"; a label is never reused and a kept version is never overwritten.
- Say what a meter cannot: nobody has listened to it yet. Ask the person to play it once with sound.

Expect rounds. The first video took ten kept versions, and almost every round was about the same three things: a
stretch where nothing moves, a line that does not match the picture at that moment, and wording that is vague about
what is real. Check those three before showing a cut and most rounds do not happen.

## Timing rules the scripts keep

A caption comes on 0.3 s before its line (`lead`). Two lines are at least 0.5 s apart (`gap`). A line may run 0.3 s
past its caption (`overrun`). Parts crossfade over 0.6 s, overlays fade over 0.35 s, a card's line starts 0.5 s into
the card. They are fields of `video.json`; change them there, for a reason, not in the scripts.

## When the picture shows a flaw in the product

Filming is a hard test of the console, and it found real faults: robots that jumped instead of gliding, a name drawn
over the wrong robot, views that went blank. Do not paper over these in the edit. Note each with what was on screen and
how to show it again, work round it in the take if a deadline needs that, and report it; several were fixed in the app
during the first video, and the footage was better for it.

## References

- `references/manifests.md` - every field of `video.json`, `sound.json`, `cards.json`, `voice.json`, cut, caption and
  map specs, `capture.json`, `marks.json` and `cues.json`, with one small project end to end. Read when writing one.
- `references/sound.md` - voice, music and effect models, settings and prompt patterns; levels; fitting a bed.
- `references/ffmpeg.md` - what the scripts do with ffmpeg and why, and the traps met on the way. Read before
  changing a filter graph or when an encode misbehaves.

The two scripts that talk to the console (`take.py`, `capture.py`) were brought up to build 6d8ce55 on 2026-12-11
and rehearsed there without recording (`record=False`) on a sample station. No screen was recorded and nothing was
cut, voiced or mixed for that revision: everything from "Find the window" on stands as it was learned on 2026-12-03.
