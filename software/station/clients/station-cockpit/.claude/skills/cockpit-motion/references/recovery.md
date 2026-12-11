# After a stop: recipes

The joints a move drove are holding where they stopped. That is safe for minutes. Read first
(`servos.py ROBOT --site "$SITE" --samples 3`), then pick the case. Tell the person at the bench what happened before any recipe
that moves something.

## A chain stopped part way (a refusal, "outside the plan", "did not settle in time", "did not come through in time")

The driven joints hold at whatever pose they reached; joints the chain never named are free as before.

- If the readings are calm (current low, temperatures normal, every joint near where the plan had it), either plan
  again from here (`gesture.py` plans from where the joints stand, so a new file whose gestures lead home works),
  or walk straight home:

  ```bash
  python3 scripts/walk_to.py ROBOT --start full.json --profile "$PROFILE"          # the plan, from the gesture's --marks file
  python3 scripts/walk_to.py ROBOT --start full.json --profile "$PROFILE" --go
  ```

  Without a marks file, give the start pose `gesture.py` printed as JSON in place of `--start`
  (`'{"shoulder": <ticks>, "elbow": <ticks>}'`); never a pose copied from another robot or another day. `walk_to.py` makes
  three poses a call and reads between calls; it stops when a joint lands more than 8 ticks short, when a call
  gains nothing, at its current and temperature stops, and when a joint nobody drove moves. Name every joint that
  holds weight, also those already home, so they stay armed while the others travel.
- If something is not calm (a high current while standing still means the joint is pushing against something; a
  joint far from where the plan had it means it slipped or was blocked), move nothing. Leave it holding and ask
  the person at the bench to look. A blocked joint that is sent further away from where it is will drive there the
  moment it comes free.
- Home reached and the robot was resting there before: `release.py ROBOT JOINT… --rests --start full.json`, which
  checks each joint is within 12 ticks of its start pose, lets go one joint at a time and reads them a second later.

## A joint fell, or stands outside its calibrated range

This is what a release while leaning does. `servos.pose` refuses a joint outside its range; `servos.move` may walk
it toward the range, 64 ticks a call.

1. Read. Find which joints are out, and which neighbours are now hanging free.
2. Arm the neighbours where they stand, so nothing else flops when the fallen joint lifts. What was done: a small
   `servos.move` on each (`by: 8`). By the code, one `servos.pose` with a single pose naming each neighbour at its
   present position does the same in one call; that has not been tried on a bench.
3. Walk the fallen joint in: `servos.move {robot, joint, by: +64 or -64, speed: 50, torque: 400}` toward the range,
   reading after each call. This is the one place where a call that reports a stop is followed by another: the
   joint is lifting the arm's weight from a bad angle, so it lands some 15 ticks short and the call says "stopped"
   while the joint in fact holds and gains about 50 ticks. Judge by `servos.py`, not by the word, and keep to these
   bounds: at most 12 calls (that is some 600 ticks, more than the fall this was learned from); stop at once and ask
   for a hand at the bench when a call gains less than 20 ticks, when the current it reports holding still rises
   call after call, or at 50 C. 400 is the most torque the console allows.
4. Once it is inside the range by the 8-tick margin, go home with `walk_to.py`, naming the fallen joint and its
   neighbours together, `--per-call 3`. From a bad angle the lifting joint may land up to 15 ticks short of each
   call's pose and still gain; `--short 16` lets it, the gain check still stops a joint that does not move.
5. Release only at the rest pose. Tell the person what happened; a fall can loosen a horn or a cable.

## A release that did not take

`servos.release` answered ok, yet `servos.py` shows a joint still HOLDS (the answer's own `motors[].torque` says
so too, and its words end "still holding: motor N"). Ask again for that joint alone:
`servos.release {robot, joint}`. Twice is the most this ever needed. If it still holds, leave it (holding at a rest
pose harms nothing but warms the servo slowly) and tell the person.

## Motion went off while joints hold

A console restart, a dropped station, or a site taken out and attached again turns Motion off, and then both moves
and releases are refused. The servos
keep holding on their own. Do not try to work around the switch. Tell the person exactly which joints hold and in
what pose, and that after they turn Motion on again you can bring the robot to rest and release it, or that they
can support the arm and power the bus down by hand.

## A servo is hot, or a reading says so

Read three times. One odd reading among normal ones is a misread: ask the move again once. (During a move the
console now waits for a second frame before it stops for heat or voltage; before a move it still refuses on one.) Three readings at
45 C or more are real: stop planning new moves, bring the robot home if it is not there (short, direct:
`walk_to.py … --hot 52`, since its own stop is 45), release, and wait. The console refuses above 55 C by itself.

## The readings are stale, or the station is "reconnecting"

Nothing can be moved or released until readings are fresh again (the console refuses on a reading older than
1.5 s). Wait; do not restart the console while joints hold. If the station does not come back, it is the person's
bench to look at.

## "A move is already running on the site"

One move or release runs on a site at a time. Another agent or an earlier call of yours is still going
(`servos.pose` may take a minute or two). Wait for it; never send calls in parallel to one site.
