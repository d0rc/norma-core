# Known issues in the console's motion

As of 2026-12-11, on build 6d8ce55. Each entry says how to tell it is fixed; delete an entry, and the workaround
that names it, once it is.

- **seen** means it happened on a real bench, on 2026-12-03 at 4a8f8b1. None of these could be tried again for this
  revision: a sample station's simulated arm has no gravity, no load and no misreads, and no real bench was moved.
- **read** means today's code (`src/bench/motion.ts`, `src/agent/servos.ts`, `src/bench/servo.ts`) still does it.
  Every entry below was read again on 6d8ce55; "seen + read" is a bench observation the code still explains.

| | What happens | Work around it | Fixed when |
|---|---|---|---|
| seen + read | **A release drops a loaded joint.** A stopped move's own words still say "call servos.release to let it go" (`servos.move` and `servos.pose` both). The release's answer gives `from`, `after` and `moved` for each motor, but `after` is read on the first frame that shows torque off, when a fall has barely begun. | Release only in the pose the robot rested in (SKILL.md, "Holding and letting go"); read again a second after. | The failure words no longer suggest it; a release of a joint that carries load is refused unless told. |
| seen + read | **A release leaves one motor holding** and still answers ok: its words say "did not release; still holding: motor N" and its `motors[].torque` is true. | Read `motors[].torque` in the answer; ask again per joint (`release.py`). | The answer is `ok: false` when a motor still holds, after retries of its own. |
| seen + read | **One frame with a wrong temperature** (a 34 C servo reading 53, 57 or 62 C once). During a move the console now waits for a second frame before it stops for heat or voltage. The check before a move still refuses on that single reading. | `servos.py --samples 3`; ask the move again once. | A refusal for heat before a move names two frames in a row. |
| seen + read | **"Did not settle in time"** on a slow loaded move (speed 30): `servos.move` has one flat 8 s for the move and all its nudges. A chain gives each pose and each nudge 8 s of its own ("did not come through in time"). The joints are left holding part way. | Speed 36 or more for loaded joints; after it, read and walk on. | A 64-tick move at speed 10 succeeds. |
| seen + read | **The current guard cannot trip in practice.** The console stops a move above 800 in the units it reads; every take on a small lamp and a light wrist reported peaks of 0 to 6. By the code, that number is the servo's raw current word labelled mA (the servo's unit is about 6.5 mA a count). | Do not rely on it. Set your own limit a few times above what a rehearsal reports (`"stop": {"current": …}`), and have a person watching. | `servos.list` reports true mA, and a test stops a move at the guard. |
| read | **A blocked joint in a chain is sent further away.** Once a pose's travel time has passed, a joint that reads the same on three frames counts as through that pose wherever it stopped, and the next pose is written as planned: up to 12 poses ahead of where the joint is. When the joint comes free it drives there. | Short calls where something could block (4 poses, not 12); stop rules; someone watching; after a stop with a joint far from plan, do not send it further. | A chain stops at the pose where a joint fell more than a step behind. |
| read | **A stop is slow and its report thin.** Joints are stopped one after another; the positions in the failure message can be a frame old; a joint that does not read as holding on that frame is not stopped or mentioned. | Read `servos.py` after every stop and trust that. | The failure lists every joint with position, goal and whether it holds. |
| seen | **Pauses between poses** when the console sees the station slowly: a joint is handed its next mark only once seen within 12 ticks of this one, and the console reads a frame only a few times a second. The console now paces a chain so that close poses go slower, which was not tried on a bench from here. | Lower speeds flow better (36 on the lamp); fewer, longer gestures; accept the rest. | Chains at speed 80 run without visible pauses. |
| read | **`servos.pose` holds only what a pose names.** Every other joint of the robot is free; the answer names any that moved more than 25 ticks meanwhile. There is no "hold the rest". | `"hold"` in the gesture file; name load-bearing joints at offset 0. | A `hold` option on move and pose. |

The numbers the runner stops at (8 ticks, the file's current stop, 45 C) are a careful plan's limits, not the console's.

## Changed since 2026-12-03

- A joint is named by its robot and its name (`{"robot": "Lamp", "joint": "shoulder"}`), and a step may be said in
  degrees (`byDeg`, `posesDeg`, `stepsDeg`); bus and motor ids are still taken. The scripts here take either.
- `servos.list` says which way more ticks turn each joint, from the robot's description and its present pose. "The
  sign of a joint is not written anywhere" no longer holds; that the description may be wrong still does.
- `servos.pose` answers by joint name (`from`, `asked`, `settled`, `peakCurrentMa`, with `hottestC`, `nudges`,
  `otherMoved`), where it answered a list of joints by motor id. `servos.posed()` in `scripts/servos.py` reads it.
- `servos.plan` plans a move to a place, an aim or a pose, and `servos.pose {"plan": N}` moves it (SKILL.md, "Gestures").
