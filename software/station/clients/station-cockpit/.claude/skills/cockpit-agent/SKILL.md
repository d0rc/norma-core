---
name: cockpit-agent
description: Operate a running NormaCore Cockpit console over its agent link - arrange its layout, frame the 3D bench views and cameras, define panels, pin signal lanes, attach stations, seek through a recording, and check every change in the console's own screenshot. Use this whenever the task is to drive, arrange, script, demonstrate or inspect the console itself rather than edit its source - whenever agent.json, /mcp.md, scripts/agent.mjs, the console's MCP server, a "site", a "bench", a "lane" or a layout tree comes up, when the console has to be started, restarted or quit for an agent, and before using cockpit-motion or cockpit-demo-video, which both build on this one.
---

# Driving the Cockpit console

The console (this package, started as an app) lets an agent do what a person does at its window: arrange it, point
its cameras, read its stations. It explains itself well. This skill is the practice around that: how to connect
without stepping on anyone, how to leave things as you found them, the scripts that every session ended up
rewriting, and the traps that cost hours the first time.

## Read the console's own guide first

The console serves a full guide to its methods, generated from the build that is running, so it is never out of
date. It is at `/mcp.md` on the link's address (the `url` of `agent.json` in the console's profile folder), and
that page holds no key. Read it before you call anything; read "Moving servos" in it before you move anything.
This skill does not repeat it.

```bash
curl -s "$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['url'])" "$PROFILE/agent.json")/mcp.md"
python3 scripts/cockpit.py --profile "$PROFILE" keys                  # every site: robots, joints, cameras, lanes, views
python3 scripts/cockpit.py --profile "$PROFILE" console.describe      # how it stands, and what is wrong, in words
```

