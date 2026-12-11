#!/usr/bin/env python3
"""Assembles the picture of a video from its manifest, PROJECT/video.json: takes cut as their cuts say, with their
captions laid over them; cards held as long as their narration needs; made clips (an animated card); crossfades
between the parts. The narration's audio sets every length that is not a take's, and every moment that sound will
need (each line, each caption, each camera move, each card) goes to cues.json in the finished video's time for mix.py.

    assemble.py PROJECT [--dry] [--cues FILE] [--keep PART,PART] [--manifest video.json]

  --dry    reckon and check everything, print the schedule, encode nothing (with --cues FILE, write the cues there)
  --keep   do not render these parts again; their files in parts/ are used as they are

It stops before encoding anything when two lines would be read closer than `gap`, or a line reads more than `overrun`
past its caption: fix the take's captions (captions.py), the cut or the words, never the check. references/manifests.md
has every field of video.json; the short of it:

    {"out": "out/demo.mp4",
     "parts": [
       {"name": "tour", "take": "takes/tour-3", "cut": "cuts/tour.json",
        "title": {"card": "title", "line": "title"}},              first frame held under the title while its line is read
       {"name": "motion", "card": "motion", "line": "motion", "min": 3.2, "accent": true},
       {"name": "arm", "take": "takes/arm-2", "cut": "cuts/arm.json"},
       {"name": "map", "video": "parts/map.mp4", "make": ["{scripts}/map_card.py", "map.json", "{times}", "{out}"],
        "lines": ["x0a", "x0b", "x1"], "runs_on": 2.5, "moments": {"site-a": ["x0a", 1.5]}, "accent": true},
       {"name": "end", "card": "end", "line": "end", "tail": 1.3, "min": 5.0}]}

How long a card or a made clip stays, by the first of these its part says:
  "length"    so many seconds, whatever is read
  "runs_on"   so long after its last line starts: the line is read on over the next part
  "tail"      so long after its last line ends (the default for the last part)
  otherwise   until the next part's first line may start: the gap after its own last line, less what the next part
              shows before its first line (the default: a card gives way as soon as the story can go on)
and never shorter than "min".
"""
import json, math, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import FIELD, changed_lines, colour, duration, fit, flags, hexed, load, picture_size, save, voice_lengths, within
from cut import Cut

up = lambda x: math.ceil(x * 10) / 10  # lengths go up to the next tenth of a second


