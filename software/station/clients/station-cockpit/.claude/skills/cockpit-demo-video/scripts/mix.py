#!/usr/bin/env python3
"""Lays the sound under an assembled video from PROJECT/sound.json and the cues assemble.py wrote: the narration lines
at their moments, music beds that duck under every line, a swell into a chapter, and short effects on captions, camera
moves, cards and named moments. The picture is copied untouched. The mix ends at -16 LUFS by a single gain.

    mix.py PROJECT [--dry] [--manifest sound.json] [--out FILE]

  --dry   print where every bed, swell and effect falls and which are missing; run nothing

references/manifests.md has every field of sound.json; the short of it:

    {"out": "out/demo-voice.mp4",
     "beds": [
       {"file": "audio/music-a.mp3", "from": "start", "splice": [12.1, 21.7]},
       {"file": "audio/music-b.mp3", "from": "arm"},
       {"file": "audio/music-c.mp3", "from": "map", "cross": 1.5}],
     "swells": [{"file": "audio/bridge.mp3", "peak_on": "arm", "peak": 9.0, "db": 5.0}],
     "hits": [
       {"file": "audio/blip.mp3", "on": "captions", "db": -18},
       {"file": "audio/whoosh.mp3", "on": "moves", "db": -12, "shift": -0.25},
       {"file": "audio/blip.mp3", "on": ["map.site-a", "map.agent"], "db": -14},
       {"file": "audio/accent.mp3", "on": "cards", "db": -10}]}

A bed starts where the part it names starts (0.3 s before it, so the first beat is not under the crossfade) and plays
to its own end; it gives way earlier only to a later bed that says "cross", over that many seconds. So a bed must end
where its chapter does: have it made that long, or fit it with "splice": [AT, TO], which on reaching AT goes on from
TO. TO later than AT leaves music out, earlier plays some again; choose both on the same beat of a bar, a whole number
of bars apart, and the splice is not heard. A file that is not there is left out and said so.
"""
import json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import duration, flags, load, within

RATE = 48000


