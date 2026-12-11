#!/usr/bin/env python3
"""Keeps what a console forgets when it is started again, and puts it back afterwards.

    snapshot.py save DIR [--profile P] [--over]
    snapshot.py restore DIR [--profile P] [--dry]

Within one run of the console nothing here is needed: the console numbers every change and goes back by itself
(`cockpit.py change` before your first change, `cockpit.py back N` after your last). A restart forgets the changes,
and with them everything that is kept in the console's memory only: the layout, the named cameras, which camera and
frustums each view has, the pinned lanes and the kinds made on the way. Save before a restart, restore after it.

`save` writes what the console says of itself into DIR: console.describe, layout.get, library.list and views.list, in
full. It refuses a DIR that already holds a snapshot; --over when replacing it is what you mean.

`restore` puts back, in this order: the kinds that were made on the way (a layout that places one is refused until it
is defined again), every named camera with its orbit, its shot or the station camera it looks through, the layout,
each view's camera and frustums, and each site's lanes (exactly those pinned, or the console's own choice again).
It takes nothing away: after a restart there is nothing to take. Run --dry first.

What the console keeps by itself, and this leaves alone: which sites are attached, what each bench was said to be
(places, labels, models, materials) and the window's place. Motion is never restored by anything: only a person
turns it on, and a restart turns it off. Nothing here sends anything to a station.
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cockpit import Console, Refused, flags

USAGE = __doc__.split('\n\n')[1]
READS = ('console.describe', 'layout.get', 'library.list', 'views.list')


def part_as_defined(part):
    """A kind's parts as library.list prints them ({kind, options}) written as component.define takes them ({kind: options})."""
    for split in ('row', 'column'):
        if split in part:
            return {**{k: v for k, v in part.items() if k != split}, split: [part_as_defined(child) for child in part[split]]}
    if 'kind' in part:
        return {part['kind']: part.get('options', {}), **{k: v for k, v in part.items() if k not in ('kind', 'options')}}
    return part  # already as define takes it


def definition(kind):
    """What component.define is asked, from a kind library.list marked as defined."""
    asked = {'name': kind['kind'], 'what': kind['what'], 'of': 'robot' if kind.get('keyed') == 'robot' else 'nothing', 'parts': part_as_defined(kind['parts'])}
    if kind.get('title'):
        asked['title'] = kind['title']
    if kind.get('least'):
        asked['min'] = kind['least']
    return asked


def camera_asked(camera):
    """What views.camera is asked, from a camera as views.list tells of it: a station camera it looks through, a shot,
    or an orbit, in that order (a shot's orbit is worked out again from what is on the bench now)."""
    for field in ('through', 'shot'):
        if camera.get(field):
            return {'camera': camera['name'], field: camera[field]}
    return {'camera': camera['name'], 'orbit': camera['orbit']}


def save(console, folder, over=False):
    folder = Path(folder)
    if (folder / 'console.describe.json').exists() and not over:
        raise SystemExit(f'{folder} already holds a snapshot: save into another folder, or --over to replace it')
    folder.mkdir(parents=True, exist_ok=True)
    kept = {name: console.full(name, wide=True) for name in READS}  # every site, also from a Console made for one
    for name, value in kept.items():
        json.dump(value, open(folder / f'{name}.json', 'w'), indent=1, ensure_ascii=False)
    defined = [k['kind'] for k in kept['library.list']['kinds'] if k.get('defined')]
    sites = kept['console.describe']['sites']
    print(f"saved to {folder}: sites {[s['id'] for s in sites]}; kinds made on the way {defined or 'none'}; "
          + '; '.join(f"{s['id']}: {len(s.get('lanes', []))} lanes, {'the console’s choice' if s.get('lanesAutomatic') else 'pinned'}" for s in sites))


