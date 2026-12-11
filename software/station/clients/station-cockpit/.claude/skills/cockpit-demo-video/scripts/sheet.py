#!/usr/bin/env python3
"""A contact sheet: frames of a recording or of a finished video on one picture, each with its time, so that a take or
a cut is looked at in one glance instead of believed.

    sheet.py VIDEO OUT.jpg --every 5 [--from A] [--to B]     a frame every 5 seconds
    sheet.py VIDEO OUT.jpg --at 2.3 2.8 3.4 7.0              frames at those moments
    sheet.py VIDEO OUT.jpg --marks TAKE_DIR                  a frame at each mark of a take (at its picture time)
    sheet.py VIDEO OUT.jpg --cues CUES.json                  a frame in the middle of each caption of a finished video
    ...  [--cut CUT.json]    the times are the cut's; the frames are taken from the recording where the cut has them
         [--cols 4] [--width 640] [--crop X,Y,W,H]           --crop looks closer at one region of every frame

What to look for on a take's sheet: every step really shows (a refused call leaves two frames alike), nothing foreign
is in the frame (a notification, a cursor, a dialog), the cameras have a picture, robots are where the story says.
On a finished video's sheet: each caption is over what it tells of and covers nothing that matters, a sped-up stretch
carries its badge, and the first and last frames are what a viewer should see first and last.
More than about 24 frames on one sheet get too small to judge: make several sheets.
"""
import io, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import duration, load


def frame(video, t, width, crop=None):
    from PIL import Image
    chain = (f'crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]},' if crop else '') + f'scale={width}:-2'
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{max(0.0, t):.3f}', '-i', str(video), '-frames:v', '1', '-vf', chain,
                          '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True).stdout
    return Image.open(io.BytesIO(raw)).convert('RGB') if raw else None


def sheet(video, out, moments, cols=4, width=640, crop=None):
    """`moments` is [(time in the video, label)]."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.load_default(size=max(14, width // 36))
    except TypeError:  # an older Pillow
        font = ImageFont.load_default()
    tiles = [(frame(video, t, width, crop), label) for t, label in moments]
    tiles = [(img, label) for img, label in tiles if img is not None]
    if not tiles:
        raise SystemExit('no frame could be read')
    w, h = tiles[0][0].size
    band = max(22, width // 26)
    rows = (len(tiles) + cols - 1) // cols
    page = Image.new('RGB', (w * cols, (h + band) * rows), (0, 0, 0))
    d = ImageDraw.Draw(page)
    for i, (img, label) in enumerate(tiles):
        x, y = (i % cols) * w, (i // cols) * (h + band)
        page.paste(img, (x, y + band))
        d.text((x + 6, y + 2), label, font=font, fill=(232, 242, 255))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    page.save(out, quality=88)
    print(f'{out}: {len(tiles)} frames, {page.width}x{page.height}')


def main(argv):
    if len(argv) < 3 or argv[0] in ('-h', '--help'):
        raise SystemExit(__doc__)
    video, out, rest = argv[0], argv[1], argv[2:]
    said, key = {}, None
    for word in rest:
        if word.startswith('--'):
            key = word
            said[key] = []
        elif key:
            said[key].append(word)
        else:
            raise SystemExit(__doc__)
    one = lambda k, default=None: said[k][0] if said.get(k) else default
    cut = None
    if one('--cut'):
        from cut import Cut
        cut = Cut.load(one('--cut'))
    length = cut.length if cut else duration(video)
    moments = []
    if '--at' in said:
        moments = [(float(t), f'{float(t):.2f} s') for t in said['--at']]
    elif '--every' in said:
        t, step, end = float(one('--from', 0.0)), float(one('--every')), float(one('--to', length))
        while t <= end + 1e-9:
            moments.append((t, f'{t:.1f} s'))
            t += step
    elif '--marks' in said:
        take = load(Path(one('--marks')) / 'marks.json')
        lag = take.get('lag', 0.6)
        moments = [(t + lag + 0.4, f'{t + lag:.1f} {what[:38]}') for t, what in take['marks']]
        cut = None  # marks are the recording's own time
    elif '--cues' in said:
        cues = load(one('--cues'))
        moments = [((c['at'] + c['to']) / 2, f"{(c['at'] + c['to']) / 2:.1f} {c['name']}") for c in cues['captions']]
    else:
        raise SystemExit('say which frames: --every, --at, --marks or --cues')
    if cut:
        moments = [(cut.source_time(t), f'{label} (rec {cut.source_time(t):.1f})') for t, label in moments]
    crop = [int(n) for n in one('--crop').split(',')] if one('--crop') else None
    sheet(video, out, moments, int(one('--cols', 4)), int(one('--width', 640)), crop)


if __name__ == '__main__':
    main(sys.argv[1:])
