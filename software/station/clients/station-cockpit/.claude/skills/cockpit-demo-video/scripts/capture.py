#!/usr/bin/env python3
"""Finds where the console's window is on a screen, so that a take records exactly its content and nothing else: no
title bar, no desktop, no other window, no notification beside it. The answer is written to PROJECT/capture.json and
every take reads it; nothing about the screen is ever written into a script.

    capture.py screens                         the screens ffmpeg can record here, by their index
    capture.py find PROJECT [--profile DIR] [--screen N] [--scale S] [--fps 60] [--bitrate 40M] [--app NAME]
    capture.py test PROJECT [--seconds 3]      records a few seconds as a take would and says what came out

`find` asks the console for its own picture of its window, grabs one frame of each screen (or of --screen), and looks
for the picture in the frame, at 2 and 1 screen pixels per point (or --scale). The console must be in front and
uncovered while it looks; the match's error says whether it was. It writes

    {"screen": N, "crop": [WIDTH, HEIGHT, LEFT, TOP], "fps": 60, "bitrate": "40M", "app": "NormaCore Cockpit", ...}

(crop is width, height, left, top, in the screen's pixels) and PROJECT/capture-check.jpg, the frame cropped that way.
Look at the check picture: all four edges must be the console's own. Run `find` again whenever the window is moved or
resized, the app is restarted with another window size, or a display is plugged in or out: the indexes move.

macOS only (ffmpeg's avfoundation). The first run asks for Screen Recording permission for the program that runs it.
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / 'cockpit-agent' / 'scripts'))
from common import duration, flags, load, picture_size, save


def screens():
    """[(index, name)] of the screens avfoundation offers."""
    out = subprocess.run(['ffmpeg', '-hide_banner', '-f', 'avfoundation', '-list_devices', 'true', '-i', ''], capture_output=True, text=True).stderr
    found = []
    for line in out.splitlines():
        hit = re.search(r'\[(\d+)\] (Capture screen \d+)', line)
        if hit:
            found.append((int(hit.group(1)), hit.group(2)))
    return found


def recorder(capture, out, crop=True):
    """The ffmpeg command that records the screen as capture.json says, to `out`. It stops when it reads q."""
    w, h, x, y = capture['crop']
    args = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'avfoundation', '-capture_cursor', '0',
            '-framerate', str(capture.get('fps', 60)), '-pixel_format', 'nv12', '-i', f"{capture['screen']}:none"]
    if crop:
        args += ['-vf', f'crop={w}:{h}:{x}:{y}']
    # videotoolbox at a high fixed rate: the hardware encoder keeps up with 60 frames a second of a 3.4k window, which
    # libx264 does not, and 40M leaves the take clean enough to be scaled and encoded again.
    return args + ['-c:v', 'h264_videotoolbox', '-b:v', str(capture.get('bitrate', '40M')), '-pix_fmt', 'yuv420p', str(out)]


def grab(screen, out, fps=60):
    """One frame of a screen, as a PNG."""
    run = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'avfoundation', '-capture_cursor', '0', '-framerate', str(fps),
                          '-pixel_format', 'nv12', '-i', f'{screen}:none', '-frames:v', '1', str(out)], capture_output=True, text=True)
    return run.returncode == 0 and Path(out).exists(), run.stderr.strip()[:300]


def locate(frame, shot, scale):
    """Where `shot` (the console's own picture, in points) lies in `frame` (a screen, in pixels) at `scale` pixels per
    point: (error, left, top, width, height), error being the mean difference of the two on 0-255. Coarse to fine, so
    that the last pass is exact to the pixel."""
    from PIL import Image, ImageChops, ImageStat
    tw, th = int(round(shot.width * scale)), int(round(shot.height * scale))
    if tw > frame.width or th > frame.height:
        return None
    best = None
    for level in (16, 4, 1):
        f = frame.reduce(level) if level > 1 else frame
        t = shot.resize((max(1, tw // level), max(1, th // level)), Image.BILINEAR)
        if best is None:
            xs, ys = range(0, f.width - t.width + 1), range(0, f.height - t.height + 1)
        else:
            cx, cy, reach = best[1] * best[3] // level, best[2] * best[3] // level, best[3] // level + 2
            xs = range(max(0, cx - reach), min(f.width - t.width, cx + reach) + 1)
            ys = range(max(0, cy - reach), min(f.height - t.height, cy + reach) + 1)
        found = None
        for y in ys:
            for x in xs:
                error = ImageStat.Stat(ImageChops.difference(f.crop((x, y, x + t.width, y + t.height)), t)).mean[0]
                if found is None or error < found[0]:
                    found = (error, x, y, level)
        if found is None:
            return None
        best = found
    return best[0], best[1], best[2], tw, th


def find(project, said):
    from PIL import Image
    from cockpit import Console
    project = Path(project)
    project.mkdir(parents=True, exist_ok=True)
    console = Console(said.get('--profile'), caller='capture.py')
    fps = int(said.get('--fps', 60))
    offered = screens()
    if not offered:
        raise SystemExit('ffmpeg offers no screen to record: is this macOS, and has this program Screen Recording permission?')
    wanted = [int(said['--screen'])] if '--screen' in said else [index for index, _ in offered]
    scales = [float(said['--scale'])] if '--scale' in said else [2.0, 1.0]
    best = None
    with tempfile.TemporaryDirectory() as tmp:
        console.screenshot(f'{tmp}/shot.png', 1.0, 'png')
        shot = Image.open(f'{tmp}/shot.png').convert('L')
        for screen in wanted:
            ok, why = grab(screen, f'{tmp}/screen-{screen}.png', fps)
            if not ok:
                print(f'screen {screen}: could not be grabbed ({why or "no frame"})')
                continue
            frame = Image.open(f'{tmp}/screen-{screen}.png')
            for scale in scales:
                hit = locate(frame.convert('L'), shot, scale)
                if hit is None:
                    continue
                print(f'screen {screen} ({frame.width}x{frame.height}) at {scale:g} px/pt: best match differs by {hit[0]:.1f} of 255, at {hit[1]},{hit[2]}')
                if best is None or hit[0] < best[0][0]:
                    best = (hit, screen, scale, frame.copy())
        if best is None:
            raise SystemExit("the console's picture fits on no screen that could be grabbed")
        (error, x, y, w, h), screen, scale, frame = best
        # Even numbers, as the encoder needs.
        w, h = w - w % 2, h - h % 2
        check = frame.crop((x, y, x + w, y + h)).convert('RGB')
        check.thumbnail((1600, 1600))
        check.save(project / 'capture-check.jpg', quality=88)
    capture = {'screen': screen, 'crop': [w, h, x, y], 'fps': fps, 'bitrate': said.get('--bitrate', '40M'),
               'app': said.get('--app', 'NormaCore Cockpit'), 'scale': scale, 'match_error': round(error, 1)}
    save(project / 'capture.json', capture)
    print(f"screen {screen}, crop {w}:{h}:{x}:{y} written to {project / 'capture.json'}; look at {project / 'capture-check.jpg'}")
    if error > 12:
        print(f'WARNING: the best match differs by {error:.1f} of 255. A still console matches within a few; this much means it was covered, '
              'moving, or on a screen that was not grabbed. Bring it to the front and run find again before any take.')
    return capture


def test(project, seconds):
    project = Path(project)
    capture = load(project / 'capture.json')
    out = project / 'capture-test.mp4'
    rec = subprocess.Popen(recorder(capture, out), stdin=subprocess.PIPE)
    try:
        import time
        time.sleep(seconds + 1.0)
    finally:
        try:
            rec.stdin.write(b'q')
            rec.stdin.flush()
        except Exception:
            pass
        rec.wait(timeout=20)
    if not out.exists():
        raise SystemExit('nothing was recorded: has this program Screen Recording permission?')
    frames = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames,r_frame_rate',
                             '-of', 'csv=p=0', str(out)], capture_output=True, text=True).stdout.strip()
    w, h = picture_size(out)
    length = duration(out)
    rate, count = (frames.split(',') + ['', ''])[:2]
    print(f'{out}: {w}x{h}, {length:.2f} s, {count} frames ({int(count) / length:.1f} a second; the stream says {rate})')
    if (w, h) != tuple(capture['crop'][:2]):
        print(f"WARNING: asked for {capture['crop'][0]}x{capture['crop'][1]}")
    if int(count) / length < capture.get('fps', 60) * 0.9:
        print('WARNING: frames were dropped: a camera glide will stutter. Close what loads the machine, or lower the bitrate or the frame rate.')
    return out


def main(argv):
    rest, said = flags(argv, valued=('--profile', '--screen', '--scale', '--fps', '--bitrate', '--app', '--seconds'))
    if not rest or rest[0] not in ('screens', 'find', 'test'):
        raise SystemExit(__doc__)
    if rest[0] == 'screens':
        for index, name in screens():
            print(f'{index}: {name}')
    elif len(rest) < 2:
        raise SystemExit(__doc__)
    elif rest[0] == 'find':
        find(rest[1], said)
    else:
        test(rest[1], float(said.get('--seconds', 3)))


if __name__ == '__main__':
    main(sys.argv[1:])
