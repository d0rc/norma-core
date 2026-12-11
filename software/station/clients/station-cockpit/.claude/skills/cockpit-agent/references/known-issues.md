# Known issues behind the workarounds

Seen on 2026-12-03, on the `cockpit/foundation` branch at 4a8f8b1 (packaged, macOS). Every entry says how to tell
it is fixed. Check before you rely on a workaround: a workaround kept after its bug is gone is its own bug, and when
you find one fixed, delete its entry here and the line that mentions it in SKILL.md.

Issues that concern moving servos are in the `cockpit-motion` skill's `references/known-issues.md`.

## 3D views

| What happens | Work around it | Fixed when |
|---|---|---|
| **A bench view that comes back blanks the whole canvas.** A `bench` taken out of the layout for more than about a minute and placed again under the same key (the unkeyed one included) leaves nothing drawn under the top bar: no views, no lanes, no timeline. `console.settle` still says settled. Reproduced on purpose (out for 100 s, back: blank). The same thing happens to the first site's bench after only a second site's was shown for a while. By reading: the renderer frees a hidden view's camera buffer after 60 to 90 s while the view's recorded drawing still points at it. | Keep every bench you will need in the layout the whole time (give it a small weight instead of removing it), or bring it back under a key never used before (`{'kind': 'bench', 'key': 'bench-2', …}`; its view is then called by that key). If the canvas is blank: take that bench out of the layout (everything else comes back at once) and place it under a new key. `cockpit.py shot` and `try_states.py` say "THE CANVAS IS BLANK"; `cockpit.py blank` asks. A restart also clears it. | A bench out of the layout for two minutes comes back drawn under its old key. |
| Two bench views of one site at once are fine, also with `frustums: "all"` (tried). An earlier "second view blanks the canvas" was the row above. | - | - |
| The `robot` kind (one robot on its own) draws nothing when its site's bench was in the layout when the robot was first described, which the default layout sees to. By reading: bench or tile is decided once per robot and never again. | A second bench view under a new key whose camera targets that robot at distance 0.5. | `{'kind': 'robot', 'key': key}` beside a bench shows the robot. |
| The other side of the same decision: a robot first described while its site's bench was not in the layout stays a flat tile on the bench for good. | Put the site's bench in the layout before the robot gets its model (before `sites.add` settles, or before `bench.apply … model`); or, with the person's agreement (sites are theirs), remove and add the site again. | A bench added later shows the robot's model. |
| An orbit of several points with `dwell: 0` holds its first point for good. It is written that way on purpose, but 0 is accepted without a word. | A dwell above zero (`orbit()` uses 0.05). | A two-point orbit with `dwell: 0` walks, or is refused with the reason. |
| A walk's clock starts together with the glide into it, so a first point the camera is not at yet is passed by. | Make the first point the present view. | The camera rests at the first point for its dwell after gliding to it. |
| A target that names no robot on the bench silently becomes the middle of the bench (see also "State and the link"); and nothing keeps a camera clear of what stands between two targets. | Keys from `Console.robot()`; try walks with pictures. | An unknown target is named in the answer. |
| `screenshot` (and `console.settle`) wait out the glide into a new orbit, up to 3 s a picture. | `shot --no-settle` while a camera moves. | After an orbit with a long travel, `console.settle` answers at once. |
| After many hours, five robots drew blank where four drew; Reload did not help, a restart did. Not understood: outside the page (a lost graphics device, by reading), and the console reports nothing. | Restart (`snapshot.py save`, `launch.sh --restart --sampled`, `snapshot.py restore`). Start fresh before anything that must look right. | The console says when its graphics device is lost, and recovers. |

## State and the link

| What happens | Work around it | Fixed when |
|---|---|---|
| A restart loses the layout, named cameras, pinned lanes and defined kinds (sites, bench settings and the window's place are kept). | `snapshot.py save` before, `restore` after. | After a restart `layout.get` says `default: false` and `library.list` still has the defined kinds. |
| `library.list` prints a defined kind's parts as `{kind, options}`; `component.define` takes `{kind: options}`, and other field names differ too. | `snapshot.py`'s `definition()`; keep your own definitions in a file. | A kind from `library.list` can be passed back to `component.define` unchanged. |
| Over `/rpc`, `layout.set` refuses `{"tree": …}`, which is what `layout.get` returns. | Pass `answer['tree']`. | `layout.set(layout.get())` is accepted. |
| In `layout.apply`, a bare kind name for `beside` is refused though the method's text allows it. | `{'kind': 'signals'}`. | `'beside': 'signals'` is accepted. |
| `sites.add` of an address that is already attached adds a second site (`…-2`), and it is kept across restarts. | Read `console.describe` first. To take the duplicate away, name it as the site of the call: `cockpit.py --site bench-a-lan-2 sites.remove` (a `Console(site=X)` sends X with every call, so `c.ask('sites.remove')` removes X). | The second add answers with the existing site. |
| `views.camera` accepts a target robot key that names no robot; the view looks at the middle of the bench. | Take keys from `Console.robot()`; pass `target` by keyword. | Such a target is refused, or the answer says so. |
| A field a method does not take is accepted in silence: `views.camera` with a made-up field answered ok and changed nothing (seen once). A misspelt field therefore looks like a call that worked. | Read the state back after a call that matters (`views.list`, `layout.get`), and take field names from the console's guide, not from memory. | A misspelt field is named in the answer. |
| `console.settle` takes a timeout up to 30 s, but the link gives up on the call after 15 s. | Ask for 12 s at most, and ask again (as SKILL.md says). | A 30 s settle answers. |
| While a site's history is sampled (15 to 95 s after it connects) `signals.history` is refused and `sites.seek` does nothing lasting; nothing lets you wait for it. | `cockpit.py wait --sampled` / `Console.wait_sampled()`. | `console.settle` can wait for the recording, or the seek is carried out when sampling ends. |
| After a seek the lanes fill over 7 to 9 s, and nothing says when. | Probe with `shot --no-settle` until the lane area is no longer dim. | `console.describe` says the window is still being read. |
| A thermal camera reports `showing: "recorded"` while paused even when the recorded frame could not be read; its panel then shows an error header over the last live picture. | Look at the picture; the station may no longer keep that frame. | `showing` is `recorded` only when the recorded frame is on screen. |
| The banner "N queues could not be read in the latest frame" stays up when the station publishes queue types this build cannot decode. | Ignore it for those; `console.describe` marks such queues `undecodable`. | No banner for undecodable queues. |
| A console whose page is not running answers nothing: every call times out after 15 s with no reason. Seen when the packaged binary was started directly from a shell instead of with `open` (cause unproven; an inherited `COCKPIT_DEV_URL` would do it). | `launch.sh` (`open -n --env COCKPIT_USER_DATA=…`). If calls time out, look at the window. | The link answers at once that the page cannot answer, and why. |
| A killed console leaves `agent.json` behind, pointing at nothing. | `launch.sh` removes it before starting; "no answer from the console" on every call means this. | - |

## The package's own CLI (`scripts/agent.mjs`)

| What happens | Work around it | Fixed when |
|---|---|---|
| It prints a sketch and problem lines after the JSON, so the output is not JSON. | `--raw`, or `cockpit.py`. | A documented `--json` gives one JSON document. |
| No timeout on any request: a console that never answers hangs the script. | `cockpit.py` (it has one per method). | `--timeout`. |
| `screenshot FILE` writes relative to where it was run, and cannot skip the settle wait. | Absolute paths; `cockpit.py shot --no-settle`. | - |
