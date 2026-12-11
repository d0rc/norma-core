#!/usr/bin/env python3
"""A take: the console's window recorded at full frame rate while a script works it, with a mark for every step.
The marks are what the rest is made from: the cut, the captions, the sound cues all hang on them.

As a library, in a take script of your own:

    import sys
    sys.path.insert(0, '<this folder>')
    from take import Take, at, orbit, weighted

    with Take('PROJECT/takes/tour-3', profile='/path/to/profile', site='bench-a-lan') as take:
        # Pre-roll, not recorded: the console as the take must find it. A robot, a joint and a station camera are
        # named by their labels ('Lamp', 'shoulder', 'Camera 1'): no key is ever written down.
        take.console.ask('layout.set', HOME)
        take.start('recording: the bench as the station says it')  # brings the console to the front, starts the recorder
        take.hold(3)
        take.do('c1 fly-over: once round the bench', ('views.camera', {'camera': 'main', 'orbit': orbit([...], travel=2.6)}))
        take.until(18.0)
        take.do('c2 crane over the lamp', ('views.camera', {...}), ('other-site', 'layout.set', {...}))
        take.wait_for('c3 the lanes have filled', lambda: filled(), within=22)
        take.hold(7)
    # leaving the block writes marks.json and stops the recorder, also when the script fails half-way

Give every step a mark that starts with a short name of its own ("c1 ", "k5b "): captions.py finds a step by how its
mark starts. A refusal is marked with the console's words ("... REFUSED ...") and so is anything a call was taken with
but could not do ("... NOT ALL DONE ...": an orbit aimed at a robot the bench has not), and the take goes on, because
a take with one such call is still worth looking at; read the marks before using it.

Two changes that must land together, or a second apart to the frame, are asked ahead of their moment and made by the
console itself (cockpit-agent's recipes, "Landing changes on a beat"): `take.console.call(method, params, at_ms=…)`,
then `take.until(t)` and `take.mark('c4 …')` at that moment, since `take.do` marks when a call is answered.

    take.py lag TAKE_DIR [MARK_PREFIX]     how long after a mark its step shows in the picture (about 0.6 s here)
    take.py marks TAKE_DIR                 the marks, with picture times

What a take does not do: it never restarts the console, never turns Motion on (only a person does), and puts nothing
back afterwards. The console is left as the take ends it so that it can be looked at; put it back with the number the
take prints at its end (cockpit-agent's `cockpit.py back N`: the change the console stood at when the take began,
kept in marks.json as "began"). TAKE_DIR/before holds a snapshot too, for a console that was restarted since
(snapshot.py restore TAKE_DIR/before). Anything that moves an arm goes through the
cockpit-motion skill: `take.motion` is its gesture module, and `take.gesture(plan)` runs one of its plans with this
take's marks.
"""
import json, os, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / 'cockpit-agent' / 'scripts'))
from cockpit import Console, at, orbit, weighted  # noqa: F401  (re-exported for take scripts)
from capture import recorder
from common import load, save

LAG = 0.6  # the picture shows a step this long after its mark, where it was measured; `take.py lag` measures it


