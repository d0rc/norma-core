#!/usr/bin/env python3
"""Walks some joints of one robot to given ticks in straight small steps, a few poses a call, reading between calls.
For coming home after a plan was abandoned and for recovering a joint that fell (references/recovery.md); a gesture
that should look good is gesture.py's work.

    walk_to.py ROBOT_LABEL (TARGETS | --start MARKS.json) [--profile P] [--site ID|LABEL] [--go]
               [--per-call 3] [--calls 6] [--speed 60] [--acceleration 6] [--torque 300]
               [--stop-current 40] [--hot 45] [--short 8] [--close 6]

TARGETS is JSON, joint to ticks: '{"shoulder": <ticks>, "elbow": <ticks>}', a joint by the name the console gives it
(servos.py prints them) or by its motor's id. --start takes them from a gesture.py --marks file
instead: the start pose of the plan that stopped, every joint it named. Without --go it prints the first call it would
make and sends nothing. With --go it needs Motion allowed by a person.
With several sites attached, --site must name one.

It stops, leaving the joints holding where they got to, at the first refusal; at a peak current of --stop-current or
more (the console's units; what a robot draws differs from robot to robot, so set it from servos.py's reading of this
robot holding still, a few times that); at --hot C or more (the console itself refuses above 55); when a joint nobody
drove moved; when a joint settled more than --short ticks from the call's last pose (a joint lifting an arm from a
bad angle may land 15 short and still gain: raise it knowingly there); and when a call brought no joint
closer to its target. It never releases (release.py does that, motor by motor). Exit 0 there, 1 stopped, 2 not
there when --calls ran out.

Name every joint that has to hold while the others travel: a joint that no call has armed is free, and a loaded arm
whose shoulder holds and whose elbow is free folds at the elbow.
"""
import json, math, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'cockpit-agent', 'scripts'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cockpit import Console, flags
import servos

STEP = 56  # under the console's 64, with room for a loaded joint sagging between the reading and the move


def main(argv):
    rest, said = flags(argv, valued=('--profile', '--site', '--per-call', '--calls', '--speed', '--acceleration', '--torque',
                                     '--stop-current', '--hot', '--short', '--close', '--start'), switches=('--go',))
    if len(rest) != (1 if said.get('--start') else 2):
        raise SystemExit(__doc__)
    console = Console(said.get('--profile'), caller='walk_to.py')
    kept = json.load(open(said['--start'])) if said.get('--start') else None
    site_id = servos.one_site(console, said.get('--site') or (kept or {}).get('site'))
    per_call, close = int(said.get('--per-call', 3)), int(said.get('--close', 6))
    stop_current, hot, short_by = float(said.get('--stop-current', 40)), float(said.get('--hot', 45)), int(said.get('--short', 8))
    bus = console.bus(rest[0], site_id)
    wired = servos.bus_of(servos.read(console, site_id), bus)
    asked = kept['start'] if kept else json.loads(rest[1])
    target = {servos.motor_of(i, wired): int(v) for i, v in asked.items()}
    name = {m['id']: servos.joint_of(m) for m in wired['motors']}
    stopped, there, before = None, False, None
    calls = int(said.get('--calls', 6))
    for call in range(calls):
        site = servos.read(console, site_id)
        motors = {m['id']: m for m in servos.bus_of(site, bus)['motors']}
        unknown = sorted(set(target) - set(motors))
        if unknown:
            raise SystemExit(f'{rest[0]} has no motor {unknown}: it has {sorted(motors)}')
        if any(motors[i]['position'] is None for i in target):
            raise SystemExit('a joint has no reading: the bus is stopped or reconnecting; read servos.py until it has one')
        for i in target:
            limits = motors[i]['range']
            if not limits.get('calibrated') or not limits['min'] + 8 <= target[i] <= limits['max'] - 8:
                raise SystemExit(f'joint {i}: {target[i]} is not inside its calibrated range {limits} with the console\'s 8-tick margin')
        at = {i: motors[i]['position'] for i in target}
        far = max(abs(target[i] - at[i]) for i in target)
        print(f'call {call + 1}: at {{{", ".join(f"{name[i]}: {at[i]}" for i in at)}}}, farthest {far} ticks from the target; motion {site["motion"]}')
        if far <= close:
            there = True
            print('there')
            break
        if before is not None and all(abs(target[i] - at[i]) >= abs(target[i] - before[i]) - 2 for i in target if abs(target[i] - before[i]) > close):
            stopped = 'the last call brought no joint closer: something holds it back. Leave it holding and ask the person at the bench to look'
            print('  STOPPED, holding here:', stopped)
            break
        before = at
        count = math.ceil(far / STEP)
        poses = [{i: round(at[i] + (target[i] - at[i]) * k / count) for i in target} for k in range(1, count + 1)][:per_call]
        print('  poses', poses)
        if not said.get('--go'):
            print('planned only: nothing was sent to any servo (--go runs it)')
            return
        if site['motion'] != 'allowed':
            raise SystemExit('Motion is off: a person turns it on in the Motion panel, nothing here does')
        params = {'bus': bus, 'poses': [{str(i): v for i, v in pose.items()} for pose in poses],
                  'speed': int(said.get('--speed', 60)), 'acceleration': int(said.get('--acceleration', 6)), 'torque': int(said.get('--torque', 300))}
        answer = console.call('servos.pose', params, site_id)
        if not answer.get('ok'):
            stopped = (answer.get('error') or {}).get('message')
            print('  STOPPED:', stopped)
            break
        result = answer['result']
        print('  ' + result.get('words', '').split('\n')[0])
        went = servos.posed(result, wired)
        peak, warm = went['peak'], went['hot']
        short = {name[i]: went['settled'][i] - poses[-1][i] for i in target if abs(went['settled'][i] - poses[-1][i]) > short_by}
        print(f'  peak current {peak}, {warm} C' + (f', short of the last pose by {short}' if short else ''))
        if peak >= stop_current or warm >= hot or went['others'] or short:
            stopped = f'outside the plan: peak current {peak} (stop {stop_current:g}), {warm} C (stop {hot:g}), others moved {went["others"]}, short {short or "none"}'
            print('  STOPPED, holding here:', stopped)
            break
        time.sleep(1)
    site = servos.read(console, site_id)
    print('now', {servos.joint_of(m): (m['position'], {True: 'HOLDS', False: 'free'}.get(m['torque'], '?')) for m in servos.bus_of(site, bus)['motors']})
    if stopped:
        sys.exit(1)
    if not there:
        print(f'NOT THERE after {calls} calls: read servos.py, then walk on or ask the person at the bench')
        sys.exit(2)


if __name__ == '__main__':
    main(sys.argv[1:])
