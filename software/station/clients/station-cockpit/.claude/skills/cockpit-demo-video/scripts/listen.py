#!/usr/bin/env python3
"""Listens to a mixed video with a meter, for whoever cannot listen with ears: is the sound as long as the picture, how
loud is it, is every narration line there and clear of the music, is there a hole of silence.

    listen.py VIDEO [CUES.json] [--quiet-db -45] [--clear-db 3]

With the cues it prints, for every line, the loudness while it is read and the loudness just before it (what plays
between two lines: the music, already ducked), and flags:

  * a line that is not at least --clear-db louder than what plays before it: the music masks it, or its audio is missing
    (a mix that was listened to and liked had its lines 4 to 12 dB over the music between them);
  * a line that is much quieter or louder than the others: the voice files are not level;
  * more than a second quieter than --quiet-db anywhere but the fade at the end: a bed ended early, or a splice went wrong;
  * picture and sound of different lengths.

Numbers do not hear a wrong word, a clipped breath, a line read with the wrong stress or music that fights the mood.
A person listens to the whole thing once before it goes anywhere; this only keeps the obvious from reaching them.
"""
import re, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import flags, load


def stream_length(video, kind):
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', f'{kind}:0', '-show_entries', 'stream=duration', '-of', 'csv=p=0', str(video)],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out and out != 'N/A' else None


def momentary(video):
    """[(time, momentary loudness)] every tenth of a second, and the summary's integrated loudness and true peak."""
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(video), '-map', '0:a:0', '-af',
                        'ebur128=peak=true:metadata=1,ametadata=mode=print:key=lavfi.r128.M:file=-', '-f', 'null', '-'], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-1500:])
    series, t = [], None
    for line in r.stdout.splitlines():
        hit = re.search(r'pts_time:([\d.]+)', line)
        if hit:
            t = float(hit.group(1))
        hit = re.search(r'lavfi\.r128\.M=(-?[\d.]+|-?inf|nan)', line)
        if hit and t is not None:
            try:
                series.append((t, max(-120.0, float(hit.group(1)))))
            except ValueError:
                series.append((t, -120.0))
    summary = r.stderr[r.stderr.rfind('Summary:'):]
    loud = re.search(r'I:\s+(-?[\d.]+) LUFS', summary)
    peak = re.search(r'Peak:\s+(-?[\d.]+) dBFS', summary)
    return series, float(loud.group(1)) if loud else None, float(peak.group(1)) if peak else None


def level(series, a, b):
    """The loudness over a stretch: the mean of the energies, so that a pause does not drag a line down much."""
    import math
    got = [10 ** (m / 10) for t, m in series if a <= t <= b]
    return 10 * math.log10(sum(got) / len(got)) if got else None


def main(argv):
    rest, said = flags(argv, valued=('--quiet-db', '--clear-db'))
    if not rest:
        raise SystemExit(__doc__)
    video = rest[0]
    quiet_db, clear_db = float(said.get('--quiet-db', -45)), float(said.get('--clear-db', 3))
    flagged = []
    v, a = stream_length(video, 'v'), stream_length(video, 'a')
    if a is None:
        raise SystemExit(f'{video} has no sound')
    print(f'picture {v:.2f} s, sound {a:.2f} s')
    if abs(v - a) > 0.06:
        flagged.append(f'picture and sound differ by {abs(v - a):.2f} s')
    series, loud, peak = momentary(video)
    print(f'integrated {loud} LUFS, true peak {peak} dBFS')
    if loud is not None and abs(loud + 16) > 1.0:
        flagged.append(f'{loud} LUFS is not the -16 the mix aims at')
    if peak is not None and peak > -1.0:
        flagged.append(f'true peak {peak} dBFS is above -1')
    # Holes: more than a second under the quiet level, the last second and a half aside.
    start = None
    for t, m in series + [(a, 0.0)]:
        if m < quiet_db and t < a - 1.5:
            start = t if start is None else start
        else:
            if start is not None and t - start > 1.0:
                flagged.append(f'quieter than {quiet_db:g} LUFS from {start:.1f} to {t:.1f} s')
            start = None
    if len(rest) > 1:
        cues = load(rest[1])
        lines, levels = cues['voice'], []
        print('  line       at      while read   just before   clear by')
        for k, x in enumerate(lines):
            here = level(series, x['at'] + 0.2, x['to'])
            # What plays between the lines: from just after the line before (or 0.8 s back) to just before this one.
            since = max(0.0, x['at'] - 0.8, lines[k - 1]['to'] + 0.15 if k else 0.0)
            before = level(series, since, x['at'] - 0.05) if x['at'] - 0.05 - since >= 0.25 else None
            levels.append(here)
            clear = None if before is None or here is None else here - before
            print(f"  {x['name']:8s} {x['at']:7.2f}   {here if here is None else round(here, 1)!s:>8}     "
                  f"{'' if before is None else round(before, 1)!s:>8}     {'' if clear is None else round(clear, 1)!s:>6}")
            if here is None or here < quiet_db:
                flagged.append(f"line {x['name']} at {x['at']:.1f} s is not heard")
            elif clear is not None and clear < clear_db:
                flagged.append(f"line {x['name']} at {x['at']:.1f} s is only {clear:.1f} dB over what plays before it")
        heard = sorted(l for l in levels if l is not None)
        if heard:
            middle = heard[len(heard) // 2]
            for x, l in zip(lines, levels):
                if l is not None and abs(l - middle) > 4.0:
                    flagged.append(f"line {x['name']} is {l - middle:+.1f} dB against the others")
    print('nothing flagged; now a person listens once' if not flagged else 'flagged:')
    for f in flagged:
        print(f'  ! {f}')
    sys.exit(1 if flagged else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
