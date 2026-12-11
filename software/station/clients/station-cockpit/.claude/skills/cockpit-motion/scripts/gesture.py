#!/usr/bin/env python3
"""Plans a robot's gestures as chains of small eased poses, prints the plan, and, only with --go and only where a
person has allowed Motion, runs it through servos.pose, stopping at the first thing outside the plan.

    gesture.py FILE [--profile P] [--site ID|LABEL] [--scale 0.5] [--go] [--release] [--marks OUT.json]

Without --go nothing is sent to any servo: the plan is printed and checked against each joint's calibrated range.
--scale (more than 0, at most 1) makes every gesture that fraction of its size: rehearse at 0.3 to 0.5 first.
--release lets the joints go afterwards, and only when that is safe by the rule below. Use it on the rehearsal too:
a rehearsal that leaves its joints holding makes the next run's start pose "held", which the rule refuses to release.
--marks writes the start pose there before the first call, and every mark as it is made: recovery needs the start pose.
With several sites attached, the site must be named (--site, or "site" in FILE): labels repeat from bench to bench.

FILE is JSON:

    {"robot": "Lamp",                        the label the console shows; its bus is found from it
     "site": "bench-a-lan",                  optional: the site's id or label (--site wins)
     "speed": 36, "acceleration": 5,         servos.pose's (10..150 steps a second, 1..20); "torque": 50..400 is optional
     "hold": ["head_roll"],                  joints kept where they stand all through (armed, so they cannot sag)
     "gestures": [
       {"name": "looks left",  "degrees": {"base_yaw": 18, "wrist": 6}},
       {"name": "nods",        "ticks":   {"wrist": 34}},
       {"name": "comes home",  "degrees": {"base_yaw": 0, "wrist": 0}}],
     "calls": [[0, 1], [2]],                 optional: which gestures go in one servos.pose call (12 poses at most)
     "stop": {"off": 8, "current": 40, "temperature": 45}}         what counts as outside the plan; see "current" below

A joint is named as the console names it (servos.py prints the names), or by its motor's id ("1"); "names" may give
names of your own to ids for the printout, where the bench has no description of the robot.

Every number of a gesture is an offset from the START pose: where the joints stood when the plan was made. A joint
a gesture leaves out stays where the last gesture left it, so "comes home" names every joint that moved with 0.
An offset is in the servo's own turn (4096 ticks are 360 degrees) and positive toward more ticks. Which way that is
on the bench, servos.py --turns says in the console's words; where its line reads "more ticks (fewer degrees)", the
robot's description counts that joint the other way, and an offset here still goes with the ticks.

The release rule. A joint is let go only if the run ended without a stop, the plan ended in the start pose, and the
joint was free when the plan was made. A pose the robot rested in with torque off is a pose it can be left in; any
other pose may fall under gravity the moment torque goes. After a stop nothing is released: the joints stay holding
where they are, and you read servos.py and decide (references/recovery.md).

The current stop. Its units are the console's (it says mA; by reading they are the servo's raw counts) and what a
robot draws depends on the robot: a lamp's takes peaked at 0 to 6. With no "current" in FILE, a run at --scale 0.5 or
less stops at 40, and a larger run is refused: rehearse first, then write the value the rehearsal suggests into FILE.

As a library: plan(console, spec, scale) -> Plan; run(console, plan, mark) -> why it stopped or None;
release(console, bus, motors, mark) -> the motors still holding (motors must be named: never the whole bus).
"""
import json, math, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'cockpit-agent', 'scripts'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cockpit import Console, flags
import servos

TICKS_PER_DEGREE = 4096 / 360
STEP = 60       # ticks a pose, under the console's 64: a servo that sags a few ticks between poses stays inside the bound
MARGIN = 8      # the console's margin inside the calibrated range
POSES = 12      # the console's most poses a call
# What counts as outside the plan. 'current' is in the console's units and has no safe default for every robot: a
# rehearsal (scale 0.5 or less) runs with REHEARSAL_CURRENT, and a full-size run needs the value written in the file.
STOP = {'off': 8, 'temperature': 45}
REHEARSAL_CURRENT, REHEARSAL_SCALE = 40, 0.5


class Plan:
    def __init__(self):
        self.site = self.robot = self.bus = None
        self.names, self.start, self.free = {}, {}, {}
        self.gestures, self.calls, self.notes = [], [], []
        self.speed, self.acceleration, self.torque = 80, 6, None
        self.stop, self.scale, self.pause = dict(STOP), 1.0, 0.3
        self.ends_at_start = False
        self.peak = 0  # the highest current any call reported, in the console's units

    def name(self, motor):
        return self.names.get(motor, f'joint {motor}')


