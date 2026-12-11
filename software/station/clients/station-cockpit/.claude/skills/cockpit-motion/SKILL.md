---
name: cockpit-motion
description: Move real robot joints through the NormaCore Cockpit console (servos.list, servos.move, servos.pose, servos.release) without dropping, straining or surprising anything - plan gestures as eased chains of small poses, rehearse them small, run them with stop rules, hold and release joints safely under gravity, recover after a stop, and find out by a small test which arm a camera is really on. Use this whenever a task would make an arm, a lamp, a gripper, a wrist or any servo move or let go through the console, whenever torque, release, a "holding" joint, a fallen or stuck joint, a pose chain or a gesture comes up, and before writing any script that calls servos.move or servos.pose - even for "just a small nudge".
---

# Moving joints through the console

The console moves servos for an agent in small, watched steps and explains its rules in its own guide ("Moving
servos": read it first, it is short). What the guide cannot give is judgement about a real arm under gravity. This
skill is that judgement, as it was learned on a bench, plus the scripts that carry it out. It builds on the
`cockpit-agent` skill: use its `cockpit.py` to reach the console and its ground rules for everything that is not
motion.

## The stance

A servo that moves is a real object near real people, on a bench that belongs to someone. The console says of
itself that it is not a safety system. So:

- **Motion is a person's switch.** Every site has one, in the console's Motion panel, and it is off after every
  start and whenever the station disconnects. Never turn it on, never look for a way around it, and never ask a
  person to turn it on for something they have not agreed to. With Motion off you can still read and plan
  everything; do that, show the plan, and stop.
- **Someone watches.** Before the first move of a session, the person who asked should know what will move, how
  far and for how long, and someone must be able to see the robot. Say it in one or two sentences and wait for a
  yes. A site you were not asked to move, you do not move.
- **Read, then move, then read.** Never send a second move on the strength of the first one's plan. After any
  refusal or stop, read before anything else.
- **Small first.** Every new motion is tried small and slow before it is made at full size, because the first try
  is where a wrong sign, a wrong joint or an unexpected load shows itself cheaply.
- **Gravity never stops.** A joint is either held by its servo or resting on something. Letting go of a joint
  that leans is dropping it. This is the rule that was learned the hard way: see "Holding and letting go".

## Before any move

The commands below run from this skill's folder. `$PROFILE` is the console's profile folder and `$SITE` the site's
id or label, both as the `cockpit-agent` skill explains ("Connecting"); `cockpit.py keys` lists the sites, robots and
buses. With more than one site attached every script here refuses to guess: name the site.

```bash
python3 scripts/servos.py lamp --profile "$PROFILE" --site "$SITE" --samples 3
```

Read the table for the robot you mean to move, and for its neighbours on the bench:

- **Motion** on or off for the site, the station connected, the readings fresh.
- **Who holds.** A joint already holding was armed by someone or something: find out before you touch it.
- **Temperature, status, voltage.** The console refuses above 55 C; plan to stop at 45. The `cur` column is the
  current the console reports, in its own units (see "Stop rules"). `--samples 3` shows the
  middle of three readings, because these servos now and then answer one frame with a wrong number (a 34 C servo
  reading 57 C once). One odd reading is a misread; the same number three times is real.
- **Where each joint stands in its calibrated range.** Targets must stay 8 ticks inside it. A joint within a step
  of an end has no room that way.
- **Which joints carry weight** in the pose the robot is in. Shoulders and elbows of an arm that reaches out are
  loaded; a base that turns about a vertical axis and a wrist roll are not. This decides what may ever be released.

4096 ticks are a full turn: 64 ticks, the most one step may ask, is 5.6 degrees. Torque runs from 50 to 400 in the
console's scale (its default 300); "holding" or "armed" means torque is on and the servo keeps its position.

## The ladder

Climb it one rung at a time on a robot you have not moved before, and after any change to the bench.

1. **One unloaded joint, one small step.** On a base or a wrist roll, speed 60. The bus is the serial before the
   `|` in the robot's key (`cockpit.py keys`):

   ```bash
   python3 ../cockpit-agent/scripts/cockpit.py --profile "$PROFILE" --site "$SITE" servos.move '{"bus": "5A00000001", "motor": 1, "by": 20, "speed": 60}'
   python3 ../cockpit-agent/scripts/cockpit.py --profile "$PROFILE" --site "$SITE" servos.move '{"bus": "5A00000001", "motor": 1, "by": -20, "speed": 60}'
   python3 scripts/release.py lamp 1 --rests --profile "$PROFILE" --site "$SITE"     # only if it was free before
   ```

   Watch which way it went on the 3D view or a camera: the sign of a joint is not written anywhere and is easy to
   guess wrong.
2. **One loaded joint, small steps.** Same, on the shoulder, at the console's default torque (300; 400 only if it
   does not lift). Note the current `servos.py` shows while it holds still: that is this pose's load, and a few
   times it is this robot's current stop.
