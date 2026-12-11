# Recipes for the console

Patterns that worked, in the order a session usually needs them. Every one was run as written on 2026-12-11
against build 6d8ce55 with two sample stations (a Lamp on one; an ElRobot follower and a thermal camera on the
other). Names are placeholders for what your console shows: read them with `cockpit.py keys`. Python snippets
assume

```python
import sys; sys.path.insert(0, '<this skill>/scripts')
from cockpit import Console, at, orbit, weighted
c = Console(profile=PROFILE, site='bench-a-lan', caller='what-this-is')
began = c.change()               # the number to go back to at the end: c.back(began)
```

Contents: [Layout trees](#layout-trees) · [One change to the tree](#one-change-to-the-tree) ·
[Cameras, orbits and shots](#cameras-orbits-and-shots) · [What the bench is taken to be](#what-the-bench-is-taken-to-be) ·
[Panels made on the way](#panels-made-on-the-way) · [Lanes](#lanes) · [A second station](#a-second-station) ·
[Finding a moment and going to it](#finding-a-moment-and-going-to-it) · [Landing changes on a beat](#landing-changes-on-a-beat) ·
[A sequence of states](#a-sequence-of-states) · [Has it reached the screen?](#has-it-reached-the-screen) ·
[Going back](#going-back)

## Layout trees

A layout is a tree of rows and columns with components at the leaves. `layout.get` draws the tree in lines, each
panel by its name with its size in pixels and why it shows nothing where it does; in full it adds the tree as JSON
and each panel's rectangle.

```python
BENCH    = {'kind': 'bench', 'options': {'camera': 'main'}}
LAMP     = {'kind': 'robot', 'key': 'Lamp'}                     # a robot or a station camera by its label
THERMAL  = {'kind': 'thermal', 'key': 'Thermal 1', 'site': 'bench-b-lan'}
TEMPS    = {'kind': 'servo-temperatures', 'key': 'Lamp'}        # a kind made on the way, placed for one robot
SIGNALS  = {'kind': 'signals', 'min': 142}
TIMELINE = {'kind': 'timeline', 'weight': 0.15, 'min': 230}

HOME = {'column': [
    {'row': [weighted(BENCH, 3), {'column': [LAMP, THERMAL], 'weight': 1}], 'weight': 3},
    SIGNALS,
    TIMELINE]}
c.ask('layout.set', HOME)        # over /rpc the tree is the params itself; the MCP tool wants {"tree": HOME}
```

What to know:

- **Weights share the space** of a row or column; `min` (pixels) is the least a component accepts. A panel given
  less than its kind needs is named in the receipt ("shows less than it holds") and stays in what is wrong until
  it has room. The window's size is in `console.describe`.
- **Changing only weights or order animates**: components slide and grow. That makes a calm, readable transition
  when a demonstration moves attention ("the cameras grow, the temperatures give way"). Replacing many components
  at once reads as a jump. Design a sequence as a chain of small tree changes.
- **A component of another site names it**: `'site': 'bench-b-lan'`. Left out, it is the call's site.
- **Kinds that take a robot or camera take its label or its key**: `camera`, `thermal`, `robot`, and kinds defined
  `of: robot`. `library.list` says for each kind what it is keyed by; in full, what options it takes.
- Keep the timeline at the bottom with a small weight and a `min`: it is the one component people look for when
  something happened "just now".
- A second view of a site is a keyed bench with its own camera:
  `{'kind': 'bench', 'key': 'close', 'options': {'camera': 'close'}}`. The camera is made with the view where it
  is not there yet. A bench may leave the layout and come back under the same key (tried: out for 110 s, back, drawn).
- `layout.set` is the tool for a named state you want to come back to; `layout.reset` shows the tree the console
  makes by itself from what is connected.

## One change to the tree

One verb a call, each a change with its own receipt. A panel is named as the line drawing of `layout.get` names it
(`bench`, `bench close`), by the title it shows (`Lamp`, `Thermal 1`), or by its kind alone where its site has one
(`timeline`).

```python
c.ask('layout.resize',  {'panel': 'timeline', 'weight': 0.3})
c.ask('layout.place',   {'kind': 'bench', 'key': 'close', 'options': {'camera': 'close'},
                         'beside': 'bench', 'side': 'right', 'weight': 0.6})
c.ask('layout.swap',    {'panel': 'bench', 'with': 'bench close'})          # each takes the other's share
c.ask('layout.move',    {'panel': 'Lamp', 'beside': 'timeline', 'side': 'above'})
c.ask('layout.replace', {'panel': 'signals', 'withKind': 'robot', 'withKey': 'ElRobot follower', 'withSite': 'bench-b-lan'})
c.ask('layout.options', {'panel': 'Thermal 1', 'options': {'palette': 'arctic'}}, site='bench-b-lan')
c.ask('layout.remove',  {'panel': 'bench close'})
```

- A panel is looked for in the call's site; a second panel in the same call has its own (`besideSite`, `withSite`).
- `layout.options` says all of a panel's options, or with `'merge': True` these beside the ones it has.
- A verb takes the fields it names and nothing else: a misspelt one refuses the call, with the ones there are.
- The receipt names each panel the change altered, with what it was ("its share is now 0.3 (was 0.15)").

## Cameras, orbits and shots

A bench view looks through a named camera (`main` unless said). A camera has an orbit: one or more viewpoints, how
long it rests at each (`dwell`) and how long it takes between them (`travel`).

```python
# A glide to one viewpoint, four seconds, and stay there. The target is a robot by its label; with a link, that link.
c.ask('views.camera', {'camera': 'main', 'orbit': orbit(
    [at(20, 15, 0.8, target={'robot': 'Lamp', 'link': 'head'}, lens=40, name='the lamp')], travel=4)})
c.done()                                                 # console.wait: the glide has arrived and the screen rests

# A cut (no travel) back to the wide view.
c.ask('views.camera', {'camera': 'main', 'orbit': orbit([at(30, 34, 1.0, name='front right')], travel=0)})

# A walk through several viewpoints, once, resting at the last. The camera first glides to the first point over
# `travel`, and the walk begins there.
c.ask('views.camera', {'camera': 'main', 'orbit': orbit(
    [at(35, 14, 0.9, target={'robot': 'Lamp'}), at(80, 13, 0.85, target={'robot': 'Lamp'})], travel=7)})

# A slow drift that never stops reading as alive: a long travel between two close viewpoints, round and round.
c.ask('views.camera', {'camera': 'main', 'orbit': orbit([at(122, 22, 0.8), at(104, 22, 0.8)], travel=60, loop=True, repeat='forever')})

# A cinematic shot, expanded by the console into an orbit fitted to what is on the bench.
c.ask('views.camera', {'camera': 'main', 'shot': {'shot': 'arc', 'subject': 'Lamp', 'framing': 'close', 'arc': 120}})

# A preset by its name; and the view of a station camera that stands on the bench, wherever an arm carries it.
c.ask('views.camera', {'orbit': 'overhead'})
c.ask('views.camera', {'camera': 'wrist', 'through': 'Camera 1'})
```

- `azimuth` 0 is the front, positive to the right; `elevation` 0 is level, 90 from above; `distance` is a multiple
  of the distance at which everything the target reaches just fits (1 holds it all, 0.7 crops the corners, 0.5 is
  close).
- `target` is `{'robot': label}` (the camera follows that robot's box), with `'link'` one of its links, or
  `{'at': {'x', 'y', 'z'}}` in metres in the bench's frame; left out, the middle of the bench. When two things
  should share the frame, aim at a point between them rather than at either.
- **Read the answer's `problems`.** A target that names no robot of the bench is taken and looks at the middle of
  the bench; the answer is ok and says so there. A misspelt field of an orbit is named there too.
- `lens` narrows the view (40 is a mild telephoto that flattens a busy bench; the default is wider).
- Nothing keeps a camera clear of what stands between two targets: a walk has cut through a camera stand. Try a
  walk with pictures before relying on it.
- Setting an orbit that is the same as the present one changes nothing, and the answer says so with no receipt.
- `views.visibility {view, samples}` tells what a view keeps in frame over its orbit, without a picture.
  `cockpit.py shot FILE --panel bench` (or `--panel "bench close"`) is a picture of one view alone.
- The receipt's `doneAtMs` is when the glide to the first point arrives, and `c.done()` waits for it. The walk on
  from there is not waited for: wait its own length (`travel` times the points after the first, plus the dwells).

## What the bench is taken to be

`bench.describe` says, one site at a time, what each robot and camera is taken to be and where it stands, in a
sentence each ("on the bench at x 0.40 m … facing towards the operator"); in full, where each fact came from
(`origins`), what each thing is made of and every link's frame. Check a change by reading it and by the picture.

```python
# A camera that is really mounted on an arm's gripper: on that robot's link, offset and turned.
c.ask('bench.place', {'thing': 'Camera 1', 'on': 'ElRobot follower', 'link': 'Gripper_Base_v1_1',
                      'at': {'x': 0.04, 'y': 0.02, 'z': 0}, 'up': {'x': 1, 'y': 0, 'z': 0}, 'front': {'x': 0, 'y': 1, 'z': 0}})

# A robot standing somewhere else on the bench, turned.
c.ask('bench.place', {'thing': 'ElRobot follower', 'at': {'x': 0.4, 'y': 0, 'z': -0.35}, 'front': {'x': -0.664, 'y': 0, 'z': -0.747}})

# What a thing is: its label, and for a robot its model and role (say so to whoever watches when it is a stand-in).
c.ask('bench.set', {'thing': 'bus:5A00000001|/dev/ttyACM0', 'model': 'elrobot', 'label': 'ElRobot (virtual)'})

# What it is made of, a part a call.
c.ask('bench.paint', {'thing': 'Lamp', 'part': 'body', 'baseColor': '#f26b1d'})

c.ask('bench.place', {'thing': 'ElRobot follower'})      # naming the thing alone takes its place back
c.ask('bench.remove', {'thing': 'Lamp'})                 # everything said of one thing; bench.reset, of the site's bench
```

- A place is said whole: what a call leaves out is the default, not what was said before. Link names come from
  `bench.describe {'robot': …}`; a link the robot has not is refused with the ones it has.
- A thing renamed with `bench.set` is called by its new label from the next call on, in targets and lanes too.
- What is said of a bench is kept with the profile (unlike layouts), so it outlives a restart: go back before you
  leave (`c.back(began)` puts each site's bench back as well).
- The model is a claim about the real bench. When you are not sure which arm a camera is on or which way a robot
  faces, find out (the `cockpit-motion` skill has the test) instead of making the picture look plausible.

## Panels made on the way

A kind is a small panel described as data: which signals each part shows. It is placed like any other component.

```python
c.ask('component.define', {
    'name': 'arm-joints', 'of': 'robot', 'title': '$label · joints',
    'what': "One arm's joints live: where each servo is, and the temperature it reports",
    'min': {'w': 300, 'h': 190},
    'parts': {'row': [
        {'bars':  {'bus': '$key', 'field': 'position', 'min': 0, 'max': 4095}, 'weight': 1.5},
        {'table': {'bus': '$key', 'field': 'temperature'}, 'weight': 1}]}})
c.ask('layout.place', {'kind': 'arm-joints', 'key': 'Lamp', 'beside': 'timeline', 'side': 'above'})
```

- `of: robot` makes a kind that is placed once per robot; `$key` and `$label` stand for the robot it is placed for.
  `of: nothing` is a panel on its own, with `readout` parts naming signals by id.
- Parts are `readout` (one number), `bars` and `table`; fields are position, place, goal, speed, current, voltage
  and temperature. Nothing in a kind is code. A row is 24 px: give the kind a `min` that fits its robot's joints.
- Kinds are lost at a restart, and `library.list` prints them in another shape than `define` takes. Keep each
  definition in a file of your own (a Python dict or JSON) and define from it; `snapshot.py` is the fallback.
- `component.remove {'name': …}` takes one out; it is refused while the layout places it.

## Lanes

The `signals` component shows up to eight lanes per site. A lane is any signal: a servo's reading or a number
from any queue the station publishes.

```python
JOINTS = ('base_yaw', 'shoulder', 'elbow', 'wrist', 'head_roll')        # as `cockpit.py keys` names them
c.ask('signals.pin', {'only': True, 'signals':
    [{'robot': 'Lamp', 'joint': j} for j in JOINTS] + [{'robot': 'Lamp', 'joint': 'shoulder', 'field': 'current'}]})
c.ask('signals.pin', {'signal': 'Lamp elbow · current'})                # or by the name its lane shows

# Any other signal by its id; console.describe in full lists them with their last, least and most values.
cpu = [s['id'] for s in c.site_of()['signals'] if s['path'].startswith('data.cpu[')]
c.ask('signals.pin', {'signals': cpu[:4], 'only': True})

c.ask('signals.unpin')                                                   # the lanes are the console's choice again
```

- `only: True` replaces the lanes with these, in this order: the way to make the lanes tell the story of what is
  about to happen (the joints that will move, before they move).
- A site nobody has pinned a lane of shows the four signals that move most, which is why lanes "change on their
  own" after a restart. Pinning one keeps those beside it as said from then on; the receipt says so.
- A lane's trace shows the window's history, so a moment gone to with `sites.seek` shows on the lanes too.

## A second station

```python
c.ask('sites.add', {'address': 'bench-b.lan'})           # no command is sent to the station; a person was asked first
second = 'bench-b-lan'                                   # the receipt names the new site: changed[].site
c.keep_trying('layout.place', {'kind': 'bench', 'beside': 'bench', 'side': 'right'}, site=second)   # still connecting for a moment
c.wait_sampled([second])                                 # before signals.history or a seek on it
```

- Adding and removing sites is the person's decision; ask, and say afterwards that the site is still attached
  (sites are kept across restarts, and going back does not take one out).
- Read `console.describe` before `sites.add`: adding an address that is attached makes a duplicate (`…-2`). To
  take one away, name it as the site of the call: `cockpit.py --site bench-b-lan-2 sites.remove`.
- Each site has its own bench, cameras, lanes and Motion switch. A site taken out and attached again has Motion
  off: only the person turns it on again.
- The `recordings` kind shows several sites' recordings on one band and one clock.

## Finding a moment and going to it

```python
c.wait_sampled()                                         # signals.history is refused while the history is sampled
said = c.ask('signals.history', {'robot': 'Lamp', 'joint': 'wrist', 'ago': 600})['words']   # a sentence a signal
full = c.ask('signals.history', {'robot': 'Lamp', 'joint': 'wrist', 'ago': 600, 'detail': 'full'})
change = full['signals'][0]['firstChange']               # {fromMs, toMs, fromFrame, toFrame, from, to, fromDeg, toDeg}
c.ask('sites.seek', {'toMs': change['toMs']})            # every site; {'sites': [id]} for some; {'ago': 30} for "30 s ago"
...
c.ask('sites.live')                                      # follow the stations again
```

- With nothing said of a stretch it reads the whole recording at 30 moments; `ago` reads the last seconds, as
  `fromMs`/`toMs` read a stretch. A joint's position comes in ticks and in degrees by the description.
- Narrow a change by asking again with `fromFrame` / `toFrame` from `firstChange` (or `lastChange`, or one of
  `steps`), until its `framesApart` is 1.
- A station may keep a queue for less time than its recording: values come back null for the part that is gone,
  and `recorded` says from which frame the signal is there. That is the station's retention, not a failed read.
- The moment to show is `toMs` or `ago`. `atMs` is another thing: when a change is to be made (below).
- A camera panel shows the recorded frame where the station still has it; `console.describe {'camera': …}` says
  "a recorded frame" or "live". `cockpit.py shot --panel "Camera 1"` is the frame itself, at its own size.
- Go back to live before you leave: a paused console looks broken to the next person.

## Landing changes on a beat

You are slow between calls. To have changes land a second apart, or together, ask for each ahead of time:

```python
now = c.call('console.describe', {'detail': 'problems'})['console']['nowMs']     # the console's clock, in any answer
c.call('layout.set', LOOK, at_ms=now + 5000)
c.call('views.camera', {'camera': 'main', 'orbit': orbit([at(20, 15, 0.8, target={'robot': 'Lamp'})], travel=4)}, at_ms=now + 6000)
c.done(timeout=20)                                       # until nothing is held and the last change made is at rest
print(c.ask('console.changes', {'since': began})['words'])        # what became of each, and how late it was made
```

- A held call answers `waiting`, with no receipt, and is checked only at its moment: a refusal then is an entry in
  `console.changes` that altered nothing, with why. At most 32 are held, each at most 10 minutes ahead.
- Nothing that sends a command to a station can be held: `servos.*`, `lamps.light`, `cameras.format` and
  `dogzilla.*` refuse `atMs`. Motion is made when it is asked, or not at all.
- `c.back()` drops every held change unmade.

## A sequence of states

For a demonstration, write each state as data and try them all before performing them:

```python
# states.py
from cockpit import at, orbit, weighted
TARGET = {'robot': 'Lamp'}
TRAVEL = 0                                               # 0 while trying: each picture judges where a move ends
STATES = [
    # (name, [(method, params) or (site, method, params), ...], seconds to let the screen move)
    ('home',  [('layout.set', HOME), ('views.camera', {'camera': 'main', 'orbit': orbit([at(30, 34, 1.0)], travel=TRAVEL)})], 1.5),
    ('look',  [('layout.set', LOOK)], 1.5),
    ('close', [('views.camera', {'camera': 'main', 'orbit': orbit([at(20, 15, 0.8, target=TARGET)], travel=TRAVEL)})], 1.0),
]
```

```bash
python3 scripts/try_states.py states.py out/ --profile "$PROFILE" --back        # every state, a picture each, then back
python3 scripts/try_states.py states.py out/ home close --profile "$PROFILE"    # only these (states build on each other)
```

Try with `TRAVEL = 0` (you are judging where each move ends, not the move) and read every picture; a refusal and
anything a call could not do are printed beside it. Nothing in this skill performs a STATES file: a performance is
a script of its own (for a recording, the `cockpit-demo-video` skill's take), and it should import these same
states and change only `TRAVEL`, so that what was checked is what runs.

## Has it reached the screen?

- Every answer says so: `console: {change, drawn}`, the latest change and the one the screen has drawn. `c.done()`
  waits until they meet and the screen rests.
- `cockpit.py shot FILE` after a change waits up to 3 s for it, and its caption says which change the picture shows.
- `changed.py BEFORE AFTER OUT.jpg` prints the regions that differ between two pictures and outlines them. Useful
  when an answer says ok and you cannot see what moved; when two camera panels must be told apart (turn one wrist a
  little: only the camera on that arm changes); and to notice a view that draws nothing (no difference where a
  glide should have changed everything).
- Where the drawing itself is failing (a lost graphics device, a frame that threw), `console.wait` answers at once
  with `done: false` and `failing`, and a picture's caption says the same: the picture may then be blank.

## Going back

```python
print(c.back(began)['words'])        # console.restore: the arrangement as it stood after change `began`
```

- It puts back the panels, the kinds defined on the way, and each site's bench, view cameras, lanes and timeline;
  the receipt lists each, with whose change altered it. A person's changes since go back with yours: tell them.
- It does not put back which sites are attached, Motion, or where any servo is.
- It is a change with its own number, so going back to the number before it undoes the going back.
- The list of changes is the console's memory: a restart empties it. Across a restart, `snapshot.py save` before
  and `snapshot.py restore` after.