def main(argv):
    rest, said = flags(argv, valued=('--manifest', '--out'), switches=('--dry',))
    if len(rest) != 1:
        raise SystemExit(__doc__)
    project = Path(rest[0]).resolve()
    s = load(within(project, said.get('--manifest', 'sound.json')))
    cues_path = within(project, s.get('cues', 'out/cues.json'))
    if not cues_path.exists():
        raise SystemExit(f'{cues_path} is not there: assemble.py writes it beside the video it encodes')
    cues = load(cues_path)
    video = within(project, s.get('video', cues['video']))
    out = within(project, said.get('--out') or s.get('out') or str(video.with_name(video.stem + '-voice.mp4')))
    voice_dir = within(project, s.get('voice_dir', 'audio/voice'))
    total = cues['total']
    section = {x['name']: x for x in cues['sections']}
    music_db, duck_db, target = s.get('music_db', -14.0), s.get('duck_db', 8.0), s.get('target_lufs', -16.0)
    dry = bool(said.get('--dry'))

    def starts(name, what):
        if name in (None, 'start'):
            return 0.0
        if name not in section:
            raise SystemExit(f"{what}: no part is called {name!r}; the parts are {', '.join(section)}")
        return section[name]['from']

    inputs, chains, notes = ['-i', str(video)], [], []

    def add(path):
        inputs.extend(['-i', str(path)])
        return len(inputs) // 2 - 1

    def norm(k):
        return f'[{k}:a]aformat=sample_rates={RATE}:channel_layouts=stereo'

    def there(said_path, what):
        path = within(project, said_path)
        if not path.exists():
            notes.append(f'{what}: {path} is not there, left out')
            return None
        return path

    def spliced(k, at, to, tag):
        """Input k played to `at`, then on from `to`, joined by a short equal-power crossfade; a chain's head."""
        xs = 0.3
        chains.append(f'{norm(k)},asplit=2[{tag}0][{tag}1]')
        chains.append(f'[{tag}0]atrim=0:{at + xs / 2:.3f},asetpts=PTS-STARTPTS[{tag}0t]')
        chains.append(f'[{tag}1]atrim={to - xs / 2:.3f},asetpts=PTS-STARTPTS[{tag}1t]')
        chains.append(f'[{tag}0t][{tag}1t]acrossfade=d={xs}:c1=qsin:c2=qsin[{tag}j]')
        return f'[{tag}j]anull'

    # The beds. Each is placed first, so that one that is crossed into knows where it must be gone.
    beds = []
    for i, bed in enumerate(s.get('beds', [])):
        path = there(bed['file'], f'bed {i + 1}')
        if path is None:
            continue
        length = duration(path)
        if bed.get('splice'):
            at, to = bed['splice']
            if not (0 < at < length and 0 <= to < length):
                raise SystemExit(f"bed {bed['file']}: splice {at} -> {to} is outside its {length:.1f} s")
            length -= to - at
        start = max(0.0, starts(bed.get('from'), f"bed {bed['file']}") - (bed.get('lead', 0.3) if bed.get('from') not in (None, 'start') else 0.0))
        beds.append({'said': bed, 'path': path, 'length': length, 'start': start})
    swells = []
    for i, swell in enumerate(s.get('swells', [])):
        # A swell rises from silence to its loudest moment, which lands where a part starts, and gives way there.
        path = there(swell['file'], f'swell {i + 1}')
        if path is None:
            continue
        peak = swell.get('peak', 9.0)
        start = starts(swell['peak_on'], 'swell') - swell.get('lead', 0.3) - peak
        if start < 0:
            raise SystemExit(f"swell {swell['file']}: its peak is {peak} s in, but {swell['peak_on']} starts earlier than that")
        swells.append({'said': swell, 'path': path, 'start': start, 'peak': peak, 'plays': min(duration(path), peak + 1.5)})
    music = []
    for i, b in enumerate(beds):
        bed, nxt = b['said'], beds[i + 1] if i + 1 < len(beds) else None
        first = b['start'] == 0.0
        plays = min(b['length'], total - b['start'])
        fade_in, fade_out = bed.get('fade_in', 1.5 if first else 0.3), bed.get('fade_out', 1.5 if first else 1.2)
        if 'cross' in bed:
            fade_in = bed['cross']
        if nxt is not None and 'cross' in nxt['said']:
            plays, fade_out = min(plays, nxt['start'] + nxt['said']['cross'] - b['start']), nxt['said']['cross']
        ends = b['start'] + plays
        late = nxt is None and ends < total - 0.05
        early = (nxt is not None and 'cross' not in nxt['said'] and ends < nxt['start'] - 0.05
                 and not any(w['start'] < ends and w['start'] + w['plays'] > nxt['start'] for w in swells))
        print(f"bed {bed['file']}: {b['start']:7.2f} - {ends:7.2f}" + (f"  (spliced {bed['splice'][0]} -> {bed['splice'][1]})" if bed.get('splice') else '')
              + ('  ! ends before the video does: silence under what follows' if late else '')
              + (f"  ! ends {nxt['start'] - ends:.1f} s before the next bed starts" if early else ''))
        k = add(b['path'])
        head = spliced(k, bed['splice'][0], bed['splice'][1], f'sp{i}') if bed.get('splice') else norm(k)
        shape = ''
        if bed.get('lift'):
            # A bed whose opening is too quiet to carry the cut into it: raised by DB until UNTIL, back down over RAMP.
            db, until, ramp = bed['lift']
            g = 10 ** (db / 20)
            shape = f"volume='if(lt(t,{until}),{g:.4f},if(lt(t,{until + ramp}),{g:.4f}-(t-{until})/{ramp}*{g - 1:.4f},1))':eval=frame,"
        delay = f',adelay={int(b["start"] * 1000)}:all=1' if b['start'] > 0 else ''
        chains.append(f'{head},atrim=0:{plays:.3f},{shape}afade=t=in:d={fade_in},afade=t=out:st={plays - fade_out:.3f}:d={fade_out}{delay}[m{i}]')
        music.append(f'[m{i}]')
    for i, w in enumerate(swells):
        swell, start, plays = w['said'], w['start'], w['plays']
        print(f"swell {swell['file']}: {start:7.2f} - {start + plays:7.2f}, loudest at {start + w['peak']:.2f}")
        k = add(w['path'])
        chains.append(f"{norm(k)},atrim=0:{plays:.3f},afade=t=out:st={plays - 1.5:.3f}:d=1.5,volume={swell.get('db', 5.0)}dB,adelay={int(start * 1000)}:all=1[sw{i}]")
        music.append(f'[sw{i}]')

    mixes = []
    if music:
        # The music drops by duck_db for every line: down over 0.3 s before it, back up over 0.6 s after it.
        floor = 10 ** (-duck_db / 20)
        win = lambda x: f"clip(min((t-{x['at'] - 0.3:.3f})/0.3,({x['to'] + 0.6:.3f}-t)/0.6),0,1)"
        duck = ''
        if cues['voice']:
            w = win(cues['voice'][0])
            for x in cues['voice'][1:]:
                w = f'max({w},{win(x)})'
            duck = f",volume='1-{1 - floor:.4f}*{w}':eval=frame"
        chains.append(f"{''.join(music)}amix=inputs={len(music)}:normalize=0:dropout_transition=0,volume={music_db}dB{duck}[music]")
        mixes.append('[music]')

    # The narration: each line at its moment, a gentle high-pass and compression.
    lines = 0
    for i, x in enumerate(cues['voice']):
        path = voice_dir / f"{x['name']}.mp3"
        if not path.exists():
            raise SystemExit(f'no audio for line {x["name"]} in {voice_dir}')
        k = add(path)
        chains.append(f"{norm(k)},highpass=f=70,acompressor=threshold=-22dB:ratio=2.5:attack=5:release=120:makeup=1.5,adelay={int(x['at'] * 1000)}:all=1[vo{i}]")
        mixes.append(f'[vo{i}]')
        lines += 1

    def moments_of(on, what):
        if isinstance(on, str):
            if on == 'captions':
                return [c['at'] for c in cues['captions']]
            got = cues['moments'].get(on)
            if got is None:
                raise SystemExit(f"{what}: the cues have no {on!r}; they have captions, {', '.join(cues['moments'])}")
            return got if isinstance(got, list) else [got]
        found = []
        for one in on:
            found += [one] if isinstance(one, (int, float)) else moments_of(one, what)
        return found

    for i, hit in enumerate(s.get('hits', [])):
        path = there(hit['file'], f'effect {i + 1}')
        moments = [t + hit.get('shift', 0.0) for t in moments_of(hit['on'], f"effect {hit['file']}")]
        print(f"effect {hit['file']} on {hit['on'] if isinstance(hit['on'], str) else 'named moments'}: {len(moments)} times at {hit.get('db', -12)} dB")
        if path is None or not moments:
            continue
        k, n = add(path), len(moments)
        chains.append(f"{norm(k)},volume={hit.get('db', -12)}dB,asplit={n}" + ''.join(f'[h{i}_{j}]' for j in range(n)))
        for j, t in enumerate(moments):
            chains.append(f'[h{i}_{j}]adelay={int(max(0, t) * 1000)}:all=1[h{i}d{j}]')
            mixes.append(f'[h{i}d{j}]')

    print(f'{lines} lines, {len(music)} music layers, {len(mixes)} layers in all, {total:.2f} s -> {out}')
    for note in notes:
        print(f'  ! {note}')
    if dry:
        return
    if not mixes:
        raise SystemExit('there is nothing to mix')

    # Cut to length by counting samples: a time-based atrim after this many amix inputs ended the mix where the first bed did.
    samples = round(total * RATE)
    pre = f"{''.join(mixes)}amix=inputs={len(mixes)}:normalize=0:dropout_transition=0,asetpts=N/SR/TB,apad=whole_len={samples},atrim=end_sample={samples}"

    def measured(graph):
        """loudnorm's own measurement of `graph`."""
        r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', *inputs, '-filter_complex',
                            ';'.join(chains + [f'{graph},loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json[aout]']),
                            '-map', '[aout]', '-f', 'null', '-'], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(r.stderr[-3000:])
        return json.loads(re.findall(r'\{[^{}]*"input_i"[^{}]*\}', r.stderr)[-1])

    # Loudness: one gain to the target, a gentle limiter for the few narration peaks that would then pass -2 dBFS, and
    # loudnorm given its own measurements so that it stays in linear mode: one more gain, no pumping.
    m0 = measured(pre)
    gain = target - float(m0['input_i'])
    leveled = f"{pre},volume={gain:.2f}dB,alimiter=limit={10 ** (-2.0 / 20):.4f}:attack=4:release=60:level=false"
    m = measured(leveled)
    ln = (f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
          f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true:print_format=json")
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-y', *inputs, '-filter_complex', ';'.join(chains + [f'{leveled},{ln},aresample={RATE}[aout]']),
                        '-map', '0:v', '-map', '[aout]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', str(RATE), '-movflags', '+faststart', str(out)],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-3000:])
    final = json.loads(re.findall(r'\{[^{}]*"normalization_type"[^{}]*\}', r.stderr)[-1])
    print(f"mixed {out}: raw mix {m0['input_i']} LUFS / {m0['input_tp']} dBTP, gain {gain:+.1f} dB, then {m['input_i']} LUFS / {m['input_tp']} dBTP "
          f"into a {final['normalization_type']} loudnorm" + ('' if final['normalization_type'] == 'linear' else '  ! not linear: it will pump; lower the peaks'))


if __name__ == '__main__':
    main(sys.argv[1:])
