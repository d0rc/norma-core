# Recipes for the console

Patterns that worked, in the order a session usually needs them. Keys are placeholders: read the real ones with
`cockpit.py keys` or `Console.robot(label)['key']`. Python snippets assume

```python
import sys; sys.path.insert(0, '<this skill>/scripts')
from cockpit import Console, at, orbit, weighted
c = Console(profile=PROFILE, site='bench-a-lan')
```

Contents: [Layout trees](#layout-trees) · [Cameras, orbits and shots](#cameras-orbits-and-shots) ·
[What the bench is taken to be](#what-the-bench-is-taken-to-be) · [Panels made on the way](#panels-made-on-the-way) ·
[Lanes](#lanes) · [A second station](#a-second-station) · [Finding a moment and going to it](#finding-a-moment-and-going-to-it) ·
[A sequence of states](#a-sequence-of-states) · [Has it reached the screen?](#has-it-reached-the-screen)

## Layout trees

A layout is a tree of rows and columns with components at the leaves. `layout.get` returns the tree and a `sketch`
of it with each component's size in pixels, which is the quickest way to see what a tree does.

```python
lamp = c.robot('lamp')['key']
cam1, cam2 = c.camera('camera 1')['key'], c.camera('camera 2')['key']

BENCH    = {'kind': 'bench', 'options': {'camera': 'main'}}
CAM1     = {'kind': 'camera', 'key': cam1}
CAM2     = {'kind': 'camera', 'key': cam2}
TEMPS    = {'kind': 'servo-temperatures', 'key': lamp}          # a kind made on the way, placed for one robot
SIGNALS  = {'kind': 'signals', 'min': 142}
TIMELINE = {'kind': 'timeline', 'weight': 0.15, 'min': 230}

HOME = {'column': [
    {'column': [
        {'row': [weighted(BENCH, 3), {'column': [CAM1, CAM2, weighted(TEMPS, 1.5)], 'weight': 1}], 'weight': 3},
        SIGNALS]},
    TIMELINE]}
c.ask('layout.set', HOME)        # over /rpc the tree is the params itself; the MCP tool wants {"tree": HOME}
```

What to know:

- **Weights share the space** of a row or column; `min` (pixels) is the least a component accepts. A tree that
  cannot be placed in the window is refused with the reason. The window's size is `console.describe`'s `window`.
- **Changing only weights or order animates**: components slide and grow. That makes a calm, readable transition
  when a demonstration moves attention ("the cameras grow, the temperatures give way"). Replacing many components
  at once reads as a jump. Design a sequence as a chain of small tree changes.
- **`layout.apply` edits in place** (`resize`, `place … beside`, `move`, `swap`, `remove`, `options`) and is the
  better tool for one change; `layout.set` is the better tool for a named state you want to come back to.
  `layout.undo` goes back one change, `layout.reset` to the tree the console makes by itself.
- **A component of another site names it**: `{'kind': 'thermal', 'key': key, 'site': 'bench-b-lan'}`. Left out, it
  is the first site.
- **Kinds that take a robot or camera need its key**: `camera`, `thermal`, `robot`, and kinds defined `of: robot`.
  `library.list` says for each kind what it is keyed by and what options it takes.
- Keep the timeline at the bottom with a small weight and a `min`: it is the one component people look for when
  something happened "just now".
- A second view of a site is a keyed bench with its own camera:
  `{'kind': 'bench', 'key': 'close', 'options': {'camera': 'close'}}` after `views.camera {'camera': 'close', …}`.
  Two views at once work. What does not work is a bench that leaves the layout for more than a minute and returns
  under the same key: the whole canvas goes blank (known issues). In a sequence of states, keep a bench you will
  come back to in every state, small if need be, or return under a new key (`close-2`).

## Cameras, orbits and shots

A bench view looks through a named camera (`main` unless said). A camera has an orbit: one or more viewpoints, how
long it rests at each (`dwell`) and how long it takes between them (`travel`).

```python
# A glide to one viewpoint, four seconds, and stay there.
c.ask('views.camera', {'camera': 'main', 'orbit': orbit(
    [at(20, 15, 0.8, target={'robot': lamp}, lens=40, name='the lamp')], travel=4)})

# A cut (no travel) back to the wide view.
c.ask('views.camera', {'camera': 'main', 'orbit': orbit([at(30, 34, 1.0, name='front right')], travel=0)})

# A walk through several viewpoints, once, resting at the last. dwell must be above 0 (orbit() makes it 0.05).
# The first point is the view the camera already has: the walk's clock starts at once, so a first point the
# camera still has to glide to is passed by.
c.ask('views.camera', {'camera': 'main', 'orbit': orbit(
    [at(35, 14, 0.9, target={'robot': lamp}), at(80, 13, 0.85, target={'robot': lamp})], travel=7)})

# A slow drift that never stops reading as alive: a long travel between two close viewpoints.
c.ask('views.camera', {'camera': 'main', 'orbit': orbit([at(122, 22, 0.8), at(104, 22, 0.8)], travel=60)})

# A cinematic shot, expanded by the console into an orbit fitted to what is on the bench.
c.ask('views.camera', {'camera': 'main', 'shot': {'shot': 'arc', 'subject': lamp, 'framing': 'close', 'arc': 120}})
```

- `azimuth` 0 is the front, positive to the right; `elevation` 0 is level, 90 from above; `distance` is a multiple
  of the distance at which everything the target reaches just fits (1 holds it all, 0.7 crops the corners, 0.5 is
  close).
- `target` is `{'robot': key}` (the camera follows that robot's box) or `{'at': {'x', 'y', 'z'}}` in metres in
  the bench's frame; left out, the middle of the bench. When two things should share the frame, aim at a point
  between them rather than at either.
- `lens` narrows the view (40 is a mild telephoto that flattens a busy bench; the default is wider).
- A walk over several targets went wrong before (a point passed by, the camera cutting through a camera stand).
  Three things did it: a target key that named nothing (it silently becomes the middle of the bench), a first
  point the camera was not at yet, and the fact that nothing keeps the camera clear of what stands between two
  targets. Check the keys, start from the present view, and try the walk with pictures before relying on it.
- Setting an orbit that is the same JSON as the present one does nothing; changing anything in it restarts it.
- `views.visibility {view, samples}` tells what a view keeps in frame over its orbit, without a picture.
  `view_snapshot` (MCP) is a picture of one view alone.
- After a glide starts, wait `travel` plus half a second before the next thing. `console.settle` (and so
  `screenshot`) does wait for the glide into a new orbit, up to its own limit, but not for the walk after it.

## What the bench is taken to be

`bench.describe` says, per site, what each robot and camera is taken to be, where it stands, and where each fact
came from (`origins`: `default` or `config`). Its `words` put every place in a sentence ("on the bench at x 0.40 m …
facing the operator"); check a change by reading them and by the picture.

```python
follower = c.robot('elrobot follower')['key']
cam = c.camera('camera 1')['key']

# A camera that is really mounted on an arm's gripper: on that robot's link, offset and turned.
c.ask('bench.apply', {'op': 'setCamera', 'key': cam, 'change': {'place': {
    'on': follower, 'link': 'Gripper_Base_v1_1', 'at': {'x': 0.04, 'y': 0.02, 'z': 0},
    'up': {'x': 1, 'y': 0, 'z': 0}, 'front': {'x': 0, 'y': 1, 'z': 0}}}})

# A robot standing somewhere else on the bench, turned.
c.ask('bench.apply', {'op': 'set', 'key': follower, 'change': {'place': {
    'at': {'x': 0.4, 'y': 0, 'z': -0.35}, 'up': {'x': 0, 'y': 1, 'z': 0}, 'front': {'x': -0.664, 'y': 0, 'z': -0.747}}}})

# A bus of servos with no arm on it, shown as a model anyway (say so to whoever watches: it is a stand-in).
c.ask('bench.apply', {'op': 'set', 'key': some_bus, 'change': {'model': 'elrobot', 'label': 'ElRobot (virtual)'}})

c.ask('bench.apply', {'op': 'set', 'key': follower, 'change': {'place': None}})   # back to the default place
c.ask('bench.undo')                                                              # or one step back
```

- A place is said whole: what it leaves out goes to the default. Link names come from `bench.describe`
  (`robots[].links`).
- These settings are kept with the profile (unlike layouts). `bench.apply {'op': 'reset'}` takes everything said
  back; `snapshot.py restore --bench` re-applies what had been said before you started.
- The model is a claim about the real bench. When you are not sure which arm a camera is on or which way a robot
  faces, find out (the `cockpit-motion` skill has the test) instead of making the picture look plausible.
- If a robot is drawn as a flat tile, it was first described while its site's bench was not on screen: put the
  site's bench in the layout first, then say the model (known issues has the rest).

## Panels made on the way

A kind is a small panel described as data: which signals each part shows. It is placed like any other component.

```python
c.ask('component.define', {
    'name': 'arm-joints', 'of': 'robot', 'title': '$label · joints',
    'what': "One arm's joints live: where each servo is, and the current and temperature it reports",
    'parts': {'row': [
        {'bars':  {'bus': '$key', 'field': 'position', 'min': 0, 'max': 4095}, 'weight': 1.5},
        {'table': {'bus': '$key', 'field': 'current'}, 'weight': 1},
        {'table': {'bus': '$key', 'field': 'temperature'}, 'weight': 1}]}})
c.ask('layout.apply', {'op': 'place', 'component': {'kind': 'arm-joints', 'key': lamp}, 'beside': {'kind': 'signals'}, 'side': 'above'})
```

(Tried as written on a five-joint robot: it places, and shows three of the five rows at the height it was given.
A row is 24 px, so give the component room: a `weight`, or `'min': {'w': 400, 'h': 190}` in the definition.)

- `of: robot` makes a kind that is placed once per robot; `$key` and `$label` stand for the robot it is placed for.
  `of: nothing` is a panel on its own, with `readout` parts naming signals by id.
- Parts are `readout` (one number), `bars` and `table`; fields are position, place, goal, speed, current, voltage
  and temperature. Nothing in a kind is code.
- Kinds are lost at a restart, and `library.list` prints them in another shape than `define` takes. Keep each
  definition in a file of your own (a Python dict or JSON) and define from it; `snapshot.py` is the fallback.
- `component.remove {'name': …}` takes one out; it is refused while the layout places it ("take it out of the tree first").
- In an edit, `beside` is written `{'kind': 'signals'}`; a bare `'signals'` is refused there.

## Lanes

The `signals` component shows up to eight lanes per site. A lane is any signal: a servo's reading or a number
from any queue the station publishes.

```python
bus = c.bus('lamp')
c.ask('signals.pin', {'only': True, 'signals':
    [{'bus': bus, 'motor': m} for m in (1, 2, 3, 4, 5)] + [{'bus': bus, 'motor': 2, 'field': 'current'}]})

# Any other signal by its id; console.describe lists them with their last, least and most values.
cpu = [s['id'] for s in c.site_of()['signals'] if s['path'].startswith('data.cpu[')]
c.ask('signals.pin', {'signals': cpu[:4], 'only': True})
```

- `only: True` replaces the lanes with these, in this order: the way to make the lanes tell the story of what is
  about to happen (the joints that will move, before they move).
- A site with no pinned lanes picks the four signals that move most by itself, which is why lanes "change on their
  own" after a restart.
- A lane's trace shows the window's history, so a moment gone to with `sites.seek` shows on the lanes too, once the
  window has been read (several seconds).

## A second station

```python
c.ask('sites.add', {'address': 'bench-b.lan'})          # no command is sent to the station; a person was asked first
second = 'bench-b-lan'                                   # the id console.describe shows for it
c.keep_trying('layout.set', BOTH, site=second)           # the site is not known for a moment after it is added
c.keep_trying('signals.pin', {'signals': [...], 'only': True}, site=second)
c.wait_sampled([second])                                 # before signals.history or a seek on it
```

- Adding and removing sites is the person's decision; ask, and say afterwards that the site is still attached
  (sites are kept across restarts).
- Read `console.describe` before `sites.add`: adding an address that is attached makes a duplicate.
- Each site has its own bench, cameras, lanes and Motion switch. `servos.list` with no site lists all of them.
- The `recordings` kind shows several sites' recordings on one band and one clock.
- A model said for a robot of a site whose bench is not in the layout yet can stay a flat tile: place the bench
  first.

## Finding a moment and going to it

```python
c.wait_sampled()                                         # signals.history is refused while the history is sampled
found = c.ask('signals.history', {'signals': [{'bus': bus, 'motor': 3}], 'samples': 30})
# per signal: evenly spaced samples, least and most with their moments, firstChange / lastChange, and "steps":
# its largest changes, each with the two moments and frames it fell between.
moment = ...                                             # a moment in milliseconds on the console's clock, from the answer
c.ask('sites.seek', {'atMs': moment})                    # every site; {'sites': [id]} for some
...
c.ask('sites.live')                                      # follow the stations again
```

- Narrow a change by asking again with `fromFrame` / `toFrame` (or `fromMs` / `toMs`) from a step, until its
  `framesApart` is 1.
- A station may keep a queue for less time than its recording: values come back null for the part that is gone.
  That is the station's retention, not a failed read.
- After a seek the lanes fill over several seconds. If a picture must show them filled, probe: take
  `shot --no-settle` every half second and check the lane's area is no longer dim (or use `changed.py`).
- A camera panel shows the recorded frame where the station still has it. A thermal panel that reports
  `showing: "recorded"` may in fact be showing nothing recorded (known issue): look at the picture.
- Go back to live before you leave: a paused console looks broken to the next person.

## A sequence of states

For a demonstration, write each state as data and try them all before performing them:

```python
# states.py
import os
from cockpit import Console, at, orbit, weighted
c = Console(os.environ.get('COCKPIT_USER_DATA'))         # keys are found by label when the file is loaded
TARGET = {'robot': c.robot('lamp')['key']}
TRAVEL = 0                                               # 0 while trying: each picture judges where a move ends
STATES = [
    # (name, [(method, params) or (site, method, params), ...], seconds to let the screen move)
    ('home',  [('layout.set', HOME), ('views.camera', {'camera': 'main', 'orbit': orbit([at(30, 34, 1.0)], travel=TRAVEL)})], 1.5),
    ('look',  [('layout.set', LOOK)], 1.5),
    ('close', [('views.camera', {'camera': 'main', 'orbit': orbit([at(20, 15, 0.8, target=TARGET)], travel=TRAVEL)})], 1.0),
]
```

```bash
python3 scripts/try_states.py states.py out/ --profile "$PROFILE"        # every state, a picture each
python3 scripts/try_states.py states.py out/ home close                  # only these (states build on each other)
```

Try with `TRAVEL = 0` (you are judging where each move ends, not the move) and read every picture. Nothing in
this skill performs a STATES file: a performance is a script of its own (for a recording, the `cockpit-demo-video`
skill's take), and it should import these same states and change only `TRAVEL`, so that what was checked is what
runs. Run `try_states.py` with `COCKPIT_USER_DATA` set to the profile, or the file finds no console.

## Has it reached the screen?

- `cockpit.py shot FILE` after a change waits for the screen to settle and says what was still moving.
- `changed.py BEFORE AFTER OUT.jpg` prints the regions that differ between two pictures and outlines them. Useful
  when an answer says ok and you cannot see what moved; when two camera panels must be told apart (turn one wrist a
  little: only the camera on that arm changes); and to notice a view that draws nothing (no difference where a
  glide should have changed everything).
- A canvas with nothing under the top bar is the returning-bench bug in known issues: `shot` says "THE CANVAS IS
  BLANK". Take the returning bench out and place it under a new key; no restart is needed.