def main(argv):
    rest, said = flags(argv, valued=('--cues', '--keep', '--manifest'), switches=('--dry',))
    if len(rest) != 1:
        raise SystemExit(__doc__)
    project = Path(rest[0]).resolve()
    v = load(within(project, said.get('--manifest', 'video.json')))
    dry = bool(said.get('--dry'))
    keep = set(filter(None, said.get('--keep', '').split(',')))

    W, H = v.get('size', [1920, 1080])
    FPS = v.get('fps', 60)
    BG = hexed(colour(v.get('background'), FIELD))
    XF, FADE = v.get('crossfade', 0.6), v.get('overlay_fade', 0.35)
    LEAD, GAP, CARD_AT, OVERRUN = v.get('lead', 0.3), v.get('gap', 0.5), v.get('card_at', 0.5), v.get('overrun', 0.3)
    cards_dir, parts_dir = within(project, v.get('cards_dir', 'cards')), within(project, v.get('parts_dir', 'parts'))
    out = within(project, v.get('out', 'out/video.mp4'))
    parts = v['parts']
    names = [p['name'] for p in parts]
    if len(set(names)) != len(names):
        raise SystemExit('two parts have the same name')

    captions_path, moves_path = within(project, v.get('captions', 'captions.json')), within(project, v.get('moves', 'moves.json'))
    all_captions = load(captions_path) if captions_path.exists() else []
    all_moves = load(moves_path) if moves_path.exists() else []
    stray = sorted({c['clip'] for c in all_captions} - set(names))
    if stray:
        print(f"captions of {', '.join(stray)} are left out: no part has that name")

    # Every line that is read, and how long its audio is.
    def lines_of(part):
        return list(part.get('lines', [])) or ([part['line']] if part.get('line') else [])

    read = set()
    for p in parts:
        read.update(lines_of(p))
        if p.get('title', {}).get('line'):
            read.add(p['title']['line'])
        if 'take' in p:
            read.update(c['name'] for c in all_captions if c['clip'] == p['name'] and c.get('voice', True))
    VOICE = voice_lengths(project, sorted(read), v.get('voice_dir', 'audio/voice'))
    stale = changed_lines(project, sorted(read), v.get('voice', 'voice.json'), v.get('voice_dir', 'audio/voice'))

    # First pass: what each part shows by itself. A take's length is its cut's (and its title hold); its lines are
    # its captions'. A card's lines follow one another from card_at on.
    for p in parts:
        p['lines_at'] = []  # (line, seconds from the part's start)
        if 'take' in p:
            p['kind'] = 'take'
            source = within(project, p['take'])
            p['source'] = source / 'screen.mp4' if source.is_dir() else source
            said_cut = p.get('cut')
            p['cut_'] = Cut(said_cut['segments'], said_cut.get('fade', 0.4)) if isinstance(said_cut, dict) else \
                Cut.load(within(project, said_cut)) if said_cut else Cut.whole(duration(p['source']))
            p['captions'] = sorted((c for c in all_captions if c['clip'] == p['name']), key=lambda c: c['from'])
            voiced = [c for c in p['captions'] if c.get('voice', True)]
            p['hold'] = 0.0
            title = p.get('title')
            if title:
                # Held until the title's line has been read and the gap has passed before the first caption's line.
                at = title.get('at', CARD_AT)
                need = at + (VOICE[title['line']] if title.get('line') else 0.0) + GAP
                if voiced:
                    need = need - p['cut_'].cut_time(voiced[0]['from']) - LEAD
                p['hold'] = max(title.get('min_hold', 3.0), up(need))
                if title.get('line'):
                    p['lines_at'].append((title['line'], at))
            p['time'] = (lambda cut, hold: lambda s: cut.cut_time(s) + hold)(p['cut_'], p['hold'])
            p['length'] = p['cut_'].length + p['hold']
            p['lines_at'] += [(c['name'], p['time'](c['from']) + LEAD) for c in voiced]
        elif 'card' in p or 'video' in p:
            p['kind'] = 'card' if 'card' in p else 'video'
            at = p.get('at', CARD_AT)
            for line in lines_of(p):
                p['lines_at'].append((line, at))
                at += VOICE[line] + GAP
        else:
            raise SystemExit(f"part {p['name']}: say what it is with take, card or video")
        p['lines_at'].sort(key=lambda la: la[1])

    # Second pass: a card stays as long as its lines need, which may depend on the part after it.
    for k, p in enumerate(parts):
        if p['kind'] == 'take':
            continue
        nxt = parts[k + 1] if k + 1 < len(parts) else None
        last_at = p['lines_at'][-1][1] if p['lines_at'] else 0.0
        last_end = last_at + VOICE[p['lines_at'][-1][0]] if p['lines_at'] else 0.0
        if 'length' in p:
            length, rule = p['length'], 'as said'
        elif p['kind'] == 'video' and 'make' not in p and not p['lines_at']:
            length, rule = duration(within(project, p['video'])), 'the clip as it is'
        elif 'runs_on' in p:
            length, rule = up(last_at + p['runs_on']), f"its last line runs on {p['runs_on']} s"
        elif 'tail' in p or nxt is None or not nxt['lines_at']:
            tail = p.get('tail', 1.3)
            length, rule = up(last_end + tail), f'{tail} s after its last line'
        else:
            length, rule = up(last_end + GAP - nxt['lines_at'][0][1] + XF), f"until {nxt['name']}'s first line may start"
        p['length'], p['rule'] = max(p.get('min', 0.0), length), rule
        if p['length'] <= XF * 2:
            raise SystemExit(f"part {p['name']} would last {p['length']:.1f} s, less than two crossfades: give it a min")

    # Where each part starts in the whole: each overlaps the one before by the crossfade.
    at = 0.0
    for k, p in enumerate(parts):
        p['start'] = at if k == 0 else at - XF
        at = p['start'] + p['length']
    total = at

    # Every caption, line, move and moment in the finished video's time.
    captions, voice, caption_of = [], [], {}
    for p in parts:
        for line, t in p['lines_at']:
            voice.append({'name': line, 'at': p['start'] + t, 'to': p['start'] + t + VOICE[line], 'part': p['name']})
        if p['kind'] == 'take':
            for c in p['captions']:
                made = {'name': c['name'], 'at': p['start'] + p['time'](c['from']), 'to': p['start'] + p['time'](c['to']), 'part': p['name']}
                captions.append(made)
                if c.get('voice', True):
                    caption_of[c['name']] = made
    voice.sort(key=lambda x: x['at'])
    moments = {'moves': [], 'cards': []}
    for m in all_moves:
        p = next((p for p in parts if p['name'] == m['clip'] and p['kind'] == 'take'), None)
        if p:
            moments['moves'].append(p['start'] + p['time'](m['at']))
    moments['moves'].sort()
    for p in parts:
        if p.get('accent'):
            moments['cards'].append(p['start'] + 0.1)
        p['times'] = {'length': p['length']}
        for name, (line, after) in p.get('moments', {}).items():
            offsets = dict(p['lines_at'])
            if line not in offsets:
                raise SystemExit(f"part {p['name']}: moment {name} hangs on line {line}, which the part does not read")
            p['times'][name] = offsets[line] + after
            moments[f"{p['name']}.{name}"] = p['start'] + p['times'][name]

    # The schedule, and the two checks that stop everything.
    problems = []
    for a, b in zip(voice, voice[1:]):
        if a['to'] + GAP > b['at'] + 1e-6:
            problems.append(f"{a['name']} is read until {a['to']:.2f}, {b['name']} starts at {b['at']:.2f}: less than {GAP} s between them")
    print('  line      read from - to')
    for x in voice:
        c = caption_of.get(x['name'])
        print(f"  {x['name']:8s} {x['at']:7.2f} - {x['to']:7.2f}" + (f"   caption until {c['to']:.2f}" if c else ''))
        if c and x['to'] > c['to'] + OVERRUN:
            problems.append(f"{x['name']} is read until {x['to']:.2f}, past its caption, which goes off at {c['to']:.2f}")
    for p in parts:
        what = {'take': f"take, {len(p.get('captions', []))} captions" + (f", first frame held {p['hold']:.1f} s under the title" if p.get('hold') else ''),
                'card': f"card ({p.get('rule')})", 'video': f"clip ({p.get('rule')})"}[p['kind']]
        print(f"{p['name']:10s} at {p['start']:7.2f} for {p['length']:6.2f} s   {what}")
    print(f'total {total:.2f} s ({int(total // 60)}:{total % 60:04.1f})')
    missing = []
    for p in parts:
        need = [cards_dir / f"{c['name']}.png" for c in p.get('captions', [])]
        if p.get('title'):
            need.append(cards_dir / f"{p['title']['card']}.png")
        if p['kind'] == 'card':
            need.append(cards_dir / f"{p['card']}.png")
        if p['kind'] == 'take':
            need.append(p['source'])
        missing += [str(f) for f in need if not f.exists()]
    if missing:
        problems.append('missing: ' + ', '.join(missing) + ' (cards.py draws the cards)')
    if stale:
        problems.append(f"the words of {', '.join(stale)} changed since their audio was made: make it again (voice.py), then captions.py and cards.py")

    r = lambda x: round(x, 3)
    cues = {
        'total': r(total), 'video': str(out),
        'sections': [{'name': p['name'], 'kind': p['kind'], 'from': r(p['start']), 'to': r(p['start'] + p['length'])} for p in parts],
        'captions': [{'name': c['name'], 'at': r(c['at']), 'to': r(c['to']), 'part': c['part']} for c in captions],
        'voice': [{'name': x['name'], 'at': r(x['at']), 'to': r(x['to']), 'part': x['part']} for x in voice],
        'moments': {k: ([r(t) for t in val] if isinstance(val, list) else r(val)) for k, val in moments.items()},
    }
    if problems:
        raise SystemExit('nothing was encoded:\n  ' + '\n  '.join(problems))
    if dry:
        if said.get('--cues'):
            save(said['--cues'], cues)
        return

    def run(args):
        print(' '.join(a if len(a) < 100 else a[:97] + '...' for a in args[:8]), '...', flush=True)
        done = subprocess.run(['ffmpeg', '-v', 'error', '-y', *args], capture_output=True, text=True)
        if done.returncode:
            raise SystemExit(done.stderr[-3000:])

    q = v.get('quality', {})
    ENC = ['-c:v', 'libx264', '-preset', 'medium', '-crf', str(q.get('parts_crf', 12)), '-pix_fmt', 'yuv420p', '-r', str(FPS)]

    def stretches(p, tag):
        """Inputs and filter steps for a take's stretches, each read on its own and set to its speed, joined with no
        seam where the take runs on and with a short fade where it skips ahead; the result, as long as the cut, is [tag]."""
        cut = p['cut_']
        w, h, left, top = fit(picture_size(p['source']), (W, H))
        FIT = f'scale={w}:{h}:flags=lanczos,pad={W}:{H}:{left}:{top}:color={BG},setsar=1,fps={FPS},format=yuv420p'
        inputs, graph, last = [], [], None
        for k, ((a, b, speed, join), at) in enumerate(zip(cut.segments, cut.starts)):
            inputs += ['-ss', f'{a:.3f}', '-t', f'{b - a:.3f}', '-i', str(p['source'])]
            graph.append(f'[{k}:v]setpts=(PTS-STARTPTS)/{speed},{FIT},settb=1/{FPS}[s{k}]')
            if last is None:
                last = f's{k}'
            elif join == 'fade':
                graph.append(f'[{last}][s{k}]xfade=transition=fade:duration={cut.fade}:offset={at:.3f}[j{k}]')
                last = f'j{k}'
            else:
                graph.append(f'[{last}][s{k}]concat=n=2:v=1:a=0,settb=1/{FPS}[j{k}]')
                last = f'j{k}'
        graph.append(f'[{last}]trim=duration={cut.length:.3f},setpts=PTS-STARTPTS[{tag}]')
        return inputs, graph

    def overlays(base, items, length, first):
        """Inputs and filter steps for PNG overlays on `base`, each faded in and out between its own times."""
        inputs, steps, last = [], [], base
        for k, (png, a, b) in enumerate(items, start=first):
            inputs += ['-loop', '1', '-framerate', str(FPS), '-t', f'{length:.3f}', '-i', str(png)]
            steps.append(f'[{k}:v]format=rgba,fade=t=in:st={a:.3f}:d={FADE}:alpha=1,fade=t=out:st={b - FADE:.3f}:d={FADE}:alpha=1[o{k}]')
            steps.append(f"[{last}][o{k}]overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[v{k}]")
            last = f'v{k}'
        return inputs, steps, last

    parts_dir.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    for p in parts:
        p['file'] = within(project, p['video']) if p['kind'] == 'video' else parts_dir / f"{p['name']}.mp4"
        if p['name'] in keep and p['file'].exists():
            print(f"{p['name']}: kept as it is")
            continue
        if p['kind'] == 'take':
            inputs, graph = stretches(p, 'cut')
            base = 'cut'
            if p['hold']:
                graph.append(f"[cut]tpad=start_duration={p['hold']}:start_mode=clone[held]")
                base = 'held'
            items = []
            if p.get('title'):
                items.append((cards_dir / f"{p['title']['card']}.png", 0.0, p['hold'] + p['title'].get('linger', 0.75)))
            items += [(cards_dir / f"{c['name']}.png", p['time'](c['from']), p['time'](c['to'])) for c in p['captions']]
            more, steps, last = overlays(base, items, p['length'], first=len(p['cut_'].segments))
            run([*inputs, *more, '-filter_complex', ';'.join(graph + steps), '-map', f'[{last}]', '-t', f"{p['length']:.3f}", *ENC, str(p['file'])])
        elif p['kind'] == 'card':
            run(['-loop', '1', '-framerate', str(FPS), '-t', f"{p['length']:.3f}", '-i', str(cards_dir / f"{p['card']}.png"),
                 '-vf', f'scale={W}:{H},format=yuv420p', *ENC, str(p['file'])])
        elif 'make' in p:
            times = parts_dir / f"{p['name']}.times.json"
            save(times, p['times'])
            p['file'].parent.mkdir(parents=True, exist_ok=True)
            fill = {'scripts': str(HERE), 'times': str(times), 'out': str(p['file']), 'project': str(project)}
            words = [w.format(**fill) for w in p['make']]
            words = [str(within(project, w)) if i and not w.startswith(('-', '/')) and within(project, w).exists() else w for i, w in enumerate(words)]
            print(' '.join(words), flush=True)
            subprocess.run([sys.executable, '-I', *words] if words[0].endswith('.py') else words, check=True, cwd=str(project))
        if not p['file'].exists():
            raise SystemExit(f"part {p['name']}: {p['file']} is not there")
        got = duration(p['file'])
        if got < p['length'] - 0.05:
            raise SystemExit(f"part {p['name']}: {p['file']} is {got:.2f} s long, {p['length']:.2f} s are needed")

    # The whole: every part brought to one size, rate and time base, crossfaded, faded in from black and out to it.
    inputs, graph, last = [], [], None
    for k, p in enumerate(parts):
        inputs += ['-i', str(p['file'])]
        graph.append(f"[{k}:v]trim=duration={p['length']:.3f},fps={FPS},scale={W}:{H},setsar=1,format=yuv420p,settb=1/{FPS}[p{k}]")
        if last is None:
            last = f'p{k}'
        else:
            graph.append(f"[{last}][p{k}]xfade=transition=fade:duration={XF}:offset={p['start']:.3f}[x{k}]")
            last = f'x{k}'
    fade_in, fade_out = v.get('fade_in', 0.5), v.get('fade_out', 0.8)
    graph.append(f'[{last}]fade=t=in:st=0:d={fade_in},fade=t=out:st={total - fade_out:.3f}:d={fade_out}[v]')
    run([*inputs, '-filter_complex', ';'.join(graph), '-map', '[v]', '-c:v', 'libx264', '-preset', q.get('preset', 'slow'), '-crf', str(q.get('crf', 18)),
         '-pix_fmt', 'yuv420p', '-r', str(FPS), '-movflags', '+faststart', str(out)])
    save(within(project, v.get('cues', str(out.parent / 'cues.json'))), cues)
    print(f'{out}: {duration(out):.2f} s; cues beside it. It has no sound yet: mix.py')


if __name__ == '__main__':
    main(sys.argv[1:])
