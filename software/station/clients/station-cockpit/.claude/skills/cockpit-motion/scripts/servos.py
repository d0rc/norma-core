#!/usr/bin/env python3
"""A site's servos as a table, read before every move and after every stop: who holds, how warm, how loaded, and
whether the console would take a move at all.

    servos.py [ROBOT_LABEL ...] [--profile P] [--site ID|LABEL] [--samples 3] [--every 0.4] [--turns]

With no label every bus of the site is shown; with labels ("lamp", "follower") only those robots' buses.
--turns adds, for each joint, which way more ticks move it on the bench, in the console's words.
--samples N reads N times and prints the middle reading of each number, naming any single reading that stood far from
it: these servos now and then answer one frame with a wrong temperature or position, and a plan must not be made (or
abandoned) on one reading.

It only reads. Nothing here arms, moves or releases anything.
"""
import os, statistics, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'cockpit-agent', 'scripts'))
from cockpit import Console, flags

# What the console refuses a move for (its guide, "Moving servos"); shown here so a refusal is no surprise.
TOO_HOT_C, TOO_OLD_MS, MARGIN = 55, 1500, 8
# What a careful plan stops at, well inside the console's own limits.
WARM_C = 45


def read(console, site=None):
    """One site's servos.list entry: the named site (id or label), the console's own, or the first."""
    sites = console.full('servos.list', wide=True)['sites']
    name = site or console.site
    wanted = console.site_id(name) if name else None
    found = [s for s in sites if wanted in (None, s['id'])]
    if not found:
        raise SystemExit(f"no site {name!r}: there are {[s['id'] for s in sites]}")
    return found[0]


def one_site(console, site=None):
    """The site a move goes to. With several sites attached it must be named: labels repeat from bench to bench, and
    "the first site" is not a choice to make for a real arm."""
    name = site or console.site
    if name:
        return console.site_id(name)
    sites = console.full('servos.list', wide=True)['sites']
    if len(sites) > 1:
        raise SystemExit(f"several sites are attached ({', '.join(s['id'] for s in sites)}): say which with --site (or \"site\" in the file)")
    if not sites:
        raise SystemExit('no site is attached')
    return sites[0]['id']


def number(value, form='{:.0f}', none='-'):
    """A reading as text: a stopped or reconnecting bus answers null for what it has not read."""
    return none if value is None else form.format(value)


def bus_of(site, serial):
    found = [b for b in site['buses'] if b['serial'] == serial]
    if not found:
        raise SystemExit(f"no bus {serial} on {site['id']}: there are {[b['serial'] for b in site['buses']]}")
    return found[0]


def motor_of(key, bus):
    """A motor's id from what a file or a command line calls it: its id, or its joint's name as the console has it
    ('shoulder'), exactly or in any case."""
    key = str(key)
    if key.lstrip('-').isdigit():
        return int(key)
    for same in (lambda a, b: a == b, lambda a, b: a.lower() == b.lower()):
        found = [m['id'] for m in bus['motors'] if m.get('name') and same(m['name'], key)]
        if len(found) == 1:
            return found[0]
    raise SystemExit(f"no joint {key!r} on {bus.get('label') or bus['serial']}: it has "
                     + ', '.join(f"{m['id']} {m.get('name') or '(no name)'}" for m in bus['motors']))


def posed(result, bus):
    """A servos.pose answer by motor id. The console names each joint by its name where the bench has a description
    for it and by its motor's id where it has not; a script keeps to ids. {'from', 'asked', 'settled'} are id to ticks,
    'peak' the highest current any joint reported and 'hot' the warmest servo, both in the console's units."""
    ids = {str(m.get('name') or m['id']): m['id'] for m in bus['motors']}
    by_id = lambda said: {ids.get(name, name): value for name, value in (said or {}).items()}
    return {'from': by_id(result.get('from')), 'asked': by_id(result.get('asked')), 'settled': by_id(result.get('settled')),
            'peak': max((result.get('peakCurrentMa') or {}).values(), default=0), 'hot': result.get('hottestC') or 0,
            'others': result.get('otherMoved') or [], 'took': (result.get('tookMs') or 0) / 1000, 'nudges': result.get('nudges', 0)}


def cannot_move(site, motor):
    """Why the console would refuse to move this motor now; an empty list where it would not."""
    why = []
    if site['motion'] != 'allowed':
        why.append('Motion is off for the site (a person turns it on)')
    if site['station'] != 'connected':
        why.append(f"station {site['station']}")
    if not motor['range'].get('calibrated'):
        why.append('range not calibrated')
    elif motor['position'] is None:
        why.append('no position read')
    elif not motor['range']['min'] <= motor['position'] <= motor['range']['max']:
        why.append('outside its range: walk it in with servos.move')
    if motor['status']:
        why.append(f"status {motor['status']}")
    if motor['error']:
        why.append(f"error {motor['error']}")
    if motor['voltageV'] is not None and motor['voltageFloorV'] is not None and motor['voltageV'] < motor['voltageFloorV']:
        why.append(f"{motor['voltageV']} V under its floor of {motor['voltageFloorV']} V")
    if motor['temperatureC'] is not None and motor['temperatureC'] > TOO_HOT_C:
        why.append(f"{motor['temperatureC']} C")
    if motor['ageMs'] is not None and motor['ageMs'] > TOO_OLD_MS:
        why.append(f"reading {motor['ageMs']:.0f} ms old")
    return why