def load(path):
    return json.load(open(path))


def chain(frm, to, lo, hi):
    """Eased poses from one pose to another: slow at both ends, every joint within STEP ticks of the pose before."""
    far = max(abs(to[i] - frm[i]) for i in to)
    # An eased path is steepest half way, where it goes pi/2 times as fast as a straight one.
    count = max(1, math.ceil(far * math.pi / 2 / STEP))
    poses, before = [], dict(frm)
    for k in range(1, count + 1):
        share = (1 - math.cos(math.pi * k / count)) / 2
        pose = {i: round(frm[i] + (to[i] - frm[i]) * share) for i in to}
        for i in pose:
            if abs(pose[i] - before[i]) > STEP or not lo[i] <= pose[i] <= hi[i]:
                raise SystemExit(f'the plan itself is wrong: joint {i} asked {before[i]} -> {pose[i]} inside {lo[i]}..{hi[i]}')
        poses.append(pose)
        before.update(pose)
    return poses


def plan(console, spec, scale=1.0, site=None):
    """Reads the robot's joints as they stand and lays every gesture out as poses. Sends nothing to any servo."""
    if not 0 < scale <= 1:
        raise SystemExit(f'--scale is more than 0 and at most 1 (a fraction of the gesture), not {scale}')
    made = Plan()
    site = servos.read(console, servos.one_site(console, site or spec.get('site')))
    made.site, made.robot, made.scale = site['id'], spec['robot'], scale
    made.bus = console.bus(spec['robot'], site['id'])
    bus = servos.bus_of(site, made.bus)
    motors = {m['id']: m for m in bus['motors']}
    motor = lambda key: servos.motor_of(key, bus)
    made.names = {**{m['id']: m['name'] for m in bus['motors'] if m.get('name')}, **{int(i): name for i, name in spec.get('names', {}).items()}}
    made.speed, made.acceleration, made.torque = spec.get('speed', 36), spec.get('acceleration', 5), spec.get('torque')
    made.stop.update(spec.get('stop', {}))
    if 'current' not in made.stop:
        if scale > REHEARSAL_SCALE:
            made.stop['current'] = None
            made.notes.append(f'no "stop": {{"current": …}} in the file: this plan will not run at a scale above {REHEARSAL_SCALE} until it has one. '
                              'Rehearse smaller first; the rehearsal prints the value to write.')
        else:
            made.stop['current'] = REHEARSAL_CURRENT
            made.notes.append(f'current stop {REHEARSAL_CURRENT} (the rehearsal default): write the value this run suggests into the file')
    hold = [motor(i) for i in spec.get('hold', [])]
    used = sorted({motor(i) for g in spec['gestures'] for i in {**g.get('degrees', {}), **g.get('ticks', {})}} | set(hold))
    for i in used:
        if i not in motors:
            raise SystemExit(f"{spec['robot']} has no motor {i}: it has {sorted(motors)}")
        if not motors[i]['range'].get('calibrated'):
            raise SystemExit(f'motor {i} has no calibrated range: the console will not move it')
    unread = [i for i in used if motors[i]['position'] is None or motors[i]['torque'] is None]
    if unread:
        raise SystemExit(f'no reading for motor {unread}: the bus is stopped or reconnecting; read servos.py until it has one')
    made.start = {i: motors[i]['position'] for i in used}
    made.free = {i: not motors[i]['torque'] for i in used}
    lo = {i: motors[i]['range']['min'] + MARGIN for i in used}
    hi = {i: motors[i]['range']['max'] - MARGIN for i in used}
    for i in used:
        if not lo[i] <= made.start[i] <= hi[i]:
            raise SystemExit(f'{made.name(i)} stands at {made.start[i]}, outside {lo[i]}..{hi[i]}: walk it in with servos.move first')

    at = dict(made.start)
    for gesture in spec['gestures']:
        to = dict(at)
        offsets = {motor(i): d * TICKS_PER_DEGREE for i, d in gesture.get('degrees', {}).items()}
        offsets.update({motor(i): t for i, t in gesture.get('ticks', {}).items()})
        for i, offset in offsets.items():
            asked = round(made.start[i] + offset * scale)
            to[i] = max(lo[i], min(hi[i], asked))
            if to[i] != asked:
                made.notes.append(f"{gesture['name']}: {made.name(i)} asked {asked}, kept at {to[i]} by its range {lo[i]}..{hi[i]}")
        moving = {i: to[i] for i in to if to[i] != at[i]}
        if not moving:
            made.notes.append(f"{gesture['name']}: nothing moves (at this scale), left out")
            made.gestures.append((gesture['name'], []))
            continue
        made.gestures.append((gesture['name'], chain({i: at[i] for i in moving}, moving, lo, hi)))
        at.update(to)
    made.ends_at_start = at == made.start

    groups = spec.get('calls')
    if groups is None:  # as many gestures to a call as fit: every call arms and settles, a pause the fewer calls avoid
        groups, count = [[]], 0
        for index, (_, poses) in enumerate(made.gestures):
            if groups[-1] and count + len(poses) > POSES:
                groups.append([])
                count = 0
            groups[-1].append(index)
            count += len(poses)
    if [g for group in groups for g in group] != list(range(len(made.gestures))):
        raise SystemExit('"calls" must name every gesture once, in order')
    for group in groups:
        poses = [dict(pose) for g in group for pose in made.gestures[g][1]]
        if not poses:
            continue
        if len(poses) > POSES:
            raise SystemExit(f"{' / '.join(made.gestures[g][0] for g in group)}: {len(poses)} poses in one call, the console takes {POSES}: "
                             'split the call, or make the gesture two smaller ones')
        if hold:  # named in the first pose of every call, so they are armed where they stand and stay
            poses[0] = {**{i: made.start[i] for i in hold}, **poses[0]}
        made.calls.append((' / '.join(made.gestures[g][0] for g in group if made.gestures[g][1]), poses))
    return made


