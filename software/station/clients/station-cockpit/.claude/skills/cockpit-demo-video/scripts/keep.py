#!/usr/bin/env python3
"""Keeps a version of the video before anyone sees it: the finished files and everything they were made from, under a
label that is never reused. Feedback comes as "the earlier one was better at the start"; without the earlier one and
its manifests there is nothing to go back to, and a re-render overwrites the working files in place.

    keep.py PROJECT                 the versions kept so far
    keep.py PROJECT LABEL [NOTE]    keep the current state as versions/LABEL (v7, v7-shorter-opening)

What is kept: the videos video.json and sound.json name as their outputs, the cues, every .json in the project folder
and in cuts/ and captions/, and the note. Takes, audio and cards are not copied (they are large, and a take or a voice
file is never overwritten in the first place); the manifests name the ones this version used.
"""
import shutil, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import duration, load, save, within


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        raise SystemExit(__doc__)
    project = Path(argv[0]).resolve()
    versions = project / 'versions'
    if len(argv) == 1:
        for folder in sorted(versions.glob('*/kept.json'), key=lambda f: f.stat().st_mtime):
            kept = load(folder)
            print(f"{folder.parent.name:24s} {kept['at']}  " + ', '.join(f"{v['file']} {v['seconds']:.1f} s" for v in kept['videos']) + (f"  {kept['note']}" if kept.get('note') else ''))
        return
    label, note = argv[1], ' '.join(argv[2:])
    target = versions / label
    if target.exists():
        raise SystemExit(f'{label} is already kept: a label is never reused; pick the next one')
    outputs = []
    for manifest, default in (('video.json', None), ('sound.json', None)):
        path = project / manifest
        if path.exists() and load(path).get('out'):
            outputs.append(within(project, load(path)['out']))
    outputs = [f for f in outputs if f.exists()]
    if not outputs:
        raise SystemExit('there is no finished video to keep: video.json and sound.json name none that exists')
    target.mkdir(parents=True)
    videos = []
    for f in outputs:
        shutil.copy2(str(f), str(target / f.name))
        videos.append({'file': f.name, 'seconds': duration(f), 'bytes': f.stat().st_size})
        cues = f.parent / 'cues.json'
        if cues.exists():
            shutil.copy2(str(cues), str(target / 'cues.json'))
    for pattern in ('*.json', 'cuts/*.json', 'captions/*.json'):
        for f in project.glob(pattern):
            (target / f.relative_to(project)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(f), str(target / f.relative_to(project)))
    save(target / 'kept.json', {'label': label, 'at': time.strftime('%Y-%m-%d %H:%M'), 'note': note, 'videos': videos})
    print(f"kept as {target}: " + ', '.join(f"{v['file']} ({v['seconds']:.1f} s)" for v in videos))


if __name__ == '__main__':
    main(sys.argv[1:])
