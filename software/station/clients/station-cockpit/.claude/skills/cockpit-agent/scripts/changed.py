#!/usr/bin/env python3
"""Says where two pictures of the console differ: which parts of the screen an action really changed.

    changed.py BEFORE AFTER [OUT.jpg] [--cell 24] [--least 6]

Take BEFORE with `cockpit.py shot`, do one thing, take AFTER the same way (same scale), and run this. It prints every
region that changed as a box in the picture's pixels with how strongly it changed, and writes OUT: AFTER with the
changed regions outlined, to look at. Typical uses: which camera's picture moved when a wrist was turned (so which
arm really carries that camera), whether a layout change reached the screen, whether a view is drawing at all.

A live console is never still: the timeline creeps, readouts tick, a camera picture has noise. --least is how much a
cell's mean brightness must differ (of 255) to count; raise it for noisy camera pictures, and compare the boxes with
two pictures taken with nothing done in between. Needs Pillow.
"""
import sys
from PIL import Image, ImageChops, ImageDraw


def regions(before, after, cell=24, least=6.0):
    """Changed regions of two pictures of one size: [(left, top, right, bottom, mean difference)], strongest first."""
    difference = ImageChops.difference(before.convert('L'), after.convert('L'))
    columns, rows = max(1, before.width // cell), max(1, before.height // cell)
    small = difference.resize((columns, rows), Image.BOX)
    level = list(small.getdata())
    hot = {(i % columns, i // columns) for i, value in enumerate(level) if value >= least}
    found = []
    while hot:
        stack, cells = [hot.pop()], []
        while stack:
            x, y = stack.pop()
            cells.append((x, y))
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if near in hot:
                    hot.remove(near)
                    stack.append(near)
        xs, ys = [c[0] for c in cells], [c[1] for c in cells]
        mean = sum(level[y * columns + x] for x, y in cells) / len(cells)
        found.append((min(xs) * before.width // columns, min(ys) * before.height // rows,
                      (max(xs) + 1) * before.width // columns, (max(ys) + 1) * before.height // rows, round(mean, 1)))
    return sorted(found, key=lambda box: -(box[2] - box[0]) * (box[3] - box[1]) * box[4])


def main(argv):
    said, rest, index = {}, [], 0
    while index < len(argv):
        if argv[index] in ('--cell', '--least'):
            said[argv[index]] = argv[index + 1]
            index += 2
        else:
            rest.append(argv[index])
            index += 1
    if len(rest) < 2:
        raise SystemExit(__doc__)
    before, after = Image.open(rest[0]).convert('RGB'), Image.open(rest[1]).convert('RGB')
    if before.size != after.size:
        raise SystemExit(f'the pictures differ in size ({before.size} and {after.size}): take both at one scale, with the window unchanged')
    found = regions(before, after, int(said.get('--cell', 24)), float(said.get('--least', 6)))
    print(f'{after.width}x{after.height}: {len(found)} changed region(s)' + ('' if found else ': nothing changed above the threshold'))
    for left, top, right, bottom, mean in found[:12]:
        print(f'  x {left}..{right}, y {top}..{bottom} ({right - left}x{bottom - top}): mean difference {mean}')
    if len(rest) > 2:
        draw = ImageDraw.Draw(after)
        for left, top, right, bottom, _ in found:
            draw.rectangle((left, top, right - 1, bottom - 1), outline=(255, 180, 67), width=2)
        after.save(rest[2], quality=88)
        print(rest[2])


if __name__ == '__main__':
    main(sys.argv[1:])