def show(made):
    print(f"{made.robot} on {made.site}, bus {made.bus}; scale {made.scale}; speed {made.speed}, acceleration {made.acceleration}"
          + (f', torque {made.torque}' if made.torque else ''))
    print('  start: ' + ', '.join(f"{made.name(i)} {made.start[i]}{'' if made.free[i] else ' (HOLDING)'}" for i in made.start))
    was = dict(made.start)
    for name, poses in made.gestures:
        if not poses:
            continue
        steps = {i: max(abs(pose[i] - (poses[k - 1][i] if k else was[i])) for k, pose in enumerate(poses)) for i in poses[-1]}
        print(f'  {name}: {len(poses)} poses; ' + ', '.join(
            f"{made.name(i)} {was[i]}->{poses[-1][i]} ({(poses[-1][i] - made.start[i]) / TICKS_PER_DEGREE:+.1f} deg from start, largest step {steps[i]})" for i in poses[-1]))
        was.update(poses[-1])
    for name, poses in made.calls:
        print(f'  call: {name}: {len(poses)} poses')
    for note in made.notes:
        print(f'  note: {note}')
    print(f"  ends {'in the start pose' if made.ends_at_start else 'AWAY from the start pose: the joints will be left holding there'}")


def run(console, made, mark=print):
    """Runs the plan's calls in order. Why it stopped, or None where every call went as planned. Never releases."""
    if made.stop.get('current') is None:
        return 'no current stop: write "stop": {"current": …} into the file (a rehearsal at --scale 0.5 or less prints the value)'
    site = servos.read(console, made.site)
    if site['motion'] != 'allowed':
        return f'Motion is off for {made.site}: a person turns it on in the Motion panel, nothing here does'
    now = {m['id']: m['position'] for m in servos.bus_of(site, made.bus)['motors']}
    if any(now.get(i) is None for i in made.start):
        return 'a joint of the plan has no reading now: the bus is stopped or reconnecting'
    drift = {i: now[i] - made.start[i] for i in made.start if abs(now[i] - made.start[i]) > 4}
    if drift:
        return f'the joints moved since the plan was made ({drift}): plan again from where they stand'
    for name, poses in made.calls:
        mark(f'{name}: {len(poses)} poses')
        params = {'bus': made.bus, 'poses': [{str(i): v for i, v in pose.items()} for pose in poses], 'speed': made.speed, 'acceleration': made.acceleration}
        if made.torque:
            params['torque'] = made.torque
        answer = console.call('servos.pose', params, made.site)
        if not answer.get('ok'):
            reason = f"{name}: {(answer.get('error') or {}).get('message')}"
            mark('STOPPED ' + reason)
            return reason
        went = servos.posed(answer['result'], servos.bus_of(site, made.bus))
        # Against the call's last pose for each joint: what the console says it asked may be a nudge past it.
        last = {i: v for pose in poses for i, v in pose.items()}
        worst = max(abs(went['settled'][i] - last[i]) for i in last)
        peak, hot = went['peak'], went['hot']
        made.peak = max(made.peak, peak)
        mark(f"  {went['took']:.1f} s, off by at most {worst}, nudges {went['nudges']}, peak current {peak}, {hot} C, others moved {went['others']}: "
             + ', '.join(f"{made.name(i)} {went['from'][i]}->{went['settled'][i]}" for i in last))
        # A loaded joint is left a few ticks short by the servo's own control; more than that, a high current, a warm
        # servo or a joint nobody drove moving: the bench is not doing what the plan says. Stop while the joints hold.
        if worst > made.stop['off'] or peak >= made.stop['current'] or hot >= made.stop['temperature'] or went['others']:
            reason = f'{name}: outside the plan'
            mark('STOPPED ' + reason)
            return reason
        time.sleep(made.pause)
    return None


