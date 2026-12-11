#!/usr/bin/env python3
"""Keeps the narration's audio in step with its words. The words live in PROJECT/voice.json; each line's audio is
PROJECT/audio/voice/NAME.mp3, and its length sets the timing of everything, so a line whose words changed after its
audio was made must be made again before anything is assembled.

    voice.py PROJECT status              every line: its seconds, and whether its audio is there and still says its words
    voice.py PROJECT requests [NAME...]  the speech requests for the lines that need audio, as JSON; nothing is sent
    voice.py PROJECT took NAME FILE      FILE becomes the line's audio; the audio it replaces is kept as NAME-vN.mp3

voice.json:

    {"voice": "Brian", "endpoint": "elevenlabs/tts/eleven-v4",
     "settings": {"stability": 0.6, "language_code": "en", "output_format": "mp3_44100_192"},
     "lines": [{"name": "title", "text": "The words exactly as they are to be read."}, ...]}

This script generates nothing and pays for nothing: `requests` prints what to send with whatever speech tool the
session has (references/sound.md), and `took` files what came back. Download into a folder of its own first, then
`took` each file: a download straight into audio/voice would overwrite a take you may want back.
"""
import hashlib, json, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import duration, load, save, within


def state(project):
    v = load(project / 'voice.json')
    folder = within(project, v.get('dir', 'audio/voice'))
    made_path = folder / 'made.json'
    made = load(made_path) if made_path.exists() else {}
    return v, folder, made_path, made


def needs(line, folder, made):
    audio = folder / f"{line['name']}.mp3"
    if not audio.exists():
        return 'no audio'
    was = made.get(line['name'])
    if was is None:
        return 'unknown words'  # audio that was filed by hand: nothing says which words it reads
    if was['text'] != line['text']:
        return 'words changed'
    return ''


def main(argv):
    if len(argv) < 2 or argv[1] not in ('status', 'requests', 'took'):
        raise SystemExit(__doc__)
    project = Path(argv[0])
    v, folder, made_path, made = state(project)
    names = [l['name'] for l in v['lines']]
    if len(set(names)) != len(names):
        raise SystemExit('two lines have the same name')
    if argv[1] == 'status':
        total = 0.0
        for line in v['lines']:
            audio = folder / f"{line['name']}.mp3"
            seconds = duration(audio) if audio.exists() else 0.0
            total += seconds
            why = needs(line, folder, made)
            print(f"{line['name']:8s} {seconds:5.2f} s  {('! ' + why) if why else 'ok':16s} {line['text'][:90]}")
        print(f'{len(names)} lines, {total:.1f} s of narration')
    elif argv[1] == 'requests':
        wanted = argv[2:] or [l['name'] for l in v['lines'] if needs(l, folder, made) in ('no audio', 'words changed')]
        requests = []
        for line in v['lines']:
            if line['name'] in wanted:
                # A key of the words themselves: asking twice for the same words is recognised as the same request.
                key = hashlib.sha1((v.get('voice', '') + '|' + line['text']).encode()).hexdigest()[:10]
                requests.append({'index': len(requests), 'endpoint_id': v.get('endpoint', 'elevenlabs/tts/eleven-v4'), 'submission_key': f"vo-{line['name']}-{key}",
                                 'input': {'text': line['text'], 'voice': v.get('voice', 'Brian'), **v.get('settings', {'stability': 0.6, 'language_code': 'en', 'output_format': 'mp3_44100_192'})}})
        print(json.dumps({'requests': requests}, indent=1, ensure_ascii=False))
    else:
        if len(argv) != 4:
            raise SystemExit('voice.py PROJECT took NAME FILE')
        name, source = argv[2], Path(argv[3])
        line = next((l for l in v['lines'] if l['name'] == name), None)
        if line is None:
            raise SystemExit(f"voice.json has no line {name}; it has {', '.join(names)}")
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f'{name}.mp3'
        if target.exists():
            n = 1
            while (folder / f'{name}-v{n}.mp3').exists():
                n += 1
            shutil.move(str(target), str(folder / f'{name}-v{n}.mp3'))
            print(f'the audio it replaces is kept as {name}-v{n}.mp3')
        shutil.copyfile(str(source), str(target))
        made[name] = {'text': line['text'], 'voice': v.get('voice')}
        save(made_path, made)
        print(f"{name}: {duration(target):.2f} s, \"{line['text'][:70]}\"")


if __name__ == '__main__':
    main(sys.argv[1:])
