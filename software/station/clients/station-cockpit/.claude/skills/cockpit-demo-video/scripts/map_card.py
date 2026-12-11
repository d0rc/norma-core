#!/usr/bin/env python3
"""An animated card that shows where things run: a faint grid of latitude and longitude (no map data, so nothing to
license and nothing to get wrong), places that light up one by one, and links drawn between them with small lights
running along: calls out, data back. For the moment a video says "none of this is in one room".

    map_card.py SPEC.json TIMES.json OUT.mp4 [--fonts DIR] [--fps 60] [--size 1920x1080]
    map_card.py SPEC.json TIMES.json --still 7.5 OUT.png      one frame, to look at before rendering six hundred

SPEC.json says what is drawn:

    {"word": "DISTRIBUTED", "title": "Not in the same room",
     "places": {
       "bench":  {"lon": 16.37, "lat": 48.21, "name": "Vienna, Austria",  "what": "the bench you just watched", "colour": "live"},
       "agent":  {"lon": 10.75, "lat": 59.91, "name": "Oslo, Norway",     "what": "the agent, on a laptop",     "colour": "pulse"},
       "second": {"lon": -9.14, "lat": 38.72, "name": "Lisbon, Portugal", "what": "a second station",           "colour": "warn"}},
     "links": [
       {"name": "link", "from": "agent", "to": "bench", "lift": 120, "takes": 1.1, "packets": "both"},
       {"name": "reach", "from": "agent", "to": "second", "lift": 60, "takes": 1.3, "dashed": true, "packets": "out"}],
     "region": {"lon": [-14, 30], "lat": [34, 64]}}           left out, the region is fitted round the places

  place   its name goes under the dot, or over it where all its links run steeply down; "label": "above" or "below" says
  link    "dashed" marches while something is still connecting; "packets" is both, out or none; "lift" raises the
          middle of the arc like a flight path (0 for a straight line); "distance": false hides the kilometres,
          "distance_at": [x, y] moves them

TIMES.json says when, in seconds from the card's start: "length", each place's name (when it lights up), and
optionally each link's name (when it starts to draw; left out, 0.3 s after the later of its two places). assemble.py
writes this file from the narration: a part's "moments" hang each time on a line of the voice-over, so a place lights
up as it is named. Colours are the console's: live, pulse, warn, ink, muted, or #rrggbb.

Say only what is true and what the people concerned are happy to show: a city is a fact about someone's desk.
"""
import json, math, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import EDGE, FIELD, INK, MUTED, PULSE, Type, colour, flags, load

W, H = 1920, 1080  # the card is drawn for this frame and scaled to another size at the end
SS = 2             # the moving parts are drawn at twice the size and scaled down, for smooth edges
BAND = (0, 280, W, 900)
BW, BH = BAND[2] - BAND[0], BAND[3] - BAND[1]
X0, X1, Y0, YMAX = 140.0, 1780.0, 330.0, 850.0

clamp = lambda x: max(0.0, min(1.0, x))
out_cubic = lambda x: 1 - (1 - clamp(x)) ** 3
in_out = lambda x: (lambda u: 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2)(clamp(x))


def out_back(x):
    x, c = clamp(x), 1.9
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def blend(a, b, f):
    return tuple(int(round(p + (q - p) * f)) for p, q in zip(a, b))


