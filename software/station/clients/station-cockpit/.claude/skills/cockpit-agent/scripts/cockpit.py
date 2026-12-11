#!/usr/bin/env python3
"""Calls a running NormaCore Cockpit's agent link from a script, with the helpers every script ended up writing:
waiting for the link and for a site's history, waiting for a change to be on the screen, going back to where the
console stood, the console's own picture of its window or of one panel, and the small builders for viewpoints,
orbits and weighted components.

As a library:
    sys.path.insert(0, '<this folder>')
    from cockpit import Console, at, orbit, weighted
    c = Console(profile='/path/to/profile', site='bench-a-lan')
    began = c.change()                                   # the number to go back to: c.back(began)
    c.ask('views.camera', {'camera': 'main', 'orbit': orbit([at(20, 15, 0.8, target={'robot': 'Lamp'})], travel=4)})
    c.done()                                             # until that change is drawn and at rest

As a command (the answer on one line of JSON; exit 1 when the console refused):
    cockpit.py [--profile DIR] [--site ID|LABEL] METHOD [JSON] [--full]
    cockpit.py [--profile DIR] keys                      every site: its robots, joints, cameras, lanes, views, defined kinds
    cockpit.py [--profile DIR] wait [--sampled] [--timeout S]
    cockpit.py [--profile DIR] shot FILE [--panel NAME] [--site S] [--scale 0.5] [--format jpeg|png] [--no-settle]
    cockpit.py [--profile DIR] change                    the latest change's number: what `back N` goes back to
    cockpit.py [--profile DIR] back N                    console.restore to change N, and what it put back

--full adds "detail": "full" to a read: every read answers a short summary in words unless asked for more.
The profile is where the console keeps agent.json (the link's address and token): --profile, or COCKPIT_USER_DATA, or
the app's own folder. Nothing here writes the token anywhere.
"""
import base64, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path

# The console waits 15 s for a method's answer and longer for the ones below (shared/agent-methods.ts, answerMsOf);
# a caller waits a little longer than the console does. console.wait is as long as it is asked to wait, and 5 s more.
ANSWER_S = {'servos.move': 35, 'servos.pose': 160, 'cameras.format': 30, 'dogzilla.action': 50, 'dogzilla.stop': 50}
WAIT_MOST_S = 120
# Methods that refuse a call that names a site (known issues): they are sent without one, whatever the Console is for.
NO_SITE = ('library.list',)


class Refused(Exception):
    """The console answered and said no. Its words are the message; `error` is the whole error it sent."""

    def __init__(self, method, error):
        self.method, self.error = method, error or {}
        problems = self.error.get('problems') or []
        super().__init__(f"{method}: {self.error.get('message', 'refused')}" + ''.join(f'\n  ! {p}' for p in problems))


def flags(argv, valued=(), switches=()):
    """Splits a command line into its words and its flags, wherever the flags stand. A flag that is not known stops the
    script: a misspelt --dry or --no-settle must not quietly do the real thing. Returns (words, {flag: value or True})."""
    words, said, index = [], {}, 0
    while index < len(argv):
        word = argv[index]
        if word in valued:
            if index + 1 >= len(argv):
                raise SystemExit(f'{word} needs a value')
            said[word] = argv[index + 1]
            index += 2
        elif word in switches:
            said[word] = True
            index += 1
        elif word.startswith('--') or (word.startswith('-') and len(word) > 1 and not word[1].isdigit()):
            raise SystemExit(f'unknown flag {word}: this command takes {", ".join(sorted(set(valued) | set(switches))) or "no flags"}')
        else:
            words.append(word)
            index += 1
    return words, said


def package_dir():
    """The station-cockpit package: where COCKPIT_DIR says, or the one this skill sits in."""
    said = os.environ.get('COCKPIT_DIR')
    for candidate in ([Path(said)] if said else []) + list(Path(__file__).resolve().parents):
        if (candidate / 'scripts' / 'agent.mjs').exists():
            return candidate
    raise SystemExit('station-cockpit was not found: set COCKPIT_DIR to the package folder (the one holding scripts/agent.mjs)')