(Paths in this file are relative to this skill's folder.)

## Which console, and its profile

Every console keeps its state in a profile folder, and `$PROFILE` above is that folder. Find out first which
console you are to drive:

- **The person's own console**: started from the app as usual, its profile is the app's default folder
  (`~/Library/Application Support/<package name>` on macOS, the name being `package.json`'s; `cockpit.py` uses it
  when no `--profile` is given). Arrange it only as asked, and put it back.
- **A console of your own for trying things**: `scripts/launch.sh SOME_FOLDER` starts the packaged app on that
  folder, and `scripts/launch.sh SOME_FOLDER --quit` puts it away. Build it first if `release/` holds no app
  (`npm run package:dir` in the package). A new profile has no site: attaching one (`sites.add`) needs a station
  address from the person who runs that station.

If `agent.json` is missing from the folder, no console is running on it. A console whose window was closed is
still running: closing hides it into the menu bar, where it keeps answering the link until someone chooses Quit
there. So a hidden console is not a stopped one, and one of your own has to be quit, not closed.

## Words

| | |
|---|---|
| site | one station the console is attached to, by its address; most calls go to one site |
| bench | the 3D model of a site's robots and cameras, and the `bench` component that draws it; what was said of it (models, places, materials) is kept with the profile |
| view | a bench component on screen, looking through a named camera (`main` by default) |
| lane | a signal pinned to the timeline at the bottom; each site has room for a few |
| kind | a type of component a layout can place (`bench`, `camera`, `signals`, …); `component.define` makes new ones from existing parts |
| change | anything that alters what the console shows, numbered from 1 in the order made, whoever made it; a call that makes one answers its receipt |
| Motion | each site's switch, in the Motion panel, that lets commands go to its station at all; a person's alone, off after every start |

## Ground rules

The console usually belongs to a person who is using it, and its stations are real benches with other people at
them. So:

- **Leave it as you found it.** Read the latest change's number before your first change (`cockpit.py change`) and
  go back to it at the end (`cockpit.py back N`). That puts back the panels, kinds, benches, cameras, lanes and
  timelines, a person's changes since included, so read what it says it put back and tell the person. The
  arrangement lives in the console's memory only: before a restart, `scripts/snapshot.py save`.
- **Sites and Motion are the person's.** Do not add or remove a site unless asked. Never turn Motion on: only a
  person does that, in the console's Motion panel. Anything that sends a command to a station stands behind it:
  moving a servo (the `cockpit-motion` skill), and also `lamps.light`, `cameras.format` and `dogzilla.*`. Those
  change a real bench, so they are the person's to ask for, never a thing to try.
- **Experiment on a profile of your own.** A console started without `COCKPIT_USER_DATA` shares one profile, one
  lock and one saved state with every other console on the machine, including a developer's. `scripts/launch.sh`
  starts the packaged app on a folder you name, and only ever quits the console on that folder.
- **Name things as the screen does.** A call takes a robot or a station camera by its label (`"Lamp"`,
  `"Camera 1"`), a joint by its name (`"shoulder"`), a panel by its name or title. Keys
  (`bus:5A00000001|/dev/ttyACM0`, `camera:/…/usbvideo/…`) belong to one station and change when a cable moves:
  do not write them down. Where a script does need one, `Console.robot('lamp')['key']` finds it when it runs.
- **Say who is calling.** The tray shows the person who is driving their console. `Console(caller='my-script')`
  and the `X-Cockpit-Caller` header name you; an MCP client is named by its `clientInfo`.
- **Believe the picture, not the answer.** A receipt says the change was made, and `problems` beside it what could
  not be done. Only the screenshot says the screen is right. Look at it yourself after every change that matters.
- **Do not put a station's hostname, serials or the link's token into anything that leaves the machine**, a
  commit included. `agent.json` and its `guide` address hold the token: whoever has it can arrange the console
  and, where Motion is on, move servos. `/mcp.md` holds none and is the address to hand on.

## Connecting

The link is HTTP on this machine. `agent.json` in the profile holds its address and token, and is rewritten on
every start. The port is 47632 unless that is taken or `COCKPIT_AGENT_PORT` says otherwise: read it, never assume it.

| | |
|---|---|
| `scripts/launch.sh PROFILE [--restart \| --quit] [--sampled] [--window WxH+X+Y] [--port N]` | start, restart or quit the packaged app on a profile, and wait until it answers; macOS |
| `scripts/cockpit.py METHOD [JSON] [--full] [--site S]` | one call, the answer as one line of JSON, exit 1 on a refusal |
| `scripts/cockpit.py keys` / `wait [--sampled]` / `shot FILE [--panel NAME]` / `change` / `back N` | what is there; wait for the link (and the history); the console's own picture, of the window or one panel; the number to go back to; going back |
| `from cockpit import Console, at, orbit, weighted` | the same from Python: `ask()`, `full()`, `done()`, `back()`, `screenshot()`, `robot()`, `camera()`, `bus()`, `keep_trying()`, `wait_sampled()` |
| `node <package>/scripts/agent.mjs …` (the package's own CLI) | fine for a call by hand, with `--site`, `--at`/`--in` and `screenshot --panel`; pass `--raw`, or words follow the JSON |
| MCP (`node <package>/scripts/agent.mjs mcp-config`) | when the agent should have the console as tools; note `layout_set` wraps its tree in `"tree"`, `/rpc` does not |

What travels where on `/rpc`: `site` and `atMs` stand beside `params`, never inside (a call with either inside is
refused, and says so). `Console.call(method, params, site=…, at_ms=…)` puts them there.

Every read answers a few lines of words and only what a next call names. That is right for reading yourself and
wrong for a script that needs a field: ask `{"detail": "full"}` (`cockpit.py … --full`, `Console.full(method)`),
narrowed where you can (`{"robot": "Lamp", "detail": "full"}`).

A restart is not free: Motion goes off, and the layout, named cameras, lanes, defined kinds and the list of changes
are all gone (only the sites, what was said of each bench and the window's place are kept). The history is sampled
again, during which the timeline says "sampling history", `signals.history` is refused and a seek finds no moment.
`launch.sh --sampled` waits that out.

## The working loop

1. **Read**: `console.describe` (its last lines say what is wrong), `keys`, then `layout.get`, `views.list`, and
   `bench.describe` for each site you will touch.
2. **Note where you began**: `python3 scripts/cockpit.py --profile "$PROFILE" change`.
3. **Change one thing**, read its receipt and any `problems`, then **look**: `cockpit.py shot FILE`, or
   `shot FILE --panel bench` for one panel at its full size, and read the picture. When you need to know what a
   call really changed, take a picture before and after and run `scripts/changed.py BEFORE AFTER OUT.jpg`.
   `console.changes {"since": N}` lists what was changed since, by whom: a person may have moved things while you
   looked away.
4. **For a sequence** (a demonstration, a recording), write the states down and try each one first:
   `scripts/try_states.py STATES.py OUT_DIR --back` sends each state's calls and takes its picture. Fix what looks
   wrong in the pictures before anything is performed for real.
5. **Go back**: `python3 scripts/cockpit.py --profile "$PROFILE" back N`, then look once more.
6. **Tell the person** what you changed, what you put back (theirs too, if the receipt says so), and anything left
   different: a site added, Motion off after a restart.

## What is easy to get wrong

Each of these was met for real. The ones that are bugs are in `references/known-issues.md` with how to tell when
they are fixed; do not keep a workaround alive longer than its bug.

- **`sites.add` of an address that is already attached makes a second site** (`…-2`): read `console.describe`
  first. A site that was just added is still connecting; a call that needs its robots may be refused for a moment,
  and `Console.keep_trying()` asks again until it is taken.
- **Calls about a bench go to one site.** Pass the site (`--site`, or `Console(site=…)`, by id or label); left
  out, it is the first site, which is rarely the one you meant once there are two.
- **A refusal carries its reasons, and so can a yes.** `error.message` is one sentence and `error.problems` lists
  what was wrong; `Refused` prints both. An answer that is ok may carry `problems` too: an orbit point aimed at a
  robot the bench has not is taken, looks at the middle of the bench, and says so there. Read them.
- **An orbit's own defaults are a slideshow** (8 s at each point, round and round for good). `orbit(points,
  travel=…)` makes one that walks once and rests at its end; `at(azimuth, elevation, distance, target=…, name=…,
  lens=…)` makes a point. One point with `travel=4` is a four-second glide to it; `travel=0` is a cut.
- **`console.wait` does not wait for a walking camera.** It waits for the glide to an orbit's first point and for
  the screen to be at rest; the walk on from there may go on for good. For that, wait the walk's own length.
  `Console.done()` is `console.wait`; the answer's `done` is false with what is `still` moving when time ran out.
- **`screenshot` waits up to three seconds for the latest change.** That is what you want after a change, and
  wrong while a camera glides: pass `settle=False` (`shot --no-settle`) then. Its caption says which change the
  picture shows. For frames of something moving, record the screen instead.
- **Going back takes a person's changes with yours.** `console.restore` puts back everything altered since the
  number you give, and its receipt says whose each change was. It never puts back which sites are attached,
  Motion, or where a servo is. `{"to": 0}` is the console as it started, which is rarely where you began.
- **What `library.list` prints for a defined kind is not what `component.define` takes.** `snapshot.py` converts
  (`part_as_defined`). Keep your own definitions in a file and define from that.
- **A layout that places a kind is refused once the kind is gone** (after a restart). Define kinds first, then set
  the layout; `snapshot.py restore` does it in that order.
- **Over `/rpc`, `layout.set` takes the tree itself**, not `{"tree": …}` as the MCP tool does and `layout.get` in
  full returns: pass `answer['tree']`.
- **A notice that a station sends queues this build cannot decode** is about the station's version, not your call.
  `console.describe` says the same in what is wrong.

## Reference files

- `references/recipes.md`: layout trees and the verbs that change one, cameras and shots, placing things on the
  bench, panels made on the way, lanes, a second station, finding a moment in the recording and going to it,
  landing changes on a beat. Read the part you need.
- `references/known-issues.md`: the bugs behind the workarounds above, dated, each with its workaround and how to
  tell it is fixed.
- The docstring at the top of each script in `scripts/` says exactly what it takes.
