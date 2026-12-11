#!/usr/bin/env python3
"""Draws a video's overlays and cards as PNGs in the console's Carbon theme: a caption pill per caption, a title that
lies over the opening picture, chapter cards and an end card. ffmpeg here has no drawtext, and PIL sets type better.

    cards.py PROJECT [--only NAME ...]          every card of cards.json and every caption of captions.json
    cards.py PROJECT --over FRAME NAME OUT.png  one card laid over a frame of a take, as the assembler will fit it:
                                                look at it before trusting where the caption sits

PROJECT/cards.json:

    {"size": [1920, 1080],
     "caption": {"centre": [959, 962], "wrap": 1480},
     "cards": [
      {"name": "title",  "type": "title",   "word": "PRODUCT", "title": "Console", "sub": "What this video is, in one line"},
      {"name": "motion", "type": "chapter", "word": "MOTION",  "title": "Then, the real bench", "colour": "warn"},
      {"name": "end",    "type": "end",     "word": "PRODUCT", "sub": "The one line to remember", "links": ["example.org"]}]}

  title    transparent, dimming the picture under it: it is laid over the held first frame of the opening take
  chapter  opaque: a small tracked word in a colour (live, pulse, warn or #rrggbb) over a large line
  end      opaque: the wordmark, a line, and links

`caption.centre` is where the pill's middle goes in the finished frame. Put it over something that is in every layout
and that no robot stands in: the timeline's lanes at the bottom worked, the top left of the 3D view did not (it covered
the lamp's head). Find the place with --over on frames of two or three different layouts.

PROJECT/captions.json is what captions.py writes: [{name, clip, from, to, text, tag, speed?, motion?}]. `tag` is the
agent's tool call under the line, `speed` a badge such as "2×" on a stretch that is sped up, `motion` turns the accent
bar from live green to warn amber while something real moves.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import EDGE, FIELD, INK, LIVE, MUTED, PANEL, PULSE, WARN, Type, colour, fit, flags, load, within


class Cards:
    def __init__(self, project, spec=None):
        from PIL import Image, ImageDraw
        self.Image, self.ImageDraw = Image, ImageDraw
        self.project = Path(project)
        self.spec = spec if spec is not None else load(self.project / 'cards.json')
        self.W, self.H = self.spec.get('size', [1920, 1080])
        self.k = self.H / 1080.0  # every measure below is said for a 1080-line frame
        self.type = Type(self.project / 'fonts')
        self.out = self.project / 'cards'
        self.out.mkdir(exist_ok=True)

    def u(self, n):
        return n * self.k

    def tracked(self, d, xy, text, font, fill, tracking):
        """Text with letter spacing, as the console's wordmark is set."""
        x, y = xy
        for ch in text:
            d.text((x, y), ch, font=font, fill=fill)
            x += d.textlength(ch, font=font) + tracking
        return x

    def tracked_width(self, d, text, font, tracking):
        return sum(d.textlength(ch, font=font) for ch in text) + tracking * (len(text) - 1)

    def centred(self, d, y, text, font, fill, tracking=None):
        if tracking is None:
            d.text(((self.W - d.textlength(text, font=font)) / 2, y), text, font=font, fill=fill)
        else:
            self.tracked(d, ((self.W - self.tracked_width(d, text, font, tracking)) / 2, y), text, font, fill, tracking)

    def wrap(self, d, text, font, width):
        lines, line = [], ''
        for word in text.split(' '):
            trial = (line + ' ' + word).strip()
            if d.textlength(trial, font=font) <= width or not line:
                line = trial
            else:
                lines.append(line)
                line = word
        lines.append(line)
        return lines

    def caption(self, name, text, tag='', speed=None, accent=LIVE):
        """A pill: a line of text and, under it, the agent's tool call; a badge when the stretch is sped up."""
        u, place = self.u, self.spec.get('caption', {})
        cx, cy = place.get('centre', [self.W / 2 - 1, u(962)])
        img = self.Image.new('RGBA', (self.W, self.H), (0, 0, 0, 0))
        d = self.ImageDraw.Draw(img)
        big, small, badge = self.type.inter(u(31), 600), self.type.mono(u(20), 500), self.type.mono(u(22), 700)
        lines = self.wrap(d, text, big, place.get('wrap', u(1480)))
        line_h = u(42)
        text_w = max(d.textlength(l, font=big) for l in lines)
        tag_w = d.textlength(tag, font=small) if tag else 0
        speed_w = 0 if speed is None else d.textlength(speed, font=badge) + u(26)
        w = int(max(text_w, tag_w + speed_w) + u(56))
        h = int(len(lines) * line_h + (u(64) if tag or speed else u(30)))
        x0, y0 = int(cx - w / 2), int(cy - h / 2)
        d.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=int(u(16)), fill=PANEL + (240,), outline=EDGE + (255,), width=max(1, int(u(2))))
        d.rounded_rectangle((x0 + u(12), y0 + u(16), x0 + u(16), y0 + h - u(16)), radius=int(u(2)), fill=accent + (255,))
        ty = y0 + u(14)
        for l in lines:
            d.text((x0 + u(30), ty), l, font=big, fill=INK)
            ty += line_h
        if tag:
            d.text((x0 + u(30), ty + u(4)), tag, font=small, fill=PULSE)
        if speed is not None:
            sx = x0 + u(30) + tag_w + (u(22) if tag else 0)
            d.rounded_rectangle((sx - u(8), ty + u(1), sx + d.textlength(speed, font=badge) + u(8), ty + u(31)), radius=int(u(6)), fill=WARN + (255,))
            d.text((sx, ty + u(2)), speed, font=badge, fill=FIELD)
        img.save(self.out / f'{name}.png')

    def title(self, card):
        """Over the opening picture: the picture dimmed, the product named, what the video is."""
        u = self.u
        img = self.Image.new('RGBA', (self.W, self.H), FIELD + (int(card.get('dim', 0.7) * 255),))
        d = self.ImageDraw.Draw(img)
        if card.get('word'):
            self.centred(d, u(388), card['word'], self.type.mono(u(30), 700), colour(card.get('colour'), PULSE), u(10))
        self.centred(d, u(432), card['title'], self.type.inter(u(112), 800), INK)
        if card.get('sub'):
            self.centred(d, u(590), card['sub'], self.type.inter(u(36), 500), MUTED)
        img.save(self.out / f"{card['name']}.png")

    def chapter(self, card):
        u = self.u
        img = self.Image.new('RGB', (self.W, self.H), FIELD)
        d = self.ImageDraw.Draw(img)
        if card.get('word'):
            self.centred(d, u(400), card['word'], self.type.mono(u(26), 700), colour(card.get('colour'), PULSE), u(9))
        self.centred(d, u(440), card['title'], self.type.inter(u(84), 800), INK)
        if card.get('sub'):
            self.centred(d, u(560), card['sub'], self.type.inter(u(34), 500), MUTED)
        img.save(self.out / f"{card['name']}.png")

    def end(self, card):
        u = self.u
        img = self.Image.new('RGB', (self.W, self.H), FIELD)
        d = self.ImageDraw.Draw(img)
        self.centred(d, u(420), card['word'], self.type.mono(u(64), 700), colour(card.get('colour'), PULSE), u(22))
        if card.get('sub'):
            self.centred(d, u(528), card['sub'], self.type.inter(u(36), 500), MUTED)
        for i, link in enumerate(card.get('links', [])):
            self.centred(d, u(618) + i * u(48), link, self.type.mono(u(30), 500), INK)
        img.save(self.out / f"{card['name']}.png")

    def draw(self, only=()):
        made = []
        for card in self.spec.get('cards', []):
            if only and card['name'] not in only:
                continue
            kind = card.get('type', 'chapter')
            if kind not in ('title', 'chapter', 'end'):
                raise SystemExit(f"card {card['name']}: type {kind!r}; say title, chapter or end")
            getattr(self, kind)(card)
            made.append(card['name'])
        captions = self.project / self.spec.get('captions', 'captions.json')
        if captions.exists():
            for c in load(captions):
                if only and c['name'] not in only:
                    continue
                self.caption(c['name'], c['text'], c.get('tag', ''), c.get('speed'), WARN if c.get('motion') else LIVE)
                made.append(c['name'])
        return made

    def over(self, frame, name, out):
        """The card laid over a frame of a take, the frame fitted as the assembler fits it."""
        picture = self.Image.open(frame).convert('RGB')
        w, h, left, top = fit(picture.size, (self.W, self.H))
        base = self.Image.new('RGB', (self.W, self.H), colour(self.spec.get('background'), FIELD))
        base.paste(picture.resize((w, h), self.Image.LANCZOS), (left, top))
        card = self.Image.open(self.out / f'{name}.png').convert('RGBA')
        base = base.convert('RGBA')
        base.alpha_composite(card)
        base.convert('RGB').save(out)


def main(argv):
    rest, said = flags(argv, switches=('--only', '--over'))
    if not rest or '-h' in rest:
        raise SystemExit(__doc__)
    cards = Cards(rest[0])
    if said.get('--over'):
        if len(rest) != 4:
            raise SystemExit('cards.py PROJECT --over FRAME NAME OUT.png')
        cards.draw(only=(rest[2],))
        cards.over(rest[1], rest[2], rest[3])
        print(f'{rest[2]} over {rest[1]}: {rest[3]}')
        return
    made = cards.draw(only=tuple(rest[1:]) if said.get('--only') else ())
    print(f"drew {len(made)} into {cards.out}: {', '.join(made)}")


if __name__ == '__main__':
    main(sys.argv[1:])