def default_profile():
    name = json.load(open(package_dir() / 'package.json'))['name']
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / name
    if sys.platform.startswith('win'):
        return Path(os.environ.get('APPDATA', Path.home() / 'AppData' / 'Roaming')) / name
    return Path.home() / '.config' / name


def at(azimuth, elevation, distance, *, target=None, name=None, lens=None):
    """One viewpoint of an orbit. `target` is {'robot': label or key}, with 'link' for one of its links, or
    {'at': {'x', 'y', 'z'}}; the bench's middle where none is said. The three after the numbers go by name only.
    A robot the bench has not is looked at as the bench's middle, and the answer's `problems` says so: read them."""
    point = {'azimuth': azimuth, 'elevation': elevation, 'distance': distance}
    for key, value in (('target', target), ('name', name), ('lens', lens)):
        if value is not None:
            point[key] = value
    return point


def orbit(points, travel, dwell=0, loop=False, repeat='once'):
    """An orbit the camera walks once and rests at the end of: `travel` seconds between two points, `dwell` at each.
    The console's own defaults are the other way (8 s at each point, round and round for good), which is why this is
    here. The camera first glides from where it is to the first point, over `travel`, and the walk begins there."""
    return {'points': points, 'dwell': dwell, 'travel': travel, 'loop': loop, 'repeat': repeat}


def weighted(component, weight, **more):
    """A component of a layout tree with its weight in a row or column (and anything else: min, site, options)."""
    return {**component, 'weight': weight, **more}


