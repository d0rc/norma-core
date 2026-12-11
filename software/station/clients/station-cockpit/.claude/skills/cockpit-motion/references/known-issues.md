# Known issues in the console's motion

As of 2026-12-03, `cockpit/foundation` at 4a8f8b1. "Seen" means it happened on a bench; "read" means it was found
by reading the code (`src/bench/motion.ts`, `src/agent/servos.ts`, `src/bench/servo.ts`) and has not been provoked
on purpose. Each entry says how to tell it is fixed; delete an entry, and the workaround that names it, once it is.

| | What happens | Work around it | Fixed when |
|---|---|---|---|
| seen | **A release drops a loaded joint**, and the answer reports the position from before the fall. A stopped move's own words say "call servos.release to let it go". | Release only in the pose the robot rested in (SKILL.md, "Holding and letting go"); read again a second after. | The failure words no longer suggest it; a release of a joint that carries load is refused unless told, and the answer says how far a joint fell. |
| seen | **A release leaves one motor holding** and still answers ok ("did not release" is only in the words). | Read `motors[].torque` in the answer; ask again per motor (`release.py`). | The answer is `ok: false` when a motor still holds, after retries of its own. |
| seen | **One frame with a wrong temperature** (a 34 C servo reading 53, 57 or 62 C once), and the pre-move check refuses on that single reading. | `servos.py --samples 3`; ask the move again once. | A refusal for heat names two frames in a row. |
| seen | **"Did not settle in time"** on a slow loaded move (speed 30): one flat 8 s for the move and all its nudges. The joints are left holding part way. | Speed 36 or more for loaded joints; after it, read and walk on. | A 64-tick move at speed 10 succeeds. |
| seen + read | **The current guard cannot trip in practice.** The console stops a move above 800 in the units it reads; every take on a small lamp and a light wrist reported peaks of 0 to 6. By the code, that number is the servo's raw current word labelled mA (the servo's unit is about 6.5 mA a count). | Do not rely on it. Set your own limit a few times above what a rehearsal reports (`"stop": {"current": …}`), and have a person watching. | `servos.list` reports true mA, and a test stops a move at the guard. |
| read | **A blocked joint in a chain is sent further away.** After three still frames a pose counts as passed wherever the joint stopped, and the next pose is written from there with no bound: up to 12 poses ahead. When the joint comes free it drives there. | Short calls where something could block (4 poses, not 12); stop rules; someone watching; after a stop with a joint far from plan, do not send it further. | A chain stops at the pose where a joint fell more than a step behind. |
| read | **A stop is slow and its report thin.** Joints are stopped one after another (about 0.1 s each); the positions in the failure message can be a frame old; a joint with no reading on that frame is not stopped or mentioned. | Read `servos.py` after every stop and trust that. | The failure lists every joint with position, goal and whether it holds. |
| seen | **Pauses between poses** when the console sees the station slowly: a joint is handed its next mark only once seen within 12 ticks of this one, and the console reads a frame only a few times a second. | Lower speeds flow better (36 on the lamp); fewer, longer gestures; accept the rest. | Chains at speed 80 run without visible pauses. |
| read | **`servos.pose` holds only what a pose names.** There is no "hold the rest of the bus". | `"hold"` in the gesture file; name load-bearing joints at offset 0. | A `hold` option on move and pose. |

The numbers the runner stops at (8 ticks, the file's current stop, 45 C) are a careful plan's limits, not the console's.
