"""What every script of this skill shares: the project folder and its files, the console's Carbon colours, the fonts,
and a few probes. Not run on its own.

A project is one folder that holds everything a video is made from, somewhere that survives a reboot:

    video.json  sound.json  cards.json  voice.json  captions.json  moves.json  capture.json
    cuts/<part>.json   captions/<part>.json   takes/<take>/{screen.mp4, marks.json}
    audio/voice/<line>.mp3   audio/<beds and effects>   cards/<name>.png   fonts/   parts/   out/   versions/<label>/

Paths written inside a manifest are relative to the project folder unless they start with a slash.
"""
import json, os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The console's Carbon theme, so that cards and captions look like part of it.
FIELD = (5, 8, 15)
PANEL = (10, 16, 28)
EDGE = (44, 70, 96)
INK = (232, 242, 255)
MUTED = (139, 162, 189)
LIVE = (77, 255, 184)
PULSE = (56, 214, 255)
WARN = (255, 180, 67)
COLOURS = {'field': FIELD, 'panel': PANEL, 'edge': EDGE, 'ink': INK, 'muted': MUTED, 'live': LIVE, 'pulse': PULSE, 'warn': WARN}


def colour(said, default=INK):
    """A colour by its Carbon name, as '#rrggbb', or as three numbers."""
    if said is None:
        return default
    if isinstance(said, (list, tuple)):
        return tuple(int(v) for v in said[:3])
    if said in COLOURS:
        return COLOURS[said]
    said = said.lstrip('#')
    return tuple(int(said[i:i + 2], 16) for i in (0, 2, 4))


def hexed(rgb):
    return '0x%02x%02x%02x' % tuple(rgb)


def load(path):
    with open(path) as f:
        return json.load(f)


def save(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w') as f:
        json.dump(value, f, indent=1, ensure_ascii=False)
        f.write('\n')


def within(project, said):
    """A path as a manifest says it: under the project folder unless absolute."""
    said = Path(os.path.expanduser(str(said)))
    return said if said.is_absolute() else Path(project) / said


def duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)],
                         capture_output=True, text=True)
    if out.returncode or not out.stdout.strip():
        raise SystemExit(f'cannot read the length of {path}: {out.stderr.strip()[:200]}')
    return float(out.stdout)


def picture_size(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', str(path)],
                         capture_output=True, text=True)
    if out.returncode or not out.stdout.strip():
        raise SystemExit(f'cannot read the size of {path}: {out.stderr.strip()[:200]}')
    w, h = out.stdout.strip().split(',')[:2]
    return int(w), int(h)


def fit(source, frame):
    """How a recording of `source` size sits in a `frame`: scaled whole to fit, even numbers, centred.
    Returns (width, height, left, top)."""
    (sw, sh), (fw, fh) = source, frame
    k = min(fw / sw, fh / sh)
    w, h = min(fw, int(round(sw * k / 2)) * 2), min(fh, int(round(sh * k / 2)) * 2)
    return w, h, (fw - w) // 2, (fh - h) // 2


def voice_lines(project, voice_json='voice.json'):
    """The narration as voice.json lists it: [{name, text}, ...] in reading order."""
    return load(within(project, voice_json))['lines']


def voice_lengths(project, names, voice_dir='audio/voice'):
    """Seconds of each line's audio; a line with no audio yet stops everything, by name."""
    missing = [n for n in names if not within(project, f'{voice_dir}/{n}.mp3').exists()]
    if missing:
        raise SystemExit(f"no audio yet for {', '.join(missing)} in {within(project, voice_dir)}: see voice.py")
    return {n: duration(within(project, f'{voice_dir}/{n}.mp3')) for n in names}


def changed_lines(project, names, voice_json='voice.json', voice_dir='audio/voice'):
    """The lines whose words in voice.json are no longer the words their audio was made from (as voice.py noted them)."""
    noted = within(project, voice_dir) / 'made.json'
    if not noted.exists():
        return []
    made, words = load(noted), {l['name']: l['text'] for l in voice_lines(project, voice_json)}
    return [n for n in names if n in made and n in words and made[n]['text'] != words[n]]


def package_dir():
    """The station-cockpit package: where COCKPIT_DIR says, or the one this skill sits in."""
    said = os.environ.get('COCKPIT_DIR')
    for candidate in ([Path(said)] if said else []) + list(HERE.parents):
        if (candidate / 'src' / 'assets' / 'fonts').is_dir():
            return candidate
    raise SystemExit('station-cockpit was not found: set COCKPIT_DIR to the package folder (the one holding src/assets/fonts)')


FONT_FILES = {'inter': 'inter-latin', 'mono': 'jetbrains-mono-latin'}


def fonts(folder):
    """The console's own typefaces as TrueType files in `folder`, converted from the package's woff2 files the first
    time (fontTools with brotli does it). They are made where they are used and never kept in the skill."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for stem in FONT_FILES.values():
        target = folder / f'{stem}.ttf'
        if target.exists():
            continue
        try:
            from fontTools.ttLib import TTFont
        except ImportError:
            raise SystemExit('fontTools is needed to convert the fonts: pip install fonttools brotli')
        source = package_dir() / 'src' / 'assets' / 'fonts' / f'{stem}.woff2'
        try:
            font = TTFont(str(source))
            font.flavor = None
            font.save(str(target))
        except Exception as error:
            raise SystemExit(f'could not convert {source}: {error} (woff2 needs the brotli module: pip install brotli)')
    return folder


class Type:
    """The two typefaces at any size and weight (both are variable fonts)."""

    def __init__(self, folder):
        self.folder = fonts(folder)

    def _face(self, stem, size, weight):
        from PIL import ImageFont
        face = ImageFont.truetype(str(self.folder / f'{stem}.ttf'), int(round(size)))
        face.set_variation_by_axes([weight])
        return face

    def inter(self, size, weight):
        return self._face(FONT_FILES['inter'], size, weight)

    def mono(self, size, weight):
        return self._face(FONT_FILES['mono'], size, weight)


def flags(argv, valued=(), switches=()):
    """Splits a command line into its plain arguments and its --flags. `valued` flags take the word after them."""
    said, rest, index = {}, [], 0
    while index < len(argv):
        word = argv[index]
        if word in valued:
            if index + 1 >= len(argv):
                raise SystemExit(f'{word} needs a value')
            said[word] = argv[index + 1]
            index += 2
        elif word in switches:
            said[word] = True
            index += 1
        elif word.startswith('--'):
            raise SystemExit(f'unknown: {word}')
        else:
            rest.append(word)
            index += 1
    return rest, said