class Console:
    def __init__(self, profile=None, site=None, caller='cockpit.py'):
        """`site` is a site's id or its label; calls go to it unless they name another, and reads tell of it alone.
        None: the console's first site for a call about one, and every site for a read.
        `caller` is the name the console's tray shows for these calls."""
        self.profile = Path(profile or os.environ.get('COCKPIT_USER_DATA') or default_profile())
        self.site, self.caller = site, caller
        self._ids = {}

    def link(self):
        """The link's address and token. Read on every call: a console started again writes the file again."""
        file = self.profile / 'agent.json'
        if not file.exists():
            raise SystemExit(f'no agent link at {file}: the console has to be running on this profile (launch.sh starts it)')
        return json.load(open(file))

    def call(self, method, params=None, site=None, timeout=None, at_ms=None, wide=False):
        """One method. The answer as the console gave it: {'ok': True, 'result': ..., 'console': {nowMs, change, drawn}}
        or {'ok': False, 'error': {...}, 'console': ...}. `at_ms` holds a change for that moment of the console's clock.
        `wide` sends no site, also from a Console made for one: a read then tells of every site."""
        body = {'method': method, 'params': params}
        if (site or self.site) and not wide and method not in NO_SITE:
            body['site'] = self.site_id(site or self.site)
        if at_ms is not None:
            body['atMs'] = at_ms
        if timeout is None and method == 'console.wait':
            timeout = min((params or {}).get('timeout', 5), WAIT_MOST_S) + 10
        return self._post(body, timeout or ANSWER_S.get(method, 20))

    def site_id(self, name):
        """The console takes a site's id only; a label ('bench-a.lan') is looked up once and remembered."""
        if name not in self._ids:
            answer = self._post({'method': 'console.describe', 'params': None}, 10)
            sites = (answer.get('result') or {}).get('sites', []) if answer.get('ok') else []
            found = [s['id'] for s in sites if name in (s['id'], s['label'])]
            if len(found) != 1:
                return name  # the console answers for itself what it does not know
            self._ids[name] = found[0]
        return self._ids[name]

    def _post(self, body, timeout):
        link = self.link()
        request = urllib.request.Request(link['url'] + '/rpc', data=json.dumps(body).encode(), headers={
            'authorization': f"Bearer {link['token']}", 'content-type': 'application/json', 'x-cockpit-caller': self.caller})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            try:
                return json.load(error)
            except Exception:
                return {'ok': False, 'error': {'message': f'the link answered {error.code}'}}
        except Exception as error:  # nothing listening, or no answer in time
            return {'ok': False, 'error': {'message': f'no answer from the console: {error}'}}

    def ask(self, method, params=None, site=None, timeout=None, at_ms=None, wide=False):
        """One method's result, or Refused with the console's own words."""
        answer = self.call(method, params, site, timeout, at_ms, wide)
        if not answer.get('ok'):
            raise Refused(method, answer.get('error'))
        return answer.get('result')

    def full(self, method, site=None, wide=False, **narrowed):
        """A read in full ("detail": "full"), narrowed by robot=, joint=, camera= and the like where the read takes them.
        Without it every read answers a few lines of words and only what a next call names. A Console made for one
        site reads that site alone; `wide=True` reads every site."""
        return self.ask(method, {'detail': 'full', **narrowed}, site, wide=wide)

    def keep_trying(self, method, params=None, site=None, within=10.0, every=0.05):
        """A call that needs something the console is still taking in (a station just attached, still connecting):
        asked again until it is taken."""
        until = time.time() + within
        while True:
            answer = self.call(method, params, site)
            if answer.get('ok') or time.time() >= until:
                return answer
            time.sleep(every)

    # What is there. A call names a robot, a joint or a station camera by its label, so these are for scripts that
    # need more than the name: a robot's key, its bus, whether it is there at all.

    def sites(self):
        """Every site, in full, whatever site this Console is for."""
        return self.full('console.describe', wide=True)['sites']

    def site_of(self, name=None):
        """A site by its id or its label; the one this console was made for, or the first, where none is named."""
        sites, name = self.sites(), name or self.site
        if name is None:
            if not sites:
                raise SystemExit('the console has no site: ask for a station address and call sites.add')
            return sites[0]
        found = [s for s in sites if name in (s['id'], s['label'])]
        if len(found) != 1:
            raise SystemExit(f"no one site is called {name!r}: there are {[s['id'] for s in sites]}")
        return found[0]

    def _one(self, things, label, what):
        found = [t for t in things if t['label'].lower() == label.lower()] or [t for t in things if label.lower() in t['label'].lower()]
        if len(found) != 1:
            raise SystemExit(f"{len(found)} {what}s match {label!r}: there are {[t['label'] for t in things]}")
        return found[0]

    def robot(self, label, site=None):
        """A robot of a site by its label ('Lamp', 'SO-101 follower'), part of it or any case: its key is robot['key']."""
        return self._one(self.site_of(site)['robots'], label, 'robot')

    def camera(self, label, site=None):
        return self._one(self.site_of(site)['cameras'], label, 'camera')

    def bus(self, robot_label, site=None):
        """The adapter serial of a robot's servo bus, as servos.list in full names its buses."""
        key = self.robot(robot_label, site)['key']
        if not key.startswith('bus:'):
            raise SystemExit(f'{robot_label} is on no servo bus (its key is {key})')
        return key[4:].split('|')[0]

    # Waiting, and going back.

    def wait(self, timeout=60.0):
        """Until the link answers: after a launch, the page takes a few seconds more than agent.json does."""
        until = time.time() + timeout
        while time.time() < until:
            if (self.profile / 'agent.json').exists() and self.call('console.describe', timeout=5).get('ok'):
                return True
            time.sleep(0.5)
        return False

    def wait_sampled(self, sites=None, timeout=120.0):
        """Until each site's recording has its extent and its overview sampled. Before that the timeline says "sampling
        history", signals.history is refused and a seek finds no moment. Seconds it took, or None."""
        began = time.time()
        while time.time() - began < timeout:
            answer = self.call('console.describe', {'detail': 'full'}, timeout=10, wide=True)
            if answer.get('ok'):
                asked = [s for s in answer['result']['sites'] if sites is None or s['id'] in sites]
                if not asked:
                    raise SystemExit('there is no site to wait for: a new profile has none (sites.add, with an address from the person who runs the station)')
                if all(s['recording']['extentKnown'] and not s['recording']['shapeSampling'] for s in asked):
                    return round(time.time() - began, 1)
            time.sleep(1.0)
        return None

    def change(self):
        """The number of the console's latest change, whoever made it. Read it before the first change of a session:
        back(that number) puts the screen back as it stood then."""
        answer = self.call('console.describe', {'detail': 'problems'}, timeout=10)
        if 'console' not in answer:
            raise Refused('console.describe', answer.get('error'))
        return answer['console']['change']

    def done(self, change=None, timeout=5):
        """Until a change (the latest where none is named) is drawn and the screen is at rest: console.wait. The answer
        says `done`, and where it is False what is `still` on its way, or that the drawing is `failing`. A camera
        walking on round its orbit is not waited for; its glide to the first point is."""
        params = {'timeout': timeout}
        if change is not None:
            params['change'] = change
        return self.ask('console.wait', params)

    def back(self, to):
        """The screen's arrangement as it stood after change `to` (console.restore): panels, kinds, each site's bench,
        view cameras, lanes and timeline. A person's changes since go back with yours: the receipt says whose each was.
        Never put back: which sites are attached, Motion, and where any servo is."""
        return self.ask('console.restore', {'to': to})

    # The console's own picture of its window, through its MCP server as any client gets it.

    def screenshot(self, path, scale=0.5, format='jpeg', settle=True, panel=None, site=None):
        """Writes the picture to `path` (make it absolute) and returns the console's caption: which change it shows, and
        what was still moving. `panel` pictures one panel, named as layout.get names it ('bench', 'bench close',
        'timeline') or by the title it shows ('Lamp', 'Camera 1'); a station camera's panel is the frame it shows.
        Each picture waits up to 3 s for the latest change unless settle is False, so this is for looking, not filming."""
        link = self.link()
        mcp = link['mcp']

        def post(message, protocol=None, session=None):
            headers = {'authorization': mcp['headers']['Authorization'], 'content-type': 'application/json', 'accept': 'application/json, text/event-stream'}
            if protocol:
                headers['mcp-protocol-version'] = protocol
            if session:
                headers['mcp-session-id'] = session
            request = urllib.request.Request(mcp['url'], data=json.dumps(message).encode(), headers=headers)
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response), response.headers.get('mcp-session-id')

        hello, session = post({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                               'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': self.caller, 'version': '0'}}})
        arguments = {'scale': scale, 'format': format}
        if not settle:
            arguments['settle'] = False
        if panel:
            arguments['panel'] = panel
            if site or self.site:
                arguments['site'] = self.site_id(site or self.site)
        answer, _ = post({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'screenshot', 'arguments': arguments}},
                         hello['result']['protocolVersion'], session)
        result = answer.get('result') or {}
        image = next((part for part in result.get('content', []) if part.get('type') == 'image'), None)
        if answer.get('error') or result.get('isError') or image is None:
            said = (answer.get('error') or {}).get('message') or '; '.join(part.get('text', '') for part in result.get('content', []))
            raise Refused('screenshot', {'message': said or 'no picture was answered'})
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(base64.b64decode(image['data']))
        return next((part.get('text', '') for part in result['content'] if part.get('type') == 'text'), '')


