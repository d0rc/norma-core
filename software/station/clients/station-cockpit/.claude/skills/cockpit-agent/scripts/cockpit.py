#!/usr/bin/env python3
"""Calls a running NormaCore Cockpit's agent link from a script, with the helpers every script ended up writing:
finding a robot or a camera by its label, waiting for the link and for a site's history, the console's own picture of
its window, and the small builders for viewpoints, orbits and weighted components.

As a library:
    sys.path.insert(0, '<this folder>')
    from cockpit import Console, at, orbit, weighted
    c = Console(profile='/path/to/profile', site='bench-a-lan')
    lamp = c.robot('lamp')['key']                        # by label, never a key written down
    c.ask('views.camera', {'camera': 'main', 'orbit': orbit([at(20, 15, 0.8, target={'robot': lamp})], travel=4)})

As a command (the answer on one line of JSON; exit 1 when the console refused):
    cockpit.py [--profile DIR] [--site ID|LABEL] METHOD [JSON]
    cockpit.py [--profile DIR] keys                      every site: its robots, cameras, lanes, views, defined kinds
    cockpit.py [--profile DIR] wait [--sampled] [--timeout S]
    cockpit.py [--profile DIR] shot FILE [--scale 0.5] [--format jpeg|png] [--no-settle]   format from FILE's extension
    cockpit.py [--profile DIR] blank                     exit 3 when the canvas draws nothing (shot says so too)

The profile is where the console keeps agent.json (the link's address and token): --profile, or COCKPIT_USER_DATA, or
the app's own folder. Nothing here writes the token anywhere.
"""
import base64, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path

# The console waits 15 s for a method's answer, 30 s for servos.move and 150 s for servos.pose; a caller waits a little longer.
ANSWER_S = {'servos.move': 35, 'servos.pose': 160, 'console.settle': 35}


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
    """One viewpoint of an orbit. `target` is {'robot': key} or {'at': {'x', 'y', 'z'}}; the bench's middle where none is said.
    The three after the numbers go by name only: a label passed in the target's place is taken as a robot's key, and
    the console accepts a key that names no robot without a word (the view then looks at the bench's middle)."""
    point = {'azimuth': azimuth, 'elevation': elevation, 'distance': distance}
    for key, value in (('target', target), ('name', name), ('lens', lens)):
        if value is not None:
            point[key] = value
    return point


def orbit(points, travel, dwell=0.05, loop=False, repeat='once'):
    """An orbit the camera walks once and rests at the end of. With several points the dwell is never 0: the console
    takes dwell 0 to mean "hold the first point for good" (see references/known-issues.md). The walk's clock starts
    at once, together with the glide from the present view, so make the first point the view the camera has now."""
    return {'points': points, 'dwell': dwell if len(points) > 1 else 0, 'travel': travel, 'loop': loop, 'repeat': repeat}


def weighted(component, weight, **more):
    """A component of a layout tree with its weight in a row or column (and anything else: min, site, options)."""
    return {**component, 'weight': weight, **more}


def picture_blank(path):
    """Whether a picture of the console shows a canvas that draws nothing: everything under the top bar dark. That is
    what a known bug looks like (a 3D view brought back after a minute out of the layout: references/known-issues.md),
    and the console itself reports nothing wrong then. None where Pillow is not there to look with."""
    try:
        from PIL import Image
    except ImportError:
        return None
    picture = Image.open(path).convert('L')
    area = picture.crop((0, int(picture.height * 0.1), picture.width, picture.height))
    lit = sum(1 for value in area.getdata() if value > 70)
    return lit < 0.005 * area.width * area.height  # a drawn console measured 0.08 and more, a blank one 0