3. **A gesture at a fraction.** Write the gestures (below) and run `gesture.py FILE --scale 0.3 --go --release`.
4. **The gesture at full size.** Only when the small one looked right and its numbers were calm, and with the
   current stop the rehearsal suggested written into the file.
5. **The performance.** A recording or a demonstration runs exactly the file that was rehearsed, not an edited
   one.

## Gestures

A gesture is where some joints should be, as offsets from the pose the robot stood in when the plan was made. The
planner turns each into a chain of poses eased at both ends, checks every pose against the ranges and the console's
64-tick bound, and packs the chains into as few `servos.pose` calls as it can.

```json
{"robot": "Lamp", "speed": 36, "acceleration": 5,
 "names": {"1": "base", "2": "shoulder", "3": "elbow", "4": "wrist", "5": "head"},
 "gestures": [
   {"name": "looks left",  "degrees": {"1": 18, "4": 6, "5": 12}},
   {"name": "bows",        "degrees": {"1": 0, "2": -8, "3": -12, "4": 8, "5": 0}},
   {"name": "comes home",  "degrees": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0}}]}
```

```bash
python3 scripts/gesture.py lamp.json --profile "$PROFILE" --site "$SITE"                                       # the plan; nothing is sent
python3 scripts/gesture.py lamp.json --profile "$PROFILE" --site "$SITE" --scale 0.4 --go --release --marks rehearsal.json
python3 scripts/gesture.py lamp.json --profile "$PROFILE" --site "$SITE" --go --release --marks full.json      # after "stop" is in the file
```

`--release` belongs on the rehearsal too: a rehearsal that leaves its joints holding hands the next run a start pose
that was "held", which the release rule will not let go. `--marks` keeps the start pose on disk before the first
call; recovery walks back to it.

`examples/` has two files: a five-joint lamp's routine as it was performed, and a wrist lifting a camera with its
roll held (a shorter lift than the one that was performed).

What makes a gesture work:

- **End where you began.** The last gesture brings every joint that moved back to 0. Only then may the joints be
  let go, and only then can the next take start from the same pose.
- **Loaded joints move little and slowly.** Eight degrees at a shoulder is a visible bow. Speed 36 with
  acceleration 5 reads as deliberate on a lamp and keeps the current low; a light wrist is fine at 80 and 6. At 30
  and below, a loaded joint creeps and the console gives up waiting ("did not settle in time") with the joints
  holding part way.
- **Fewer calls flow better.** Every call arms the joints and settles the last pose, a pause of a few seconds.
  Twelve poses fit a call; group gestures so the pauses fall where a pause makes sense (`"calls"`).
- **Hold what must not sag.** A joint that no call has armed yet is free (one armed by an earlier call stays
  holding). If the forearm moves while the shoulder is free, the shoulder goes where gravity takes it. Name it
  with offset 0, or list it under `"hold"`.
- **The planner's step is 60, not 64**, to leave room for a loaded joint settling a few ticks short between poses.
- **A gesture too large is clamped** to the range and the plan says so. Read the plan's notes.

### Stop rules

The runner stops, with the joints holding where they are, at the first refusal and at anything outside the plan:
a joint more than 8 ticks from its mark, a peak current at or over the file's stop, 45 C or more, or a joint that
nobody drove moving by more than 25 ticks.

