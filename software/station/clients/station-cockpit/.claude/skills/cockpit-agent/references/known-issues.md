# Known issues behind the workarounds

As of 2026-12-11, on build 6d8ce55 (packaged, macOS), tried on two sample stations. Every entry says how it was
checked this time and how to tell it is fixed. Check before you rely on a workaround: a workaround kept after its
bug is gone is its own bug, and when you find one fixed, delete its entry here and the line that mentions it in
SKILL.md.

- **seen** means it was made to happen on this build.
- **read** means the code of this build still does it, and it was not made to happen.
- **carried** means it was seen on 2026-12-03 (at 4a8f8b1) and could not be tried again: a sample station has a
  recording a few minutes long, keeps every frame and has no graphics trouble. Treat a carried entry as a thing to
  look out for, not as a fact about this build.

Issues that concern moving servos are in the `cockpit-motion` skill's `references/known-issues.md`.

## State and the link

| What happens | How it was checked | Work around it | Fixed when |
|---|---|---|---|
| A restart loses the layout, named cameras, each view's camera and frustums, pinned lanes, defined kinds and the list of changes `console.restore` goes back by. The sites, what was said of each bench and the window's place are kept; Motion comes back off. | seen | `snapshot.py save` before, `restore` after. | After a restart `layout.get` says the tree is as it was set and `library.list` still has the defined kinds. |
| `library.list` in full prints a defined kind's parts as `{kind, options}`; `component.define` takes `{kind: options}`, and other field names differ too (`keyed`/`of`, `least`/`min`, `kind`/`name`). | seen | `snapshot.py`'s `definition()`; keep your own definitions in a file. | A kind from `library.list` can be passed back to `component.define` unchanged. |
| `library.list` refuses a call that names a site (`"library.list" takes "detail"; not "site"`), where the other calls that are about no one site take it in silence. A script that sends its site with every call trips on it. | seen | `cockpit.py` and `Console` send that one method without a site. | `--site X library.list` answers. |
| `sites.add` of an address that is already attached adds a second site (`…-2`), and it is kept across restarts. | seen | Read `console.describe` first. To take the duplicate away, name it as the site of the call: `cockpit.py --site bench-a-lan-2 sites.remove` (a `Console(site=X)` sends X with every call, so `c.ask('sites.remove')` removes X). | The second add answers with the existing site. |
| While a site's history is sampled (it starts when the site connects, and took 15 to 95 s on a day-long recording) `signals.history` is refused, with words that name `extentKnown`, and a seek finds no moment. `console.wait` does not wait for it. | read; on a sample station sampling ends within a second | `cockpit.py wait --sampled` / `Console.wait_sampled()`. | `console.wait` can wait for the recording, or the seek is carried out when sampling ends. |
| After a seek on a long recording the lanes filled over 7 to 9 s, and nothing said when. | carried; on a sample station `console.wait` after a seek answers done at once, with the lanes drawn | Take `shot --no-settle` until the lane area is no longer dim (`changed.py` between two pictures tells). | `console.wait` after a seek answers only when the window has been read. |
| A thermal camera paused on a moment whose frame the station no longer kept reported a recorded frame while its panel showed an error over the last live picture. | carried; a sample station keeps every frame | Look at the picture: `shot --panel "Thermal 1"`. | `console.describe {"camera": …}` says a recorded frame only when it is on screen. |
| A console whose page does not answer makes every call wait its whole time and then says "the console did not answer in N seconds", with no reason. An inherited `COCKPIT_DEV_URL` does it: the window then loads that address in place of the app's own page. | read | `launch.sh` (`open -n --env …`, clear of the calling shell). If calls time out, look at the window. | The link answers at once that the page cannot answer, and why. |
| A killed console leaves `agent.json` behind, pointing at nothing: every call says "no answer from the console: … Connection refused". | seen | `launch.sh` removes it before starting, and `launch.sh --quit` where no console runs. | - |

## 3D views

| What happens | How it was checked | Work around it | Fixed when |
|---|---|---|---|
| Nothing keeps a camera clear of what stands between two points of a walk: it has gone through a camera stand. | read: by design so far | Try walks with pictures (`try_states.py`), and aim at a point between two things rather than at either. | - |
| After many hours, five robots drew blank where four drew; Reload did not help, a restart did. Not understood. This build does say when the drawing is failing (`console.wait` answers `failing`, and so does a picture's caption), which it did not then. | carried | Restart (`snapshot.py save`, `launch.sh --restart --sampled`, `snapshot.py restore`). Start fresh before anything that must look right. | The console recovers by itself, or says what to do. |

## The package's own CLI (`scripts/agent.mjs`)

| What happens | How it was checked | Work around it | Fixed when |
|---|---|---|---|
| No timeout on any request: a console that never answers hangs the script. | read | `cockpit.py` (it has one per method). | `--timeout`. |
| `screenshot FILE` writes relative to where it was run, and cannot skip the wait for the latest change. | read | Absolute paths; `cockpit.py shot --no-settle`. | - |

## Fixed since 2026-12-03, and their workarounds taken out

So that nobody looks for them again. Each was made to happen on 4a8f8b1 and tried again on 6d8ce55.

- A bench taken out of the layout and placed again under the same key blanked the whole canvas: out for 110 s,
  back, drawn. `cockpit.py blank` and the "THE CANVAS IS BLANK" check are gone.
- The `robot` kind drew nothing beside a bench, and a robot first read while its site's bench was off the screen
  stayed a flat tile: both draw the model now.
- An orbit of several points with `dwell: 0` held its first point: it walks (only `dwell` and `travel` both 0 hold).
  A walk's clock started with the glide into it: the camera now glides to the first point and the walk begins there.
- A target that named no robot, and a misspelt field, were taken in silence: an orbit says either in `problems`,
  and a verb refuses a field it does not take, with the ones it does.
- `console.settle` could not outwait the link's 15 s: it is `console.wait` now, up to 120 s.
- `layout.apply`, `bench.apply`, `layout.undo` and `bench.undo` are gone: a verb a call (`layout.place`,
  `bench.set`, …) and `console.restore {"to": N}` to go back. A call to an old name is refused with the new ones.
- The error banner for queues this build cannot decode is a plain notice now, and `console.describe` says the same.
- `agent.mjs` printed words after its JSON: `--raw` gives the answer alone, on one line.