class Card:
    def __init__(self, spec, times, fonts):
        from PIL import Image, ImageDraw
        self.Image, self.ImageDraw = Image, ImageDraw
        self.spec, self.T, self.type = spec, times, Type(fonts)
        self.places = {k: dict(p, colour=colour(p.get('colour'), PULSE)) for k, p in spec['places'].items()}
        for key in self.places:
            if key not in times:
                raise SystemExit(f'the times do not say when {key} lights up')
        self.project_region()
        spots = [self.xy(p['lon'], p['lat']) for p in self.places.values()]
        self.middle = (sum(x for x, _ in spots) / len(spots), sum(y for _, y in spots) / len(spots))
        self.links = []
        for link in spec.get('links', []):
            a, b = link['from'], link['to']
            start = times.get(link.get('name', ''), max(times[a], times[b]) + link.get('after', 0.3))
            points, normal = self.route(a, b, link.get('lift', 80))
            self.links.append(dict(link, start=start, took=link.get('takes', 1.2), points=points, normal=normal))
        self.base_bare, self.base_grid = self.grid_band(False), self.grid_band(True)
        self.grid_labels, self.header = self.draw_grid_labels(), self.draw_header()
        self.labels = {k: self.draw_label(k) for k in self.places}
        self.distances = {i: self.draw_distance(f"{int(round(self.km(l['from'], l['to']) / 10) * 10):,} km")
                          for i, l in enumerate(self.links) if l.get('distance', True)}

    # The projection: plate carrée stretched by the cosine of the middle latitude, so that the region keeps its shape.
    def project_region(self):
        region = self.spec.get('region')
        if region:
            (lon0, lon1), (lat0, lat1) = region['lon'], region['lat']
        else:
            lons, lats = [p['lon'] for p in self.places.values()], [p['lat'] for p in self.places.values()]
            mlon, mlat = max(4.0, 0.15 * (max(lons) - min(lons))), max(3.0, 0.2 * (max(lats) - min(lats)))
            lon0, lon1 = math.floor(min(lons) - mlon), math.ceil(max(lons) + mlon)
            lat0, lat1 = math.floor(min(lats) - mlat - 3), math.ceil(max(lats) + mlat)  # names hang under the dots
        squeeze = math.cos(math.radians((lat0 + lat1) / 2))
        kx = min((X1 - X0) / (lon1 - lon0), (YMAX - Y0) * squeeze / (lat1 - lat0))
        # Where the height sets the scale, the grid runs on to both sides to fill the width.
        spare = ((X1 - X0) / kx - (lon1 - lon0)) / 2
        self.lon0, self.lon1, self.lat0, self.lat1 = lon0 - spare, lon1 + spare, lat0, lat1
        self.kx, self.ky = kx, kx / squeeze
        self.y1 = Y0 + (lat1 - lat0) * self.ky
        span = self.lon1 - self.lon0
        self.step = 5 if span > 30 else 2 if span > 12 else 1

    def xy(self, lon, lat):
        return X0 + (lon - self.lon0) * self.kx, Y0 + (self.lat1 - lat) * self.ky

    def b(self, p):
        return (p[0] - BAND[0]) * SS, (p[1] - BAND[1]) * SS

    def km(self, a, b):
        (lo1, la1), (lo2, la2) = [(math.radians(self.places[k]['lon']), math.radians(self.places[k]['lat'])) for k in (a, b)]
        h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
        return 6371 * 2 * math.asin(math.sqrt(h))

    def route(self, a, b, lift, n=160):
        """The great circle from a to b, projected, bowed in the middle like a flight path: upward where the link
        runs across the card, outward from the other places where it runs up and down. Returns the points and the
        direction of the bow."""
        (lo1, la1), (lo2, la2) = [(math.radians(self.places[k]['lon']), math.radians(self.places[k]['lat'])) for k in (a, b)]
        p1 = (math.cos(la1) * math.cos(lo1), math.cos(la1) * math.sin(lo1), math.sin(la1))
        p2 = (math.cos(la2) * math.cos(lo2), math.cos(la2) * math.sin(lo2), math.sin(la2))
        om = math.acos(max(-1.0, min(1.0, sum(u * v for u, v in zip(p1, p2)))))
        if om < 1e-9:
            raise SystemExit(f'{a} and {b} are the same place')
        (ax, ay), (bx, by) = self.xy(self.places[a]['lon'], self.places[a]['lat']), self.xy(self.places[b]['lon'], self.places[b]['lat'])
        reach = math.hypot(bx - ax, by - ay) or 1.0
        nx, ny = (by - ay) / reach, -(bx - ax) / reach
        if abs(ny) > 0.35:
            if ny > 0:
                nx, ny = -nx, -ny
        elif ((ax + bx) / 2 - self.middle[0]) * nx + ((ay + by) / 2 - self.middle[1]) * ny < 0:
            nx, ny = -nx, -ny
        points = []
        for i in range(n + 1):
            s = i / n
            k1, k2 = math.sin((1 - s) * om) / math.sin(om), math.sin(s * om) / math.sin(om)
            x, y, z = (k1 * u + k2 * v for u, v in zip(p1, p2))
            px, py = self.xy(math.degrees(math.atan2(y, x)), math.degrees(math.asin(z)))
            bow = lift * math.sin(math.pi * s)
            points.append((px + nx * bow, py + ny * bow))
        return points, (nx, ny)

    def above(self, key):
        """Whether a place's name goes over its dot: where it says so, or where every link it has runs steeply down
        the card from it, so that a name under the dot would lie across them."""
        said = self.places[key].get('label')
        if said in ('above', 'below'):
            return said == 'above'
        x, y = self.xy(self.places[key]['lon'], self.places[key]['lat'])
        ends = [self.xy(self.places[o]['lon'], self.places[o]['lat']) for l in self.spec.get('links', []) for o in (l['from'], l['to'])
                if key in (l['from'], l['to']) and o != key]
        return bool(ends) and all(oy - y > abs(ox - x) for ox, oy in ends)

    @staticmethod
    def along(points, s):
        f = clamp(s) * (len(points) - 1)
        i = min(int(f), len(points) - 2)
        u = f - i
        return points[i][0] + (points[i + 1][0] - points[i][0]) * u, points[i][1] + (points[i + 1][1] - points[i][1]) * u

    def lines_at(self, lo, hi, step):
        first = math.ceil(lo / step) * step
        return [first + i * step for i in range(int((hi - first) // step) + 1)]

    # What does not move, drawn once.
    def grid_band(self, with_grid):
        img = self.Image.new('RGB', (BW * SS, BH * SS), FIELD)
        if not with_grid:
            return img
        d = self.ImageDraw.Draw(img, 'RGBA')
        b, step = self.b, self.step
        for lat in self.lines_at(self.lat0, self.lat1, step):
            _, y = self.xy(0, lat)
            d.line([b((X0, y)), b((X1, y))], fill=EDGE + (150,), width=SS)
        for lon in self.lines_at(self.lon0, self.lon1, step):
            x, _ = self.xy(lon, 0)
            d.line([b((x, Y0)), b((x, self.y1))], fill=EDGE + (150 if lon % (step * 2) == 0 else 80,), width=SS)
        if step == 5:
            # A fine field of points at every degree, as on the console's floor grid.
            for lat in self.lines_at(self.lat0 + 0.5, self.lat1 - 0.5, 1):
                for lon in self.lines_at(self.lon0 + 0.5, self.lon1 - 0.5, 1):
                    x, y = b(self.xy(lon, lat))
                    d.ellipse((x - 1.6, y - 1.6, x + 1.6, y + 1.6), fill=EDGE + (90,))
        return img

    def draw_grid_labels(self):
        img = self.Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = self.ImageDraw.Draw(img)
        f, step = self.type.mono(17, 500), self.step
        for lat in self.lines_at(self.lat0, self.lat1, step):
            _, y = self.xy(0, lat)
            d.text((X0 - 14, y), f"{abs(lat):g}°{'N' if lat >= 0 else 'S'}", font=f, fill=MUTED + (200,), anchor='rm')
        for lon in self.lines_at(self.lon0, self.lon1, step * 2):
            x, _ = self.xy(lon, 0)
            d.text((x, self.y1 + 22), '0°' if lon == 0 else f"{abs(lon):g}°{'E' if lon > 0 else 'W'}", font=f, fill=MUTED + (200,), anchor='mm')
        return img

    def draw_header(self):
        img = self.Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = self.ImageDraw.Draw(img)
        word, tracking, text = self.type.mono(26, 700), 9, self.spec.get('word', '')
        x = (W - (sum(d.textlength(c, font=word) for c in text) + tracking * (len(text) - 1))) / 2
        for c in text:
            d.text((x, 112), c, font=word, fill=colour(self.spec.get('colour'), PULSE))
            x += d.textlength(c, font=word) + tracking
        big, title = self.type.inter(66, 800), self.spec.get('title', '')
        d.text(((W - d.textlength(title, font=big)) / 2, 150), title, font=big, fill=INK)
        return img

    def draw_label(self, key):
        p = self.places[key]
        img = self.Image.new('RGBA', (640, 110), (0, 0, 0, 0))
        d = self.ImageDraw.Draw(img)
        d.text((320, 6), p.get('name', key), font=self.type.inter(34, 700), fill=INK, anchor='mt')
        d.text((320, 52), p.get('what', ''), font=self.type.inter(23, 500), fill=p['colour'], anchor='mt')
        return img

    def draw_distance(self, text):
        img = self.Image.new('RGBA', (220, 40), (0, 0, 0, 0))
        self.ImageDraw.Draw(img).text((110, 20), text, font=self.type.mono(19, 500), fill=MUTED, anchor='mm')
        return img

    @staticmethod
    def faded(img, f):
        if f >= 1:
            return img
        out = img.copy()
        out.putalpha(img.getchannel('A').point(lambda v: int(v * f)))
        return out

    # What moves.
    def place(self, d, key, t):
        appears = self.T[key]
        if t < appears:
            return
        p = self.places[key]
        x, y = self.b(self.xy(p['lon'], p['lat']))
        age, c = t - appears, p['colour']
        # The first ripple, wide; then a slow, small one every two seconds.
        for start, reach, alpha in [(0.0, 70, 230)] + [(1.2 + 2.0 * k, 38, 120) for k in range(int(self.T['length'] / 2) + 1)]:
            u = (age - start) / (1.3 if start == 0 else 1.6)
            if 0 <= u <= 1:
                r = (12 + (reach - 12) * out_cubic(u)) * SS
                d.ellipse((x - r, y - r, x + r, y + r), outline=c + (int(alpha * (1 - u)),), width=int(2.5 * SS))
        pop = out_back(age / 0.45)
        glow = 30 * SS * out_cubic(age / 0.6)
        d.ellipse((x - glow, y - glow, x + glow, y + glow), fill=c + (34,))
        r = 11 * SS * pop
        d.ellipse((x - r, y - r, x + r, y + r), fill=c + (255,))
        r2 = 4.5 * SS * pop
        d.ellipse((x - r2, y - r2, x + r2, y + r2), fill=(255, 255, 255, 235))

    def link(self, d, link, t):
        points, c0, c1 = link['points'], self.places[link['from']]['colour'], self.places[link['to']]['colour']
        p = in_out((t - link['start']) / link['took'])
        if p <= 0:
            return
        n = max(1, int(p * (len(points) - 1)))
        seg = [self.b(q) for q in points[:n + 1]]
        if link.get('dashed'):
            # Marching dashes toward the far end while it connects.
            dash, gap, shift = 15 * SS, 11 * SS, ((t * 46) % 26) * SS
            run = -shift
            for i in range(len(seg) - 1):
                (xa, ya), (xb, yb) = seg[i], seg[i + 1]
                L = math.hypot(xb - xa, yb - ya)
                s0 = run
                run += L
                if L <= 0:
                    continue
                k = math.floor(s0 / (dash + gap))
                while k * (dash + gap) < run:
                    d0, d1 = max(k * (dash + gap), s0), min(k * (dash + gap) + dash, run)
                    if d1 > d0:
                        fa, fb = (d0 - s0) / L, (d1 - s0) / L
                        d.line([(xa + (xb - xa) * fa, ya + (yb - ya) * fa), (xa + (xb - xa) * fb, ya + (yb - ya) * fb)], fill=c1 + (235,), width=int(3 * SS))
                    k += 1
        else:
            for width, alpha in ((9, 70), (3, 240)):
                for i in range(len(seg) - 1):
                    d.line([seg[i], seg[i + 1]], fill=blend(c0, c1, i / (len(points) - 1)) + (alpha,), width=int(width * SS))
        if p < 1:
            hx, hy = seg[-1]
            r = 7 * SS
            d.ellipse((hx - r, hy - r, hx + r, hy + r), fill=(255, 255, 255, 240))

    def packets(self, d, points, t, drawn_at, every, travel, c, back=False, phase=0.0):
        """Small lights running along a drawn link."""
        if t < drawn_at:
            return
        k0 = math.floor((t - drawn_at - phase - travel) / every)
        for k in range(k0, k0 + int(travel / every) + 2):
            born = drawn_at + phase + k * every
            u = (t - born) / travel
            if 0 <= u <= 1 and born >= drawn_at:
                x, y = self.b(self.along(points, 1 - u if back else u))
                fade = min(1.0, u / 0.12, (1 - u) / 0.12)
                for r, a in ((11, 50), (5, 255)):
                    rr = r * SS
                    d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=c + (int(a * fade),))

    def frame(self, t):
        g = t / 1.3  # the grid comes up over the first 1.3 s
        band = self.base_grid.copy() if g >= 1 else self.Image.blend(self.base_bare, self.base_grid, in_out(g))
        d = self.ImageDraw.Draw(band, 'RGBA')
        for link in self.links:
            self.link(d, link, t)
            drawn, how = link['start'] + link['took'], link.get('packets', 'both')
            c0, c1 = self.places[link['from']]['colour'], self.places[link['to']]['colour']
            if how == 'both':
                self.packets(d, link['points'], t, drawn, 0.55, 1.25, c0)
                self.packets(d, link['points'], t, drawn, 0.55, 1.25, c1, back=True, phase=0.27)
            elif how == 'out':
                self.packets(d, link['points'], t, drawn, 0.7, 0.9, c1)
        for key in self.places:
            self.place(d, key, t)
        img = self.Image.new('RGBA', (W, H), FIELD + (255,))
        img.paste(band.reduce(SS), BAND[:2])
        img.alpha_composite(self.header)
        img.alpha_composite(self.faded(self.grid_labels, in_out(g)))
        for i, link in enumerate(self.links):
            if i not in self.distances:
                continue
            # The kilometres sit just outside the top of the bow, clear of the line whichever way it runs.
            mid, (nx, ny) = link['points'][len(link['points']) // 2], link['normal']
            cx, cy = link.get('distance_at', (mid[0] + nx * (26 + 95 * abs(nx)), mid[1] + ny * (26 + 95 * abs(nx))))
            f = out_cubic((t - link['start'] - link['took']) / 0.5)
            if f > 0:
                img.alpha_composite(self.faded(self.distances[i], f), (int(cx - 110), int(cy - 20)))
        for key, p in self.places.items():
            f = out_cubic((t - self.T[key] - 0.12) / 0.45)
            if f > 0:
                x, y = self.xy(p['lon'], p['lat'])
                top = y - 128 - 10 * (1 - f) if self.above(key) else y + 30 + 10 * (1 - f)
                img.alpha_composite(self.faded(self.labels[key], f), (int(x - 320), int(top)))
        return img.convert('RGB')


def main(argv):
    rest, said = flags(argv, valued=('--fonts', '--fps', '--size'), switches=('--still',))
    if len(rest) < 3:
        raise SystemExit(__doc__)
    spec_path = Path(rest[0]).resolve()
    card = Card(load(spec_path), load(rest[1]), said.get('--fonts') or spec_path.parent / 'fonts')
    size = tuple(int(n) for n in said.get('--size', f'{W}x{H}').split('x'))
    sized = lambda img: img if size == (W, H) else img.resize(size, card.Image.LANCZOS)
    if said.get('--still'):
        if len(rest) != 4:
            raise SystemExit('map_card.py SPEC.json TIMES.json --still T OUT.png')
        sized(card.frame(float(rest[2]))).save(rest[3])
        print(f'{rest[3]}: the card at {float(rest[2]):g} s')
        return
    out, fps = rest[2], int(said.get('--fps', 60))
    n = int(round(card.T['length'] * fps))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{size[0]}x{size[1]}', '-r', str(fps), '-i', '-',
                            '-c:v', 'libx264', '-preset', 'medium', '-crf', '12', '-pix_fmt', 'yuv420p', '-r', str(fps), out], stdin=subprocess.PIPE)
    for i in range(n):
        enc.stdin.write(sized(card.frame(i / fps)).tobytes())
    enc.stdin.close()
    if enc.wait():
        raise SystemExit('the encoder failed')
    print(f'{out}: {n} frames; ' + ', '.join(f"{l['from']} to {l['to']} {card.km(l['from'], l['to']):.0f} km" for l in card.links))


if __name__ == '__main__':
    main(sys.argv[1:])