class Take:
    def __init__(self, out, profile=None, site=None, project=None, record=True, console=None, snapshot=True):
        """`out` is the take's own folder (a new one for every take: takes are kept, not overwritten). `project` is
        where capture.json is; by default two folders up from `out` (PROJECT/takes/NAME)."""
        self.out = Path(out)
        if (self.out / 'screen.mp4').exists() and record:
            raise SystemExit(f'{self.out} already holds a take: give this one a folder of its own')
        self.out.mkdir(parents=True, exist_ok=True)
        self.project = Path(project) if project else self.out.parent.parent
        self.console = console or Console(profile, site, caller='take')
        self.record, self.snapshot = record, snapshot
        self.capture = load(self.project / 'capture.json') if record else None
        self.marks, self.t0, self.rec, self.extra = [], None, None, {}

    def __enter__(self):
        return self

    def __exit__(self, kind, error, trace):
        self.end(failed=None if kind is None else f'{kind.__name__}: {error}')
        return False

    # Time and marks.
    def now(self):
        return round(time.time() - self.t0, 2) if self.t0 else 0.0

    def mark(self, what):
        self.marks.append((self.now(), what))
        print(f'{self.now():7.2f}s  {what}', flush=True)

    def hold(self, seconds):
        time.sleep(max(0.0, seconds))

    def until(self, t):
        """Waits until `t` seconds into the take: steps placed by the clock keep their places when a call is slow."""
        time.sleep(max(0.0, t - (time.time() - self.t0)))

    # The console.
    def do(self, what, *calls):
        """Calls sent together for one step, marked as one once they are answered. Each is (method, params) or
        (site, method, params). Returns the answers."""
        answers, bad, short = [], [], []
        for call in calls:
            site, method, params = call if len(call) == 3 else (None, *call)
            answer = self.console.call(method, params, site)
            answers.append(answer)
            if not answer.get('ok'):
                bad.append(f"{method}: {json.dumps(answer.get('error'))[:200]}")
            short += [f'{method}: {problem}'[:200] for problem in (answer.get('result') or {}).get('problems') or []]
        self.mark(what + (f"  REFUSED {'; '.join(bad)}" if bad else '') + (f"  NOT ALL DONE {'; '.join(short)}" if short else ''))
        return answers

    def keep_trying(self, what, call, within=10.0):
        """A call the console cannot take yet (a site just added is still connecting): asked until it is taken.
        Returns the last answer."""
        site, method, params = call if len(call) == 3 else (None, *call)
        taken = self.console.keep_trying(method, params, site, within=within)
        self.mark(what + ('' if taken.get('ok') else f"  REFUSED for {within:g} s: {json.dumps(taken.get('error'))[:200]}"))
        return taken

    def wait_for(self, what, test, within=30.0, every=0.4):
        """Waits until test() is true (a history sampled, lanes filled from a far station) and marks how long it took.
        These waits are what a cut speeds up, so the mark at their end is where the cut returns to real time."""
        start = time.time()
        while time.time() - start < within:
            if test():
                self.mark(f'{what} ({time.time() - start:.1f} s)')
                return True
            time.sleep(every)
        self.mark(f'{what}  NOT within {within:g} s')
        return False

    @property
    def motion(self):
        """The cockpit-motion skill's gesture module (plan, run, release). That skill owns everything about moving an
        arm: read it before a take that moves one. Nothing here turns Motion on, and nothing releases on its own."""
        folder = HERE.parent.parent / 'cockpit-motion' / 'scripts'
        if not (folder / 'gesture.py').exists():
            raise SystemExit(f'the cockpit-motion skill is not beside this one ({folder}): a take that moves an arm needs it')
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
        import gesture
        return gesture

    def gesture(self, plan):
        """Runs a plan made with take.motion.plan(take.console, spec), each call and its result marked in this take.
        Returns why it stopped, or None when it ran to its end; a stop is marked STOPPED and the take goes on, so
        decide in the script what the picture should do then (usually: hold, end, and never release after a stop)."""
        return self.motion.run(self.console, plan, mark=self.mark)

    # The recording.
    def start(self, what='recording', settle=3.0):
        """Ends the pre-roll: notes the change the console stands at and saves how it stands, brings it to the front,
        lets the screen settle, starts the recorder and the clock."""
        try:
            self.extra['began'] = self.console.change()
        except Exception as error:  # a take is not lost for it
            print(f'the change the console stands at was not read: {error}')
        if self.snapshot:
            try:
                import snapshot
                snapshot.save(self.console, self.out / 'before', over=True)
            except (Exception, SystemExit) as error:  # a take is not lost for a snapshot
                print(f'the console was not saved before the take: {error}')
        if self.record:
            app = self.capture.get('app')
            if app and sys.platform == 'darwin':
                subprocess.run(['osascript', '-e', f'tell application "{app}" to activate'], capture_output=True)
        time.sleep(settle)
        if self.record:
            self.rec = subprocess.Popen(recorder(self.capture, self.out / 'screen.mp4'), stdin=subprocess.PIPE)
            time.sleep(1.0)
            if self.rec.poll() is not None:
                raise SystemExit('the recorder stopped at once: run capture.py test, and check Screen Recording permission')
        self.t0 = time.time()
        self.mark(what)

    def end(self, failed=None):
        if self.t0 is None:
            return
        self.mark('end' if failed is None else f'FAILED {failed}')
        if self.rec is not None:
            try:
                self.rec.stdin.write(b'q')
                self.rec.stdin.flush()
                self.rec.wait(timeout=30)
            except Exception:
                self.rec.kill()
            self.rec = None
        save(self.out / 'marks.json', {'marks': self.marks, 'recorded': self.record, 'capture': self.capture, 'lag': LAG, **self.extra})
        refused = [what for _, what in self.marks if 'REFUSED' in what or 'NOT ALL DONE' in what or 'STOPPED' in what or 'NOT within' in what or what.startswith('FAILED')]
        print(f"{len(self.marks)} marks in {self.out / 'marks.json'}" + (f'; {len(refused)} to read before using this take:' if refused else ''))
        for what in refused:
            print(f'  ! {what[:240]}')
        if 'began' in self.extra:
            print(f"the console is left as the take ended it; `cockpit.py back {self.extra['began']}` puts it back as it stood when the take began")
        self.t0 = None