def _keys(console):
    """Every site at a glance: what there is to name, and how each thing stands."""
    described = console.full('console.describe')
    servos = {s['id']: s for s in (console.call('servos.list', {'detail': 'full'}).get('result') or {}).get('sites', [])}
    views = {s['site']: s for s in (console.call('views.list').get('result') or {}).get('sites', [])}
    kinds = [k['kind'] for k in (console.call('library.list', {'detail': 'full'}).get('result') or {}).get('kinds', []) if k.get('defined')]
    stamp = console.call('console.describe', {'detail': 'problems'}).get('console', {})
    print(f"window {described['window']['w']}x{described['window']['h']}; change {stamp.get('change', '?')}; kinds defined on the way: {', '.join(kinds) or 'none'}")
    for site in described['sites']:
        moving = servos.get(site['id'], {})
        recording = site['recording']
        print(f"\nsite {site['id']} ({site['label']}): motion {moving.get('motion', '?')}; station {moving.get('station', '?')}; "
              f"{'live' if recording['follow'] else 'paused'}; history {'sampled' if recording['extentKnown'] and not recording['shapeSampling'] else 'still sampling'}")
        buses = {'bus:' + b['key']: b for b in moving.get('buses', [])}
        for robot in site['robots']:
            bus = buses.get(robot['key'], {})
            motors = bus.get('motors', [])
            holding = [m.get('name') or m['id'] for m in motors if m.get('torque')]
            print(f"  robot  {robot['label']:<22} {robot['key']:<40} {robot['model']}/{robot['role']}"
                  + (f"  {bus.get('voltageV', '?')} V" if bus else '') + (f", holding {holding}" if holding else ''))
            if motors:
                print('         joints: ' + ', '.join(f"{m['id']} {m.get('name') or '(no name)'}" for m in motors))
        for camera in site['cameras']:
            print(f"  camera {camera['label']:<22} {camera['key']}  ({camera['stream']}, {camera['state']})")
        for lamp in site.get('lamps', []):
            print(f"  lamp   {lamp['lamp']}  (a Wi-Fi lamp, {'reached' if lamp.get('online') else 'not reached'}: lamps.list tells of it)")
        seen = views.get(site['id'], {})
        if seen:
            print('  views  ' + ', '.join(f"{v['view']} through {v['camera']}" for v in seen.get('views', [])) + '; cameras ' + ', '.join(c['name'] for c in seen.get('cameras', [])))
        lanes = site.get('lanes', [])
        print(f"  lanes  {len(lanes)}, {'the console’s choice' if site.get('lanesAutomatic') else 'as pinned'}: " + ', '.join(lane['id'].split('#')[-1] for lane in lanes))
        for note in site.get('notes', []):
            print(f"  note   {note['text'] if isinstance(note, dict) else note}")