def joint_of(motor):
    """A motor's joint as the console names it ('shoulder'); its number where the bench has no description for it."""
    return str(motor.get('name') or motor.get('joint') or '-')


def degrees_of(motor):
    """Where the joint stands in degrees by the robot's description; '-' where the console has no angle for it."""
    angle = (motor.get('byDescription') or {}).get('angleDeg')
    return '-' if angle is None else f'{angle:.1f}'


def table(console, labels=(), site=None, samples=1, every=0.4, turns=False):
    readings = []
    for index in range(max(1, samples)):
        if index:
            time.sleep(every)
        readings.append(read(console, site))
    now = readings[-1]
    age = now['readings'].get('ageMs')
    print(f"site {now['id']}: motion {now['motion']}; station {now['station']}; readings {'fresh' if now['readings'].get('fresh') else 'STALE'}, "
          + ('no reading yet' if age is None else f'{age:.0f} ms old')
          + (f'; {len(readings)} readings, the middle one shown' if len(readings) > 1 else ''))
    wanted = None
    if labels:
        wanted = {console.bus(label, now['id']) for label in labels}
    for bus in now['buses']:
        if wanted is not None and bus['serial'] not in wanted:
            continue
        print(f"\n{bus.get('label') or 'no robot'}: bus {bus['serial']} on {bus['port']}, {bus['voltageV']} V")
        width = max([5] + [len(joint_of(m)) for m in bus['motors']])
        print(f"  id  {'joint':<{width}}  position  deg     goal   range         torque  cur   C    V     status")
        for motor in bus['motors']:
            series = {}
            for reading in readings:
                same = next((m for b in reading['buses'] if b['serial'] == bus['serial'] for m in b['motors'] if m['id'] == motor['id']), None)
                for field in ('position', 'temperatureC', 'currentMa'):
                    if same is not None and same[field] is not None:
                        series.setdefault(field, []).append(same[field])
            middle = {field: statistics.median(values) for field, values in series.items()}
            odd = []
            for field, far in (('temperatureC', 6), ('position', 40)):
                for value in series.get(field, []):
                    if len(readings) > 2 and abs(value - middle[field]) >= far:
                        odd.append(f'one reading said {field} {value}')
            limits = motor['range']
            span = f"{limits['min']}..{limits['max']}" if limits.get('calibrated') else 'uncalibrated'
            warm = motor['temperatureC'] is not None and middle.get('temperatureC', motor['temperatureC']) >= WARM_C
            notes = cannot_move(now, motor)[1 if now['motion'] != 'allowed' else 0:] + odd + (['warm: let it cool before a long chain'] if warm else [])
            near = limits.get('calibrated') and motor['position'] is not None and min(motor['position'] - limits['min'], limits['max'] - motor['position']) < 64 + MARGIN
            if near:
                notes.append('within one step of an end of its range')
            torque = {True: 'HOLDS ', False: 'free  '}.get(motor['torque'], '?     ')
            print(f"  {motor['id']:<3} {joint_of(motor):<{width}}  {number(middle.get('position', motor['position'])):<9} {degrees_of(motor):<7} {number(motor['goal']):<6} {span:<13} "
                  f"{torque}  {number(middle.get('currentMa')):<5} {number(middle.get('temperatureC')):<4} {number(motor['voltageV'], '{}'):<5} {motor['status']}"
                  + (('   ! ' + '; '.join(notes)) if notes else ''))
        if turns:
            for motor in bus['motors']:
                print(f"  {joint_of(motor)}: {motor.get('turns') or 'the console has not drawn this robot, and says no direction'}")
        holding = [joint_of(m) for m in bus['motors'] if m['torque']]
        if holding:
            print(f'  holding: {holding}. They stay so until servos.release; a held joint that leans falls when it is let go.')
    if now['motion'] != 'allowed':
        print('\nMotion is off: every move is refused until a person turns it on in the Motion panel. Reading and planning still work.')
    return now


def main(argv):
    if '-h' in argv or '--help' in argv:
        raise SystemExit(__doc__)
    labels, said = flags(argv, valued=('--profile', '--site', '--samples', '--every'), switches=('--turns',))
    console = Console(said.get('--profile'), said.get('--site'), caller='servos.py')
    table(console, labels, said.get('--site'), int(said.get('--samples', 1)), float(said.get('--every', 0.4)), bool(said.get('--turns')))


if __name__ == '__main__':
    main(sys.argv[1:])
