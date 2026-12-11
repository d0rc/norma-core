#!/usr/bin/env python3
"""Tries named states of the console one by one and takes the console's own picture of each, so that a layout, a
framing or a whole sequence is looked at before it is relied on (or filmed).

    try_states.py STATES.py OUT_DIR [NAME ...] [--profile P] [--site S] [--scale 0.5] [--back]

STATES.py is a Python file that defines STATES, a list of (name, calls, seconds), where calls is a list of
(method, params) or (site, method, params) sent in order, and seconds is how long to let the screen move before the
picture. With no NAME every state is tried in order; states build on each other, so name a state together with the
ones it needs before it. A refusal is printed with its words, so is anything a call could not do (`problems`), and
the picture is still taken. --back puts the screen back afterwards as it stood before the first state.

    from cockpit import at, orbit, weighted
    BENCH = {'kind': 'bench', 'options': {'camera': 'main'}}
    STATES = [
        ('wide', [('layout.set', {'column': [weighted(BENCH, 3), {'kind': 'timeline'}]}),
                  ('views.camera', {'camera': 'main', 'orbit': orbit([at(30, 34, 1.0)], travel=0)})], 1.5),
    ]

Look at every picture yourself afterwards: a refusal tells you a call was wrong, only the picture tells you the screen is.
"""
import importlib.util, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cockpit import Console, flags


def main(argv):
    rest, said = flags(argv, valued=('--profile', '--site', '--scale'), switches=('--back',))
    if len(rest) < 2:
        raise SystemExit(__doc__)
    spec = importlib.util.spec_from_file_location('states', rest[0])
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(os.path.abspath(rest[0])))
    spec.loader.exec_module(module)
    out, only = os.path.abspath(rest[1]), rest[2:]
    os.makedirs(out, exist_ok=True)
    console = Console(said.get('--profile'), said.get('--site'))
    began = console.change()
    for name, calls, seconds in module.STATES:
        if only and name not in only:
            continue
        for call in calls:
            site, method, params = call if len(call) == 3 else (None, *call)
            answer = console.call(method, params, site)
            if not answer.get('ok'):
                print(f"{name}: {method} REFUSED {json.dumps(answer.get('error'))[:300]}")
            for problem in (answer.get('result') or {}).get('problems') or []:
                print(f'{name}: {method}: not everything was done: {problem}')
        time.sleep(seconds)
        caption = console.screenshot(f'{out}/{name}.jpg', float(said.get('--scale', 0.5)), 'jpeg', settle=False)
        # The caption says which change the picture shows: where it is behind the latest, the screen had not drawn it yet.
        print(f'{name}: {out}/{name}.jpg   ({caption})')
    if said.get('--back'):
        print(console.back(began)['words'].split('\n')[0])


if __name__ == '__main__':
    main(sys.argv[1:])