def main(argv):
    rest, said = flags(argv, valued=('--profile', '--site', '--timeout', '--scale', '--format', '--panel'), switches=('--sampled', '--no-settle', '--full'))
    profile, site = said.get('--profile'), said.get('--site')
    if not rest:
        raise SystemExit(__doc__)
    console = Console(profile, site)
    what = rest[0]
    if what == 'keys':
        _keys(console)
    elif what == 'wait':
        timeout = float(said.get('--timeout', 120))
        if not console.wait(timeout):
            raise SystemExit(f'the console did not answer in {timeout:.0f} s')
        if '--sampled' in said:
            took = console.wait_sampled(timeout=timeout)
            if took is None:
                raise SystemExit(f'still sampling after {timeout:.0f} s')
            print(f'the console answers; histories sampled after {took} s')
        else:
            print('the console answers')
    elif what == 'shot':
        if len(rest) < 2:
            raise SystemExit('shot FILE [--panel NAME] [--site S] [--scale 0.5] [--format jpeg|png, by default from FILE] [--no-settle]')
        try:
            fmt = said.get('--format') or ('png' if rest[1].lower().endswith('.png') else 'jpeg')
            print(console.screenshot(os.path.abspath(rest[1]), float(said.get('--scale', 0.5)), fmt, '--no-settle' not in said, said.get('--panel')), os.path.abspath(rest[1]))
        except Refused as refused:
            raise SystemExit(str(refused))
    elif what == 'change':
        print(console.change())
    elif what == 'back':
        if len(rest) != 2 or not rest[1].isdigit():
            raise SystemExit('back N: the number of the change to go back to (cockpit.py change, read before your first change)')
        try:
            print(console.back(int(rest[1]))['words'])
        except Refused as refused:
            raise SystemExit(str(refused))
    else:
        params = json.loads(rest[1]) if len(rest) > 1 else None
        if '--full' in said:
            params = {'detail': 'full', **(params or {})}
        answer = console.call(what, params)
        print(json.dumps(answer))
        sys.exit(0 if answer.get('ok') else 1)


if __name__ == '__main__':
    main(sys.argv[1:])
