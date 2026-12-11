#!/usr/bin/env python3
"""Saves how the console stands before you change it, and puts it back afterwards.

    snapshot.py save DIR [--profile P] [--over]
    snapshot.py restore DIR [--profile P] [--bench] [--dry]

`save` writes what the console says of itself into DIR: console.describe, layout.get, library.list, views.list and one
bench.describe per site. Save once, before the first change of a session: that is the state to go back to. It refuses
a DIR that already holds a snapshot (that would overwrite the state as found); --over when that is what you mean.
Before a restart in the middle of work, save into a second folder.

`restore` puts back, in this order: the kinds that were made on the way (a layout that places one is refused until it
is defined again), every named camera with its orbit or shot, the layout, each view's camera and frustums, each site's
lanes (exactly those, none if none were pinned), and then takes out the cameras and kinds that were not there before.
All of these live in the console's memory only, so a restart loses every one of them and this is the way back.

With --bench it also puts each site's bench settings back (those the console keeps with the profile), one difference at
a time and nothing else: what was said then and differs now is said again, a place or materials said since are taken
back, links between robots are made or unmade. Anything else said since (a model, role, label) is named and left for
you. There is no reset: a reset would also drop what restore cannot say again. Always run --dry first.

It never adds or removes a site and never touches Motion: it says where those differ and leaves them to you. Nothing
here sends anything to a station.
"""
import json, os, sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cockpit import Console, Refused, flags

USAGE = __doc__.split('\n\n')[1]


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