def lag(take_dir, prefix=None, window=2.5):
    """How long after a mark the picture first changes: frames around the mark, small and grey, each against the one
    just before the mark. Pick a mark whose step changes the screen at once (a layout, a hop of the view)."""
    from PIL import Image, ImageChops, ImageStat
    take_dir = Path(take_dir)
    marks = load(take_dir / 'marks.json')['marks']
    found = []
    for t, what in marks[1:]:
        if prefix is not None and not what.startswith(prefix):
            continue
        if what == 'end' or 'REFUSED' in what or 'NOT ALL DONE' in what:
            continue
        a, fps, w, h = max(0.0, t - 0.5), 30, 320, 180
        raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{a:.3f}', '-t', f'{window + 0.5:.3f}', '-i', str(take_dir / 'screen.mp4'),
                              '-vf', f'fps={fps},scale={w}:{h},format=gray', '-f', 'rawvideo', '-'], capture_output=True).stdout
        frames = [Image.frombytes('L', (w, h), raw[i:i + w * h]) for i in range(0, len(raw) - w * h + 1, w * h)]
        before = int((t - a) * fps) - 2  # still the old picture: the mark is written once the call is answered
        if before < 1 or len(frames) < before + 5:
            continue
        base = frames[before]
        quiet = max(ImageStat.Stat(ImageChops.difference(frames[i], frames[i - 1])).mean[0] for i in range(1, before + 1))
        for i in range(before + 1, len(frames)):
            if ImageStat.Stat(ImageChops.difference(frames[i], base)).mean[0] > max(0.6, quiet * 4):
                found.append((what, round(a + i / fps - t, 2)))
                break
        if prefix is not None:
            break
    for what, seconds in found:
        print(f'{seconds:+5.2f} s  {what[:70]}')
    if found:
        middle = sorted(s for _, s in found)[len(found) // 2]
        print(f'the picture lags the marks by about {middle:.2f} s (the middle of {len(found)}; a step that starts with a slow glide reads late)')
        return middle
    print('no mark was followed by a change of the picture')
    return None


def main(argv):
    if len(argv) < 2 or argv[0] not in ('lag', 'marks'):
        raise SystemExit(__doc__)
    if argv[0] == 'lag':
        lag(argv[1], argv[2] if len(argv) > 2 else None)
    else:
        said = load(Path(argv[1]) / 'marks.json')
        for t, what in said['marks']:
            print(f"{t:7.2f}  picture {t + said.get('lag', LAG):7.2f}  {what[:150]}")


if __name__ == '__main__':
    main(sys.argv[1:])