The current stop has to be set per robot, and this is a lesson from the takes this skill came from: their limit
was 500, and the highest current any call reported was 6. A limit eighty times above anything the robot draws
guards nothing, and the console's own guard is further off still (see known issues). So a rehearsal (`--scale` 0.5
or less) runs with a low stop of 40 unless the file says otherwise, prints the "highest current reported" and the
value to write, and a larger run is refused until `"stop": {"current": …}` is in the file. The console labels these
numbers mA; by reading they are the servo's raw counts. Compare like with like, on the same robot.

## Holding and letting go

After any move the joints it drove are holding, torque on, at the pose they reached. They stay so until
`servos.release`, through later calls and for as long as the servos have power.

**Release a joint only in a pose it rests in by itself.** In practice: the pose the robot was in, with torque off,
before you started. `gesture.py --release` enforces exactly that: the run did not stop, the plan ended in the
start pose, and every joint was free when the plan was made. On the bench this rule was learned from, a shoulder
released while leaning fell 750 ticks, out of its calibrated range, and had to be walked back in.

- **A stopped move's answer says "call servos.release to let it go". Do not take that as advice.** It is true
  only of a joint that carries nothing. After a stop, the joints hold; that is the safe state.
- **A release sometimes does not take** on one motor, and still answers ok. Read the `motors` it returns, and ask
  again for any that still holds, one motor at a time. `release.py ROBOT MOTOR… --rests` does this, and reads the
  joints a second later; it never lets go of a whole bus, because a bus can carry joints someone else holds.
- **The answer's position is read before any fall.** To know a release went well, read `servos.py` a second later.
- **Do not restart the console or let the station drop while joints hold.** Motion comes back off, and then
  `servos.release` is refused too: the joints stay holding until a person turns Motion on again.
  (`launch.sh --restart` refuses for this reason.)
- Holding costs heat. A loaded joint holding for minutes warms up; bring it to rest rather than leave it.

## After a stop or a refusal

Nothing here is urgent: the joints are holding. Slow down.

1. `servos.py ROBOT --samples 3`. Trust this over the positions in the failure message, which can be a frame old.
2. Read the reason. A refusal *before* anything moved (a hot reading, an old frame, "a move is already running")
   changed nothing: read again and, if the numbers are normal, ask again once. A stop *during* a move left the
   driven joints holding wherever they were.
3. Decide with the person if anything is unclear. The choices are: go on from here (plan again from where the
   joints stand), walk home (`walk_to.py`, small straight steps, a few poses a call), or leave everything holding
   and hand over to the person at the bench.
4. Never release to "reset". Never retry the same call in a loop.

`references/recovery.md` has the recipes: walking home, a joint that fell out of its range, a release that did not
take, Motion gone off while joints hold.

## Which arm is this camera on?

The console's model of the bench is a claim, and it can be wrong: a camera shown on one arm's gripper may really
be on another's. Before a demonstration relies on it, test it:

1. `cockpit.py shot before.png --scale 1` (the `cockpit-agent` skill's script; the format follows the extension).
2. Turn one arm's wrist roll a little: `servos.move {bus, motor, by: 40}` as in rung 1. A wrist roll carries no load.
3. `cockpit.py shot after.png --scale 1`, then `changed.py before.png after.png out.jpg`: the camera panel that
   changed is on that arm. Step back by the same amount, release the roll.
4. Repeat for the other candidates until exactly one arm moves that camera, then say it to the bench
   (`bench.apply setCamera … place`, in the `cockpit-agent` recipes) and check the 3D view against the camera.

The same test settles which way a robot faces and which joint is which.

## When you are done

- Every joint that was free before is free again, in its start pose, and `servos.py` shows it.
- The console is as you found it (`cockpit-agent`'s `snapshot.py restore`).
- Tell the person what moved, anything that stopped and why, and that Motion is theirs to turn off.

## Reference files

- `references/recovery.md`: what to do after each kind of stop.
- `references/known-issues.md`: bugs and gaps in the console's motion as of the date in it, with workarounds and
  how to tell each is fixed.
- `scripts/servos.py`, `gesture.py`, `walk_to.py`, `release.py`: each begins with exactly what it takes and refuses
  a flag it does not know. All need `cockpit-agent/scripts/cockpit.py` beside this skill.