def without_nulls(value):
    """A place or materials as bench.describe prints them, as bench.apply takes them: describe writes "link": null for
    a thing on the bench, and apply refuses a null link (it means: leave the field out)."""
    if isinstance(value, dict):
        return {k: without_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [without_nulls(v) for v in value]
    return value


def save(console, folder, over=False):
    if (folder / 'console.describe.json').exists() and not over:
        raise SystemExit(f'{folder} already holds a snapshot, which may be the state as found: save into another folder, or --over to replace it')
    folder.mkdir(parents=True, exist_ok=True)
    described = console.ask('console.describe')
    kept = {'console.describe': described, 'layout.get': console.ask('layout.get'), 'library.list': console.ask('library.list'), 'views.list': console.ask('views.list')}
    for site in described['sites']:
        kept[f"bench.describe.{site['id']}"] = console.ask('bench.describe', site=site['id'])
    for name, value in kept.items():
        json.dump(value, open(folder / f'{name}.json', 'w'), indent=1, ensure_ascii=False)
    defined = [k['kind'] for k in kept['library.list']['kinds'] if k.get('defined')]
    print(f"saved to {folder}: sites {[s['id'] for s in described['sites']]}; kinds made on the way {defined or 'none'}; "
          + '; '.join(f"{s['id']}: {len(s.get('lanes', []))} lanes" for s in described['sites']))


def bench_steps(site, was, now):
    """The bench.apply calls that make `now` (bench.describe as it is) say again what `was` said, and the differences
    they cannot undo, in words."""
    steps, left = [], []
    for op, kind, fields in (('set', 'robots', ('model', 'role', 'label', 'place', 'materials')), ('setCamera', 'cameras', ('label', 'place', 'materials'))):
        before = {t['key']: t for t in was[kind]}
        for thing in now[kind]:
            then = before.get(thing['key'])
            if then is None:
                continue  # not on the bench when saved: nothing to say about it
            change = {}
            for field in fields:
                said_then = then.get('origins', {}).get(field) == 'config'
                said_now = thing.get('origins', {}).get(field) == 'config'
                if said_then and (not said_now or thing.get(field) != then.get(field)):
                    change[field] = without_nulls(then[field])
                elif said_now and not said_then:
                    if field in ('place', 'materials'):
                        change[field] = None  # null takes back what was said
                    else:
                        left.append(f"{site}: {thing['label']}: its {field} was said since ({thing.get(field)!r}); take it back by hand if it should go")
            if bool(then.get('hidden')) != bool(thing.get('hidden')):
                change['hidden'] = bool(then.get('hidden'))
            if change:
                steps.append((f"{site}: {then['label']}: {', '.join(change)}", 'bench.apply', {'op': op, 'key': thing['key'], 'change': change}, site))
    links_then = {(l['from'], l['to']) for l in was.get('links', [])}
    links_now = {(l['from'], l['to']) for l in now.get('links', [])}
    for frm, to in sorted(links_then - links_now):
        steps.append((f'{site}: link {frm} -> {to}', 'bench.apply', {'op': 'link', 'from': frm, 'to': to}, site))
    for frm, to in sorted(links_now - links_then):
        steps.append((f'{site}: unlink {frm} -> {to}', 'bench.apply', {'op': 'unlink', 'from': frm, 'to': to}, site))
    return steps, left


def benches_in(tree):
    """The keys of the bench components in a layout tree (None for an unkeyed one)."""
    if isinstance(tree, dict):
        found = [tree.get('key')] if tree.get('kind') == 'bench' else []
        for child in tree.get('row', []) + tree.get('column', []):
            found += benches_in(child)
        return found
    return []


def restore(console, folder, bench, dry):
    load = lambda name: json.load(open(folder / f'{name}.json'))
    was, now = load('console.describe'), console.ask('console.describe')
    steps, left = [], []  # (what, method, params, site); words

    # Kinds made on the way, before the layout that places them.
    library_now = {k['kind']: k for k in console.ask('library.list')['kinds']}
    kinds_were = [k for k in load('library.list')['kinds'] if k.get('defined')]
    for kind in kinds_were:
        if kind['kind'] not in library_now:
            steps.append((f"define {kind['kind']}", 'component.define', definition(kind), None))

    # Named cameras, before the views that look through them.
    views_were = {s['site']: s for s in load('views.list')['sites']}
    views_now = {s['site']: s for s in console.ask('views.list')['sites']}
    for site, seen in views_were.items():
        if site not in views_now:
            continue
        for camera in seen['cameras']:
            params = {'camera': camera['name'], 'shot': camera['shot']} if camera.get('shot') else {'camera': camera['name'], 'orbit': camera['orbit']}
            steps.append((f"{site}: camera {camera['name']}", 'views.camera', params, site))

    tree = load('layout.get')['tree']
    steps.append(('layout', 'layout.set', tree, None))
    # A bench view that has been out of the layout for a minute blanks the whole canvas when it comes back under the
    # same key (references/known-issues.md). Say so before, not only after.
    shown_now = {v['view'] for s in views_now.values() for v in s['views']}
    returning = [key for key in benches_in(tree) if (key or 'default') not in shown_now]

    for site, seen in views_were.items():
        if site not in views_now:
            continue
        for view in seen['views']:
            steps.append((f"{site}: view {view['view']}", 'views.view', {'view': view['view'], 'camera': view['camera'], 'frustums': view.get('frustums')}, site))
    sites_now = {s['id']: s for s in now['sites']}
    for site in was['sites']:
        if site['id'] not in sites_now:
            continue
        lanes = [lane['id'] for lane in site.get('lanes', [])]
        lanes_now = [lane['id'] for lane in sites_now[site['id']].get('lanes', [])]
        if lanes and lanes != lanes_now:
            steps.append((f"{site['id']}: {len(lanes)} lanes", 'signals.pin', {'signals': lanes, 'only': True}, site['id']))
        elif not lanes and lanes_now:
            steps.append((f"{site['id']}: no lanes, as before", 'signals.unpin', {'signals': lanes_now}, site['id']))

    # What was not there before goes, once nothing uses it.
    for site, seen in views_now.items():
        names = {c['name'] for c in views_were.get(site, {}).get('cameras', [])} | {'main'}
        for camera in seen['cameras']:
            if camera['name'] not in names:
                steps.append((f"{site}: camera {camera['name']} was not there", 'views.remove', {'camera': camera['name']}, site))
    for name, kind in library_now.items():
        if kind.get('defined') and name not in {k['kind'] for k in kinds_were}:
            steps.append((f'kind {name} was not there', 'component.remove', {'name': name}, None))

    if bench:
        for site in was['sites']:
            if site['id'] in sites_now:
                more, words = bench_steps(site['id'], load(f"bench.describe.{site['id']}"), console.ask('bench.describe', site=site['id']))
                steps += more
                left += words

    if returning:
        print(f"note: the saved layout brings back the bench view {', '.join(k or '(unkeyed)' for k in returning)}, which is not shown now. "
              'If it has been out for more than a minute the whole canvas will go blank; see below.')
    for what, method, params, site in steps:
        if dry:
            print(f'would: {what}  ({method} {json.dumps(params)[:160]})')
            continue
        answer = console.call(method, params, site)
        error = answer.get('error') or {}
        # Already standing so: the console refuses a change that changes nothing, and says why in these words.
        fine = answer.get('ok') or error.get('message') == 'no lane was changed: the site shows these lanes already'
        problems = (answer.get('result') or {}).get('problems') or error.get('problems') or []
        print(f"{what}: {'ok' if fine else 'REFUSED ' + json.dumps(error)[:300]}" + ''.join(f'\n  ! {p}' for p in problems))
    for words in left:
        print(f'left: {words}')

    if not dry and console.blank():
        print('THE CANVAS IS BLANK after the restore: a bench view came back under a key it had before (references/known-issues.md). '
              'Way back without a restart (Motion stays on): layout.set the same tree with that bench under a key never used before '
              '(e.g. "key": "bench-2"), then views.view that new key through its camera. A restart also clears it, but turns Motion off.')
    gone = [s['id'] for s in was['sites'] if s['id'] not in sites_now]
    extra = sorted(set(sites_now) - {s['id'] for s in was['sites']})
    if gone or extra:
        print(f"sites differ and were left alone: no longer attached {gone or 'none'}; attached since {extra or 'none'}")
    print('Motion is not restored by anything: only a person turns it on, and a restart turns it off.')


def main(argv):
    words, said = flags(argv, valued=('--profile',), switches=('--over', '--bench', '--dry'))
    if len(words) != 2 or words[0] not in ('save', 'restore'):
        raise SystemExit(USAGE)
    if words[0] == 'save' and (said.get('--bench') or said.get('--dry')):
        raise SystemExit('--bench and --dry are for restore')
    if words[0] == 'restore' and said.get('--over'):
        raise SystemExit('--over is for save')
    console, folder = Console(said.get('--profile')), Path(words[1])
    try:
        if words[0] == 'save':
            save(console, folder, said.get('--over', False))
        else:
            if not (folder / 'console.describe.json').exists():
                raise SystemExit(f'{folder} holds no snapshot')
            restore(console, folder, said.get('--bench', False), said.get('--dry', False))
    except Refused as refused:
        raise SystemExit(f'the console refused: {refused}')


if __name__ == '__main__':
    main(sys.argv[1:])
