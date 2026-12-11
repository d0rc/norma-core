#!/usr/bin/env python3
"""Writes one part's captions and camera moves from its take's marks, so that each caption comes on as its step shows
in the picture and no narration line reads into the next one.

    captions.py PROJECT captions/PART.json [--dry]

The spec (captions/PART.json):

    {"clip": "tour",                    the part's name in video.json
     "take": "takes/tour-3",            the folder with marks.json
     "cut": "cuts/tour.json",
     "lag": 0.6,                        picture minus mark; left out, the take's own, else 0.6
     "margin": 0.1,                     spare quiet between two lines, on top of the assembler's gap
     "last": {"before_end": 1.0},       the last caption goes off this long before the cut ends; or {"source": 124.4}
     "captions": [
       {"name": "c1", "mark": "c1 ", "tag": "views_camera"},
       {"name": "c3", "mark": "c3 ", "shift": 1.4},              comes on 1.4 s after its mark shows
       {"name": "m1", "source": 0.7},                             a moment of the recording itself, as the picture shows it
       {"name": "x3b", "mark": "k5c ", "text": "72% CPU, 53 °C"}, the caption's own words where the line is read differently
       {"name": "w5", "mark": "w5 ", "motion": true},             something real moves: the accent turns amber
       {"name": "x1", "source": 2.4, "voice": false}],            shown here, read elsewhere (over the card before)
     "moves": [{"mark": "c1 ", "what": "first fly-over"}]}        camera moves, for the sound's whooshes

How the times are reckoned, all in the cut's time so that a stretch left out or sped up takes no more than it shows:

  * a caption comes on at its step's picture time (mark + lag + shift);
  * a line that would still be read when the next caption's line is due pushes the next caption on, never the earlier
    one back: a caption that comes late is hardly seen, a line cut short is heard by everyone;
  * a caption stays until half a second before the next one, so the screen is not bare between two lines;
  * a caption that starts in a stretch the cut speeds up gets the speed as a badge ("2×"), unless the spec says
    "speed": null. Nobody should have to guess that an arm is not really that fast.

The caption's words are its voice line without the last full stop, unless "text" says otherwise. It replaces this
clip's entries in PROJECT/captions.json and moves.json and keeps every other clip's. Run it again whenever the take,
the cut, a line's words or a line's audio changes: the lengths come from the audio files.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import flags, load, save, voice_lengths, voice_lines, within
from cut import Cut

LEAD, GAP = 0.3, 0.5  # as assemble.py reads them from video.json; here only for the printed line times


def main(argv):
    rest, said = flags(argv, switches=('--dry',))
    if len(rest) != 2:
        raise SystemExit(__doc__)
    project = Path(rest[0])
    spec = load(within(project, rest[1]))
    clip = spec['clip']
    take = load(within(project, spec['take']) / 'marks.json')
    marks = take['marks']
    lag = spec.get('lag', take.get('lag', 0.6))
    cut = Cut.load(within(project, spec['cut']))
    margin = spec.get('margin', 0.1)
    video = load(project / 'video.json') if (project / 'video.json').exists() else {}
    gap = video.get('gap', GAP)
    lead = video.get('lead', LEAD)
    text = {l['name']: l['text'] for l in voice_lines(project, video.get('voice', 'voice.json'))}

    def shows(entry, what):
        """When a spec entry's step shows in the picture, in the recording's time."""
        if 'source' in entry:
            return float(entry['source']) + entry.get('shift', 0.0)
        hits = [t for t, w in marks if w.startswith(entry['mark'])]
        if not hits:
            raise SystemExit(f"{what}: no mark starts with {entry['mark']!r}; the marks are:\n  " + '\n  '.join(w[:70] for _, w in marks))
        return hits[0] + lag + entry.get('shift', 0.0)

    wanted = spec['captions']
    voiced = [c['name'] for c in wanted if c.get('voice', True)]
    unknown = [c['name'] for c in wanted if c['name'] not in text and 'text' not in c]
    if unknown:
        raise SystemExit(f"no line in voice.json for {', '.join(unknown)}")
    length = voice_lengths(project, voiced, video.get('voice_dir', 'audio/voice'))

    # Each caption's start in the cut; a line still being read pushes the next one on.
    times = []  # (entry, cut time, cut time of its step)
    for entry in wanted:
        step = cut.cut_time(shows(entry, entry['name']))
        t = step
        if times and times[-1][0].get('voice', True):
            prev, pt, _ = times[-1]
            t = max(t, pt + length[prev['name']] + gap + margin)
        times.append((entry, t, step))

    last = spec.get('last', {'before_end': 1.0})
    captions = []
    for k, (entry, t, step) in enumerate(times):
        if k + 1 < len(times):
            end = cut.source_time(times[k + 1][1] - 0.5)
        elif 'source' in last:
            end = float(last['source'])
        else:
            end = cut.source_time(cut.length - last.get('before_end', 1.0))
        start = cut.source_time(t) if t > step + 1e-9 else shows(entry, entry['name'])
        made = {'name': entry['name'], 'clip': clip, 'from': round(start, 2), 'to': round(end, 2),
                'text': entry.get('text', text.get(entry['name'], '').rstrip('.:')), 'tag': entry.get('tag', '')}
        if 'speed' in entry:
            if entry['speed']:
                made['speed'] = entry['speed']
        else:
            fast = [speed for a, b, speed, _ in cut.segments if a - 1e-6 <= made['from'] < b - 1e-6 and speed > 1]
            if fast:
                made['speed'] = f'{fast[0]:g}×'
        for key in ('motion', 'voice'):
            if key in entry:
                made[key] = entry[key]
        captions.append(made)
        line = f'   line {t + lead:7.2f} - {t + lead + length[entry["name"]]:7.2f} in the cut' if entry.get('voice', True) else '   (no line here)'
        late = f'   (+{t - step:.2f} s after its step)' if t > step + 0.01 else ''
        print(f"{entry['name']:5s} {made['from']:7.2f} - {made['to']:7.2f}{line}{late}{'   ' + made['speed'] if made.get('speed') else ''}")
        if made['to'] <= made['from']:
            print(f"  ! {entry['name']} would go off before it comes on: the next caption is too close; drop one or move its step")

    # A stretch the cut speeds up with no badge over it: said, so that it is a decision and not an oversight.
    for a, b, speed, _ in cut.segments:
        if speed > 1 and not any(c.get('speed') and c['from'] < b and c['to'] > a for c in captions):
            print(f'  ! {a:g} - {b:g} of the recording runs at {speed:g}x with no badge over it: start a caption there, or be sure nobody is misled')

    moves = [{'clip': clip, 'at': round(shows(m, m['what']), 2), 'what': m['what']} for m in spec.get('moves', [])]
    if said.get('--dry'):
        print(f'{len(captions)} captions and {len(moves)} moves for {clip}; nothing written')
        return

    # This clip's entries replace the old ones where they were; a new clip goes where video.json has its part.
    order = [p['name'] for p in video.get('parts', [])]
    rank = lambda c: order.index(c) if c in order else len(order)
    for name, new in (('captions.json', captions), ('moves.json', moves)):
        path = project / video.get(name.split('.')[0], name)
        old = [c for c in (load(path) if path.exists() else []) if c['clip'] != clip]
        clips = []
        for c in old + new:
            if c['clip'] not in clips:
                clips.append(c['clip'])
        clips.sort(key=rank)  # stable: clips video.json does not know stay in their old order, at the end
        merged = [c for name_ in clips for c in (new if name_ == clip else [o for o in old if o['clip'] == name_])]
        save(path, merged)
    print(f'{len(captions)} captions and {len(moves)} moves for {clip} written; draw them with cards.py')


if __name__ == '__main__':
    main(sys.argv[1:])
