---
name: cockpit-agent
description: Operate a running NormaCore Cockpit console over its agent link - arrange its layout, frame the 3D bench views and cameras, define panels, pin signal lanes, attach stations, seek through a recording, and check every change in the console's own screenshot. Use this whenever the task is to drive, arrange, script, demonstrate or inspect the console itself rather than edit its source - whenever agent.json, scripts/agent.mjs, the console's MCP server, a "site", a "bench", a "lane" or a layout tree comes up, when the console has to be started or restarted for an agent, and before using cockpit-motion or cockpit-demo-video, which both build on this one.
---

# Driving the Cockpit console

The console (this package, started as an app) lets an agent do what a person does at its window: arrange it, point
its cameras, read its stations. It explains itself well. This skill is the practice around that: how to connect
without stepping on anyone, how to leave things as you found them, the scripts that every session ended up
rewriting, and the traps that cost hours the first time.

## Read the console's own guide first

The console serves a full guide to its methods, generated from the build that is running, so it is never out of
date. Its address is the `guide` field of `agent.json` in the console's profile folder, and `agent.describe`
returns every method with its parameters. Read the guide before you call anything; read "Moving servos" in it
before you move anything. This skill does not repeat it.

```bash
python3 scripts/cockpit.py --profile "$PROFILE" agent.describe        # every method, as this build has it
python3 scripts/cockpit.py --profile "$PROFILE" keys                  # every site: robots, cameras, lanes, views
```

