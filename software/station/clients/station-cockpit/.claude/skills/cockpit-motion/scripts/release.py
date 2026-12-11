#!/usr/bin/env python3
"""Lets go of named joints of one robot, one at a time, and reads them a second later.

    release.py ROBOT_LABEL JOINT [JOINT ...] --rests [--start MARKS.json] [--profile P] [--site ID|LABEL]

A JOINT is the name the console gives it ('wrist'; servos.py prints them) or its motor's id.

A released joint goes where gravity takes it. So this asks for --rests, your word that you have looked and the
joints stand in a pose the robot rests in by itself (in practice: the pose it stood in, torque off, before you
started). With --start (a gesture.py --marks file) it also checks that each named joint stands within 12 ticks of
its start pose there, and refuses otherwise. It never releases a whole bus, and never after a stop that left an arm
leaning: bring it home first (walk_to.py), then release.

Each motor is asked once, and once more if its own entry in the answer still says it holds (a torque-off write is now
and then not taken while the answer says ok). Exit 0 when every named motor reads free, 2 when one still holds.
"""
import json, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'cockpit-agent', 'scripts'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cockpit import Console, flags
import gesture, servos

NEAR_START = 12


def main(argv):
    rest, said = flags(argv, valued=('--profile', '--site', '--start'), switches=('--rests',))
    if len(rest) < 2:
        raise SystemExit(__doc__)
    if not said.get('--rests'):
        raise SystemExit('--rests is your word that the joints stand in a pose the robot rests in by itself; look first (servos.py, a camera)')
    console = Console(said.get('--profile'), caller='release.py')
    site_id = servos.one_site(console, said.get('--site'))
    bus = console.bus(rest[0], site_id)
    site = servos.read(console, site_id)
    wired = servos.bus_of(site, bus)
    motors = [servos.motor_of(m, wired) for m in rest[1:]]
    now = {m['id']: m for m in wired['motors']}
    name = {m['id']: servos.joint_of(m) for m in wired['motors']}
    unknown = sorted(set(motors) - set(now))
    if unknown:
        raise SystemExit(f'{rest[0]} has no motor {unknown}: it has {sorted(now)}')
    if site['motion'] != 'allowed':
        raise SystemExit('Motion is off: a release is refused too until a person turns it on. The joints keep holding meanwhile.')
    if said.get('--start'):
        start = {int(i): v for i, v in json.load(open(said['--start']))['start'].items()}
        away = {i: (now[i]['position'], start[i]) for i in motors if i in start and (now[i]['position'] is None or abs(now[i]['position'] - start[i]) > NEAR_START)}
        missing = [i for i in motors if i not in start]
        if away or missing:
            raise SystemExit(f'not at the start pose: {away or ""} {"no start for " + str(missing) if missing else ""}. Walk home first (walk_to.py).')
    print('before: ' + ', '.join(f"{name[i]} (motor {i}) at {now[i]['position']} {'HOLDS' if now[i]['torque'] else 'free'}" for i in motors))
    holding = gesture.release(console, bus, motors, print, site_id)
    after = {m['id']: m for m in servos.bus_of(servos.read(console, site_id), bus)['motors']}
    print('a second later: ' + ', '.join(f"{name[i]} (motor {i}) at {after[i]['position']} {'HOLDS' if after[i]['torque'] else 'free'}"
                                         + (f" (moved {after[i]['position'] - now[i]['position']:+d})" if None not in (after[i]['position'], now[i]['position']) else '')
                                         for i in motors))
    if holding:
        print(f'STILL HOLDING {holding}: ask once more for that motor alone; if it still holds, leave it and tell the person')
        sys.exit(2)


if __name__ == '__main__':
    main(sys.argv[1:])
