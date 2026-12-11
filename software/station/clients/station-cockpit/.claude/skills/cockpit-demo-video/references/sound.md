# Voice, music and effects

What worked for a four-minute console demo, written as patterns to adapt. All three kinds came from hosted
generative models reached through a media connector in the session (fal, with ElevenLabs models). They cost money and
send text to an outside service: ask before the first request, send only the narration's own words and prompts like
those below (no names, addresses or anything from the bench), and never generate more than was asked for. If no such
tool is connected, say so and stop at the picture; do not substitute a system voice without asking.

## Voice

| | |
|---|---|
| Model | `elevenlabs/tts/eleven-v4` |
| Input | `{"text", "voice": "Brian", "stability": 0.6, "language_code": "en", "output_format": "mp3_44100_192"}` |
| One request per line | so one line can be redone without touching the others, and each file's length is that line's length |

`voice.py PROJECT requests` prints exactly these requests for the lines that need audio, each with a key made from its
words so that the same words asked twice are recognised as one request. Send them in batches, download the results to a
folder of their own, file each with `voice.py PROJECT took NAME FILE`.

Writing lines for a synthetic voice:

- **Spell what must be pronounced.** "M C P" for the initialism, "seventy-two percent" and "fifty-three degrees" for
  figures, "sixty-four ticks". The caption can still show digits (`text` in the caption spec).
- **One breath a line.** Lines of 2 to 7 seconds sat well; a line over about 8 seconds outlasts its picture and blocks
  the next caption. Two short lines beat one with a comma in the middle, and each can then start on its own motion.
- **Punctuation is direction.** A full stop for a landing, a colon before a result that comes as the next line
  ("...and seeks to the busiest moment:" then "seventy-two percent CPU, fifty-three degrees."), short sentences for a
  close ("Three countries. One console. One agent.").
- **A stability of 0.6** gave an even, unhurried read across forty separate lines. Lower made neighbouring lines sound
  like different takes; the lines are generated apart, so evenness matters more than expression.
- **Listen for the odd one.** One line in forty comes out with a wrong stress or a swallowed word. `listen.py` flags a
  line that is much louder or quieter than the rest, but only ears catch a wrong word: have a person play it.
- **A changed word is a new file.** Keep the old audio (`took` does); a reviewer may prefer the earlier wording.

The mix puts a 70 Hz high-pass and gentle compression (2.5:1 over -22 dB) on each line; nothing else is needed.

## Music

| | |
|---|---|
| Model | `elevenlabs/music/v2.5` |
| Input | `{"prompt", "music_length_ms", "force_instrumental": true, "output_format": "mp3_48000_192"}` |

One bed per chapter, each asked for at the chapter's length (read it from `assemble.py --dry`), in one palette and one
tempo so that they belong together. Say in the prompt how the piece should begin and end, because the mix relies on a
bed's own ending:

- A tour bed: "Calm, modern minimal electronic music for a software product demo. Warm analog synth pads, a soft
  plucked arpeggio, light clean percussion, 100 BPM, airy, focused and optimistic, a gentle steady build over the whole
  piece, no vocals, ends softly."
- A bed with momentum for the chapter where something real moves: the same palette, "more momentum: low pulsing bass,
  a steady soft kick at 100 BPM, precise and confident, subtle tension that resolves into a warm final chord".
- A wide one for a reveal: "opens wide and spacious: a shimmering, airy pad swelling slowly, a sense of distance...
  after about ten seconds a low pulsing bass and a light steady kick come in... in the last eight seconds it eases down
  and resolves into a warm, sustained final chord that rings out."
- A swell under a chapter card (`swells` in `sound.json`): "A quiet ambient interlude in the same warm synth palette.
  No drums and no beat: a low, warm sustained pad that slowly swells toward the end, as if something real is about to
  begin." Fifteen seconds; its loudest moment is set to land on the cut into the chapter.

**When the cut changes after the music is made**, fit the bed instead of buying another: `"splice": [AT, TO]` in
`sound.json`. At 100 BPM in four-four a bar is 2.4 s, so a splice of 9.6 s is four bars and is not heard: `[12.1, 21.7]`
drops four bars from a bed that had become too long, `[47.8, 38.2]` plays four bars again in one that had become too
short. Find `AT` on a downbeat by listening or from the waveform, keep `TO - AT` a whole number of bars, and listen to
the join. `mix.py --dry` says where each bed ends and warns when one ends before the next begins with nothing between.

A bed whose first seconds are very quiet leaves a hole at the cut into it; `"lift": [DB, UNTIL, RAMP]` raises just its
opening. Music sits 14 dB under the voice and drops another 8 dB while a line is read (`music_db`, `duck_db`).

## Effects

| | |
|---|---|
| Model | `elevenlabs/sound-effects/v3` |
| Input | a `text` prompt and a duration in seconds |

Three were enough, each used many times:

| Effect | Prompt pattern | On | Level |
|---|---|---|---|
| blip, 0.3 s | "A soft, short, clean digital user-interface tick, subtle and pleasant, very short." | each caption coming on; each place lighting up on a map card | -18 dB; -14 dB |
| whoosh, 1 s | "A gentle airy whoosh, soft swoosh of a camera moving, subtle, about one second." | each camera move, 0.25 s before it | -12 dB |
| accent, 2.5 s | "A deep soft cinematic low hit with a short shimmering tail, clean, not aggressive." | each chapter card | -10 dB |

**No sounds for the hardware.** The footage is silent screen capture. A made-up servo whine or click over a real arm
would be taken for recorded sound, and it is not; leave the robots silent and let the music carry the motion.

## Loudness

`mix.py` ends at -16 LUFS integrated with true peaks under -1.5 dBTP: one gain to the target, a soft limiter for the
few narration peaks, then a loudness pass given its own measurements so that it applies a single gain. It prints
whether that last pass stayed `linear`; `dynamic` means it is riding the level, which is heard as pumping, and the
cure is lower peaks (a quieter effect, or a narration file that is far louder than the others). `listen.py` then
reads the result back and lists anything that stands out. On a clip of a few seconds its meter and the mix's can
differ by half a decibel; on a whole video they agree.