def _let_go(console, bus, motor, site):
    """One motor asked to let go: whether its own entry in the answer says it is free, and the console's words."""
    answer = console.call('servos.release', {'bus': bus, 'motor': motor}, site)
    if not answer.get('ok'):
        return False, 'REFUSED ' + str((answer.get('error') or {}).get('message'))
    entry = next((m for m in answer['result'].get('motors', []) if m.get('id') == motor), {})
    return entry.get('torque') is False, answer['result'].get('said', 'ok')


def release(console, bus, motors, mark=print, site=None):
    """Lets go of the named motors of a bus, each on its own, asks once more any that still holds (a torque-off write
    is now and then not taken, and the console still answers ok), then reads the bus again. The motors, of those
    asked, that the last reading shows still holding. There is no whole-bus form on purpose: a bus can carry joints
    someone else holds, or that lean."""
    if not motors:
        raise ValueError('name the motors to let go: a whole bus is never released from here')
    again = []
    for motor in motors:
        free, said = _let_go(console, bus, motor, site)
        mark(f'released motor {motor}: {said}')
        if not free:
            again.append(motor)
    for motor in again:
        free, said = _let_go(console, bus, motor, site)
        mark(f'  again, motor {motor}: {said}')
    time.sleep(1.0)  # the reading that says torque is off comes a frame later
    now = servos.bus_of(servos.read(console, site), bus)['motors']
    return [m['id'] for m in now if m['torque'] is not False and m['id'] in motors]


def may_release(made, stopped):
    """Why the joints may not be let go, or None where they may."""
    if stopped is not None:
        return 'the run stopped: the joints hold where they are until you have read them (references/recovery.md)'
    if not made.ends_at_start:
        return 'the plan does not end in the start pose, and only a pose the robot rested in is known to hold itself'
    held = [made.name(i) for i in made.start if not made.free[i]]
    if held:
        return f"{', '.join(held)} already held when the plan was made: the start pose is not known to rest by itself"
    return None


def main(argv):
    rest, said = flags(argv, valued=('--profile', '--site', '--scale', '--marks'), switches=('--go', '--release'))
    if len(rest) != 1:
        raise SystemExit(__doc__)
    console = Console(said.get('--profile'), caller='gesture.py')
    made = plan(console, load(rest[0]), float(said.get('--scale', 1.0)), said.get('--site'))
    show(made)
    if not said.get('--go'):
        print('planned only: nothing was sent to any servo (--go runs it)')
        return
    began, marks = time.time(), []

    def keep(stopped=None, holding=None):
        if said.get('--marks'):
            json.dump({'robot': made.robot, 'site': made.site, 'bus': made.bus, 'start': made.start, 'scale': made.scale,
                       'marks': marks, 'stopped': stopped, 'holding': holding}, open(said['--marks'], 'w'), indent=1)

    def mark(what):
        marks.append((round(time.time() - began, 2), what))
        print(f'{marks[-1][0]:7.2f}s  {what}', flush=True)
        keep()

    keep()  # the start pose is on disk before anything moves
    stopped = run(console, made, mark)
    if stopped and not marks:  # refused before the first call: nothing was armed, so there is nothing to let go either
        raise SystemExit('not run: ' + stopped)
    holding = None
    if said.get('--release'):
        why_not = may_release(made, stopped)
        if why_not:
            mark('not released: ' + why_not)
        else:
            time.sleep(1.5)
            holding = release(console, made.bus, sorted(made.start), mark, made.site)
            if holding:
                mark(f'STILL HOLDING {holding}: read servos.py and release them one by one (release.py)')
    elif stopped is None:
        mark('the joints are left holding where the plan ended')
    if made.peak == 0:
        mark(f"no current was reported above 0 on this run (stop set at {made.stop['current']}): this robot's readings may not show load; "
             'keep the stop low and watch the joints rather than trust it')
    elif made.peak * 4 < made.stop['current']:
        mark(f"highest current reported: {made.peak}; the stop at {made.stop['current']} is far above it and guards little. "
             f'Write "stop": {{"current": {max(made.peak * 3, made.peak + 10)}}} into the file for a guard that means something on this robot')
    else:
        mark(f"highest current reported: {made.peak}; the stop was set at {made.stop['current']}")
    keep(stopped, holding)
    sys.exit(1 if stopped else 2 if holding else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