(Paths in this file are relative to this skill's folder.)

## Which console, and its profile

Every console keeps its state in a profile folder, and `$PROFILE` above is that folder. Find out first which
console you are to drive:

- **The person's own console**: started from the app as usual, its profile is the app's default folder
  (`~/Library/Application Support/<package name>` on macOS, the name being `package.json`'s; `cockpit.py` uses it
  when no `--profile` is given). Arrange it only as asked, and put it back.
- **A console of your own for trying things**: `scripts/launch.sh SOME_FOLDER` starts the packaged app on that
  folder. Build it first if `release/` holds no app (`npm run package:dir` in the package). A new profile has no
  site: attaching one (`sites.add`) needs a station address from the person who runs that station.

If `agent.json` is missing from the folder, no console is running on it.

## Words

| | |
|---|---|
| site | one station the console is attached to, by its address; most calls go to one site |
| bench | the 3D model of a site's robots and cameras, and the `bench` component that draws it; its settings (models, places, materials) are kept with the profile |
| view | a bench component on screen, looking through a named camera (`main` by default) |
| lane | a signal pinned to the timeline at the bottom; each site has room for a few |
| kind | a type of component a layout can place (`bench`, `camera`, `signals`, …); `component.define` makes new ones from existing parts |
| Motion | each site's switch, in the Motion panel, that lets servos be moved at all; a person's alone, off after every start |

## Ground rules

The console usually belongs to a person who is using it, and its stations are real benches with other people at
them. So:

- **Leave it as you found it.** Save the console's state before the first change and put it back at the end
  (`scripts/snapshot.py`). The layout, cameras, lanes and panels live in the console's memory only; nobody else
  has a copy.
- **Sites and Motion are the person's.** Do not add or remove a site unless asked. Never turn Motion on: only a
  person does that, in the console's Motion panel. Anything that moves a servo is the `cockpit-motion` skill.
- **Experiment on a profile of your own.** A console started without `COCKPIT_USER_DATA` shares one profile, one
  lock and one saved state with every other console on the machine, including a developer's. `scripts/launch.sh`
  starts the packaged app on a folder you name, and only ever quits the console on that folder.
- **Name things by their labels, never by keys written down.** Keys (`bus:5A00000001|/dev/ttyACM0`,
  `camera:/…/usbvideo/…`) belong to one station and change when a cable moves. `Console.robot('lamp')['key']`
  finds them when the script runs.
- **Believe the picture, not the answer.** `ok: true` says the call was understood. Only the screenshot says the
  screen is right. Look at it yourself after every change that matters.
- **Do not put a station's hostname, serials or the link's token into anything that leaves the machine**, a
  commit included. `agent.json` and the guide URL hold the token: whoever has it can arrange the console and, where
  Motion is on, move servos.

## Connecting

The link is HTTP on this machine. `agent.json` in the profile holds its address and token, and is rewritten on
every start.

| | |
|---|---|
| `scripts/launch.sh PROFILE [--restart] [--sampled] [--window WxH+X+Y]` | start (or restart) the packaged app on a profile and wait until it answers; macOS |
| `scripts/cockpit.py METHOD [JSON]` | one call, the answer as one line of JSON, exit 1 on a refusal |
| `scripts/cockpit.py keys` / `wait [--sampled]` / `shot FILE` / `blank` | what is there; wait for the link (and the history); the console's own picture; whether the canvas draws at all |
| `from cockpit import Console, at, orbit, weighted` | the same from Python, plus `robot()`, `camera()`, `bus()`, `keep_trying()`, `wait_sampled()` |
| `node <package>/scripts/agent.mjs …` (the package's own CLI) | fine for a call by hand; pass `--raw`, or text follows the JSON |
| MCP (`node <package>/scripts/agent.mjs mcp-config`) | when the agent should have the console as tools; note `layout_set` wraps its tree in `"tree"`, `/rpc` does not |

A restart is not free: Motion goes off, and the layout, named cameras, lanes and defined kinds are all gone (only
sites, bench settings and the window's place are kept). The history is sampled again, which takes 15 to 95 seconds
during which the timeline says "sampling history", `signals.history` is refused and a seek does nothing useful.
`launch.sh --sampled` waits that out.

## The working loop

1. **Read**: `keys`, then `layout.get`, `views.list`, and `bench.describe` for each site you will touch.
2. **Save**: `python3 scripts/snapshot.py save DIR --profile "$PROFILE"`.
3. **Change one thing**, then **look**: `cockpit.py shot FILE` and read the picture. When you need to know what a
   call really changed, take a picture before and after and run `scripts/changed.py BEFORE AFTER OUT.jpg`.
4. **For a sequence** (a demonstration, a recording), write the states down and try each one first:
   `scripts/try_states.py STATES.py OUT_DIR` sends each state's calls and takes its picture. Fix what looks wrong
   in the pictures before anything is performed for real.
5. **Restore**: `python3 scripts/snapshot.py restore DIR --profile "$PROFILE"` (add `--bench` if you changed
   what the bench is taken to be), then look once more.
6. **Tell the person** what you changed, what you put back, and anything left different (a site added, Motion
   off after a restart).

## What is easy to get wrong

Each of these was met for real. The ones that are bugs are in `references/known-issues.md` with how to tell when
they are fixed; do not keep a workaround alive longer than its bug.

- **A site that was just added is not known for a moment.** Calls that name it are refused for a fraction of a
  second after `sites.add`. `Console.keep_trying()` asks again until it is taken. And `sites.add` of an address
  that is already attached makes a second site (`…-2`): read `console.describe` first.
- **Calls about a bench go to one site.** Pass the site (`--site`, or `Console(site=…)`, by id or label); left
  out, it is the first site, which is rarely the one you meant once there are two.
- **A refusal carries its reasons.** `error.message` is one sentence and `error.problems` lists what was wrong;
  `Refused` prints both. Read them: they usually name the allowed values.
- **An orbit's points take names by keyword.** `at(azimuth, elevation, distance, target=…, name=…, lens=…)`. A
  target naming a robot that is not on the bench is accepted without a word and looks at the middle of the bench.
- **A walk between several points needs a dwell above zero**, or the camera never leaves the first
  (`orbit()` sees to it). One point with `travel: 4` is a four-second glide to it; `travel: 0` is a cut.
- **`screenshot` waits up to three seconds for the screen to settle.** That is what you want after a change, and
  wrong while a camera glides: pass `settle=False` (`shot --no-settle`) then. For frames of something moving,
  record the screen instead.
- **Never take a bench out of the layout and bring it back under the same key** (a restore does exactly this if
  the bench was out when you restore: `snapshot.py restore` warns first). After about a minute off screen
  a 3D view comes back broken and blanks the whole canvas, lanes and timeline included, while the console still
  reports that all is well. Shrink a bench you will need again instead of removing it, or bring it back under a
  key never used before. If the canvas goes blank, take that bench out (the rest returns) and place it under a new
  key. `shot` and `try_states.py` say so when the canvas is blank; `cockpit.py blank` asks.
- **A robot can stay a flat tile, and the `robot` kind can stay empty**, depending on whether its site's bench was
  on screen when the robot first appeared (known issues). Before anything that must look right, such as a
  recording, start the console fresh, restore, and look.
- **What `library.list` prints for a defined kind is not what `component.define` takes.** `snapshot.py` converts
  (`part_as_defined`). Keep your own definitions in a file and define from that.
- **A layout that places a kind is refused once the kind is gone** (after a restart). Define kinds first, then set
  the layout; `snapshot.py restore` does it in that order.
- **`console.settle` and long waits**: the link itself gives up after 15 seconds on most calls, so ask for a
  settle of 12 seconds at most, and ask again if it is not settled.
- **The banner "N queues could not be read"** usually means the station has queue types this build has no decoder
  for. It is not a failure of your call.

## Reference files

- `references/recipes.md`: layout trees, cameras and shots, placing things on the bench, panels made on the way,
  lanes, a second station, finding a moment in the recording and going to it. Read the part you need.
- `references/known-issues.md`: the bugs behind the workarounds above, dated, each with its workaround and how to
  tell it is fixed.
- The docstring at the top of each script in `scripts/` says exactly what it takes.