class Console:
    def __init__(self, profile=None, site=None):
        """`site` is a site's id or its label; calls go to it unless they name another. None: the console's first site."""
        self.profile = Path(profile or os.environ.get('COCKPIT_USER_DATA') or default_profile())
        self.site = site
        self._ids = {}

    def link(self):
        """The link's address and token. Read on every call: a console started again writes the file again."""
        file = self.profile / 'agent.json'
        if not file.exists():
            raise SystemExit(f'no agent link at {file}: the console has to be running on this profile (launch.sh starts it)')
        return json.load(open(file))

    def call(self, method, params=None, site=None, timeout=None):
        """One method. The answer as the console gave it: {'ok': True, 'result': ...} or {'ok': False, 'error': {...}}."""
        body = {'method': method, 'params': params}
        if site or self.site:
            body['site'] = self.site_id(site or self.site)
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
        request = urllib.request.Request(link['url'] + '/rpc', data=json.dumps(body).encode(),
                                         headers={'authorization': f"Bearer {link['token']}", 'content-type': 'application/json'})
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

    def ask(self, method, params=None, site=None, timeout=None):
        """One method's result, or Refused with the console's own words."""
        answer = self.call(method, params, site, timeout)
        if not answer.get('ok'):
            raise Refused(method, answer.get('error'))
        return answer.get('result')

    def keep_trying(self, method, params=None, site=None, within=10.0, every=0.05):
        """A call that needs something the console is still taking in (a site just added): asked again until it is taken."""
        until = time.time() + within
        while True:
            answer = self.call(method, params, site)
            if answer.get('ok') or time.time() >= until:
                return answer
            time.sleep(every)

    # What is there, by the names a person uses.

    def sites(self):
        return self.ask('console.describe')['sites']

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
        """A robot of a site by its label ('lamp', 'SO-101 follower'): its key is robot['key'], its bus robot['key'][4:]."""
        return self._one(self.site_of(site)['robots'], label, 'robot')

    def camera(self, label, site=None):
        return self._one(self.site_of(site)['cameras'], label, 'camera')

    def bus(self, robot_label, site=None):
        """The adapter serial servos.move and servos.pose take for a robot's bus."""
        return self.robot(robot_label, site)['key'][4:].split('|')[0]

    # Waiting.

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
        history", signals.history is refused and a seek waits behind the sampling. Seconds it took, or None."""
        began = time.time()
        while time.time() - began < timeout:
            answer = self.call('console.describe', timeout=10)
            if answer.get('ok'):
                asked = [s for s in answer['result']['sites'] if sites is None or s['id'] in sites]
                if not asked:
                    raise SystemExit('there is no site to wait for: a new profile has none (sites.add, with an address from the person who runs the station)')
                if all(s['recording']['extentKnown'] and not s['recording']['shapeSampling'] for s in asked):
                    return round(time.time() - began, 1)
            time.sleep(1.0)
        return None

    def settle(self, timeout=5):
        """Until the screen shows every change made before this (a camera walking its orbit is not waited for)."""
        return self.call('console.settle', {'timeout': timeout})

    # The console's own picture of its window, through its MCP server as any client gets it.

    def screenshot(self, path, scale=0.5, format='jpeg', settle=True):
        """Writes the picture to `path` (make it absolute) and returns what the console said of it. Each picture waits up
        to 3 s for the screen to settle unless settle is False, so this is for looking, not for filming."""
        link = self.link()
        mcp = link['mcp']

        def post(message, protocol=None):
            headers = {'authorization': mcp['headers']['Authorization'], 'content-type': 'application/json', 'accept': 'application/json, text/event-stream'}
            if protocol:
                headers['mcp-protocol-version'] = protocol
            request = urllib.request.Request(mcp['url'], data=json.dumps(message).encode(), headers=headers)
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)

        hello = post({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                      'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'cockpit.py', 'version': '0'}}})
        arguments = {'scale': scale, 'format': format}
        if not settle:
            arguments['settle'] = False
        answer = post({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'screenshot', 'arguments': arguments}}, hello['result']['protocolVersion'])
        result = answer.get('result') or {}
        image = next((part for part in result.get('content', []) if part.get('type') == 'image'), None)
        if answer.get('error') or result.get('isError') or image is None:
            said = (answer.get('error') or {}).get('message') or '; '.join(part.get('text', '') for part in result.get('content', []))
            raise Refused('screenshot', {'message': said or 'no picture was answered'})
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(base64.b64decode(image['data']))
        return next((part.get('text', '') for part in result['content'] if part.get('type') == 'text'), '')


    def blank(self):
        """Whether the canvas draws nothing right now (picture_blank of a small picture taken at once)."""
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            self.screenshot(os.path.join(folder, 'look.jpg'), 0.25, 'jpeg', settle=False)
            return picture_blank(os.path.join(folder, 'look.jpg'))


def _keys(console):
    """Every site at a glance: what a script needs before it can name anything."""
    described = console.ask('console.describe')
    servos = {s['id']: s for s in (console.call('servos.list').get('result') or {}).get('sites', [])}
    views = {s['site']: s for s in (console.call('views.list').get('result') or {}).get('sites', [])}
    kinds = [k['kind'] for k in (console.call('library.list').get('result') or {}).get('kinds', []) if k.get('defined')]
    print(f"window {described['window']['w']}x{described['window']['h']}; kinds defined on the way: {', '.join(kinds) or 'none'}")
    for site in described['sites']:
        moving = servos.get(site['id'], {})
        recording = site['recording']
        print(f"\nsite {site['id']} ({site['label']}): motion {moving.get('motion', '?')}; station {moving.get('station', '?')}; "
              f"{'live' if recording['follow'] else 'paused'}; history {'sampled' if recording['extentKnown'] and not recording['shapeSampling'] else 'still sampling'}")
        buses = {b['serial']: b for b in moving.get('buses', [])}
        for robot in site['robots']:
            serial = robot['key'][4:].split('|')[0]
            bus = buses.get(serial, {})
            holding = [m['id'] for m in bus.get('motors', []) if m.get('torque')]
            print(f"  robot  {robot['label']:<22} {robot['key']:<34} {robot['model']}/{robot['role']}"
                  f"  {len(bus.get('motors', []))} motors, {bus.get('voltageV', '?')} V" + (f", holding {holding}" if holding else ''))
        for camera in site['cameras']:
            print(f"  camera {camera['label']:<22} {camera['key']}  ({camera['stream']}, {camera['state']})")
        seen = views.get(site['id'], {})
        if seen:
            print('  views  ' + ', '.join(f"{v['view']} through {v['camera']}" for v in seen.get('views', [])) + '; cameras ' + ', '.join(c['name'] for c in seen.get('cameras', [])))
        print(f"  lanes  {len(site.get('lanes', []))}: " + ', '.join(lane['label'] for lane in site.get('lanes', [])))
        for note in site.get('notes', []):
            print(f"  note   {note['text']}")


def main(argv):
    rest, said = flags(argv, valued=('--profile', '--site', '--timeout', '--scale', '--format'), switches=('--sampled', '--no-settle'))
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
            raise SystemExit('shot FILE [--scale 0.5] [--format jpeg|png, by default from FILE] [--no-settle]')
        try:
            fmt = said.get('--format') or ('png' if rest[1].lower().endswith('.png') else 'jpeg')
            print(console.screenshot(os.path.abspath(rest[1]), float(said.get('--scale', 0.5)), fmt, '--no-settle' not in said), os.path.abspath(rest[1]))
        except Refused as refused:
            raise SystemExit(str(refused))
        if picture_blank(os.path.abspath(rest[1])):
            print('THE CANVAS IS BLANK: nothing is drawn under the top bar. See references/known-issues.md, "3D views".')
            sys.exit(3)
    elif what == 'blank':
        blank = console.blank()
        print({True: 'blank: nothing is drawn under the top bar', False: 'drawn', None: 'cannot tell: Pillow is not installed'}[blank])
        sys.exit(3 if blank else 0)
    else:
        answer = console.call(what, json.loads(rest[1]) if len(rest) > 1 else None)
        print(json.dumps(answer))
        sys.exit(0 if answer.get('ok') else 1)


if __name__ == '__main__':
    main(sys.argv[1:])
