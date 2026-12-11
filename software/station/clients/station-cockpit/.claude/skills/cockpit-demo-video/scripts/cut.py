#!/usr/bin/env python3
"""The cut of one take: which stretches of the recording are used, at what speed, and how a moment of the recording
maps to the cut and back. Everything else (captions, sound cues, the assembler) reckons through this, so a stretch that
is left out or sped up takes its time out of all of them at once.

A cut is a JSON file:

    {"notes": "what each stretch shows, in the recording's own time",
     "fade": 0.4,
     "segments": [[1.5, 10.6, 1.0, null],        from, to (seconds of the recording, as the picture shows them),
                  [10.6, 34.6, 2.0, "cut"],      speed, and how it joins the one before: "cut" where the take runs on
                  [98.2, 129.0, 3.0, "fade"]]}   with no seam, "fade" (of `fade` seconds) where it skips ahead

As a library:
    from cut import Cut
    cut = Cut.load('cuts/tour.json')
    cut.length; cut.cut_time(41.8); cut.source_time(12.0)

As a command:
    cut.py CUT.json                 the table: each stretch in the recording and in the cut, and the length
    cut.py CUT.json 41.8 57.8       those moments of the recording, in the cut
    cut.py CUT.json --source 12.0   that moment of the cut, in the recording
"""
import json, sys


class Cut:
    def __init__(self, segments, fade=0.4, notes=''):
        self.segments = [(float(a), float(b), float(speed), join) for a, b, speed, join in segments]
        self.fade, self.notes = float(fade), notes
        if not self.segments:
            raise ValueError('a cut needs at least one segment')
        for k, (a, b, speed, join) in enumerate(self.segments):
            if b <= a or speed <= 0:
                raise ValueError(f'segment {k}: from {a} to {b} at {speed}x is not a stretch')
            if join not in (None, 'cut', 'fade'):
                raise ValueError(f"segment {k}: joined by {join!r}; say 'cut' or 'fade'")
        # Where each segment begins in the cut: a fade overlaps the one before by its length.
        self.starts, at = [], 0.0
        for k, (a, b, speed, join) in enumerate(self.segments):
            if k and join == 'fade':
                at -= self.fade
            self.starts.append(at)
            at += (b - a) / speed
        self.length = at

    @classmethod
    def load(cls, path):
        said = json.load(open(path))
        return cls(said['segments'], said.get('fade', 0.4), said.get('notes', ''))

    @classmethod
    def whole(cls, seconds):
        """A take used as recorded, from its start."""
        return cls([(0.0, seconds, 1.0, None)])

    def cut_time(self, s):
        """A moment of the recording in the cut. A moment in a stretch left out maps to where the cut resumes; one
        before the first stretch, to the cut's start."""
        for (a, b, speed, _), start in zip(self.segments, self.starts):
            if s <= b + 1e-9:
                return start + max(0.0, s - a) / speed
        return self.length

    def source_time(self, t):
        """A moment of the cut in the recording: the later segment where two overlap in a fade."""
        found = self.segments[0][0]
        for (a, b, speed, _), start in zip(self.segments, self.starts):
            if t >= start - 1e-9:
                found = a + (t - start) * speed
        return found

    def table(self):
        lines = []
        for (a, b, speed, join), start in zip(self.segments, self.starts):
            lines.append(f'{a:7.2f} - {b:7.2f} at {speed:g}x  ->  {start:7.2f} - {start + (b - a) / speed:7.2f}  ({join or "first"})')
        lines.append(f'length {self.length:.2f} s of {sum(b - a for a, b, _, _ in self.segments):.2f} s recorded')
        return '\n'.join(lines)


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        raise SystemExit(__doc__)
    cut = Cut.load(argv[0])
    if len(argv) == 1:
        print(cut.table())
    elif argv[1] == '--source':
        for t in argv[2:]:
            print(f'cut {float(t):.2f}  ->  recording {cut.source_time(float(t)):.2f}')
    else:
        for s in argv[1:]:
            print(f'recording {float(s):.2f}  ->  cut {cut.cut_time(float(s)):.2f}')


if __name__ == '__main__':
    main(sys.argv[1:])