def restore(console, folder, dry):
    load = lambda name: json.load(open(folder / f'{name}.json'))
    was, now = load('console.describe'), console.full('console.describe', wide=True)
    steps = []  # (what, method, params, site)

    # Kinds made on the way, before the layout that places them.
    library_now = {k['kind'] for k in console.full('library.list', wide=True)['kinds']}
    for kind in load('library.list')['kinds']:
        if kind.get('defined') and kind['kind'] not in library_now:
            steps.append((f"define {kind['kind']}", 'component.define', definition(kind), None))

    # Named cameras, before the views that look through them.
    views_were = {s['site']: s for s in load('views.list')['sites']}
    views_now = {s['site'] for s in console.full('views.list', wide=True)['sites']}
    for site, seen in views_were.items():
        if site in views_now:
            for camera in seen['cameras']:
                steps.append((f"{site}: camera {camera['name']}", 'views.camera', camera_asked(camera), site))

    steps.append(('layout', 'layout.set', load('layout.get')['tree'], None))

    for site, seen in views_were.items():
        if site in views_now:
            for view in seen['views']:
                steps.append((f"{site}: view {view['view']}", 'views.view', {'view': view['view'], 'camera': view['camera'], 'frustums': view.get('frustums')}, site))

    sites_now = {s['id']: s for s in now['sites']}
    for site in was['sites']:
        here = sites_now.get(site['id'])
        if here is None:
            continue
        lanes, lanes_now = [lane['id'] for lane in site.get('lanes', [])], [lane['id'] for lane in here.get('lanes', [])]
        if site.get('lanesAutomatic'):
            if not here.get('lanesAutomatic'):
                steps.append((f"{site['id']}: lanes the console's choice again", 'signals.unpin', None, site['id']))
        elif lanes != lanes_now or here.get('lanesAutomatic'):
            if lanes:
                steps.append((f"{site['id']}: {len(lanes)} lanes", 'signals.pin', {'signals': lanes, 'only': True}, site['id']))
            else:
                steps.append((f"{site['id']}: no lanes, as before", 'signals.unpin', {'signals': lanes_now}, site['id']))

    for what, method, params, site in steps:
        if dry:
            print(f'would: {what}  ({method} {json.dumps(params)[:160]})')
            continue
        # A step with no site of its own is the whole console's (the kinds, the tree): sent as it was read, with none.
        answer = console.call(method, params, site, wide=site is None)
        result, error = answer.get('result') or {}, answer.get('error') or {}
        problems = result.get('problems') or error.get('problems') or []
        if answer.get('ok'):
            said = 'ok' if result.get('receipt') else 'as it was already'
        else:
            said = 'REFUSED ' + json.dumps(error)[:300]
        print(f'{what}: {said}' + ''.join(f'\n  ! {p}' for p in problems))

    gone = [s['id'] for s in was['sites'] if s['id'] not in sites_now]
    extra = sorted(set(sites_now) - {s['id'] for s in was['sites']})
    if gone or extra:
        print(f"sites differ and were left alone: no longer attached {gone or 'none'}; attached since {extra or 'none'}")
    if not dry:
        waited = console.done(timeout=10)
        print(waited['words'])
    print('Motion is not restored by anything: only a person turns it on, and a restart turns it off.')


def main(argv):
    words, said = flags(argv, valued=('--profile',), switches=('--over', '--dry'))
    if len(words) != 2 or words[0] not in ('save', 'restore'):
        raise SystemExit(USAGE)
    if words[0] == 'save' and said.get('--dry'):
        raise SystemExit('--dry is for restore')
    if words[0] == 'restore' and said.get('--over'):
        raise SystemExit('--over is for save')
    console, folder = Console(said.get('--profile')), Path(words[1])
    try:
        if words[0] == 'save':
            save(console, folder, said.get('--over', False))
        else:
            if not (folder / 'console.describe.json').exists():
                raise SystemExit(f'{folder} holds no snapshot')
            restore(console, folder, said.get('--dry', False))
    except Refused as refused:
        raise SystemExit(f'the console refused: {refused}')


if __name__ == '__main__':
    main(sys.argv[1:])
