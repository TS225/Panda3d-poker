"""Vintage textures and playing cards, drawn with Pillow - no image assets in
the repo.

Every file is written into ``assets/`` the first time the game runs (delete the
folder to get a fresh, differently worn set):

    cards/AS.png ...        52 card faces, 256 x 358, cream paper, worn print
    back.png                blue checkerboard card back (the face-down side)
    table_wood.png          dark walnut rail and legs
    floor_wood.png          wide pine boards
    felt.png                faded green inlay with coffee rings
    plaster.png             whitewashed saloon boards
    poster.png              'SALOON / NO TILL NO REST' print, sun-bleached
    chip.png                red clay chip face
    box.png                 paste-pack box (the pack that sits on the table)
    num1.png ... num5.png   cream plaques numbering your five slots on the felt
    status_keep.png         ink 'KEEP' plate, the default under each of your cards
    status_draw.png         cream 'DRAW' plate, once you mark that card to throw

``card_face(rank, suit)`` builds one card on demand, so a deal only rasterises
the ten cards that are actually shown.
"""

from __future__ import annotations

import glob
import math
import os
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

CARD_W, CARD_H = 256, 358
TEX = 512                      # square world textures

INK = (38, 32, 26)
PAPER = (238, 230, 209)
RED = (154, 42, 34)
CREAM = (226, 212, 180)

SUIT_COLOR = {0: INK, 1: RED, 2: RED, 3: INK}          # clubs diamonds hearts spades
RANK_TEXT = {14: "A", 13: "K", 12: "Q", 11: "J"}
SUIT_FILE = {0: "C", 1: "D", 2: "H", 3: "S"}


def home() -> Path:
    """The game's own folder.

    Beside this file in a source run. In the compiled build the module is inside
    the program and has no folder, so the launcher names the game's data folder
    with DRIVE_GAME_DIR, and the generated art is written there.
    """
    return Path(os.environ.get("DRIVE_GAME_DIR") or Path(__file__).resolve().parent)


def root() -> Path:
    """The asset folder next to this file (assets/, created on first run)."""
    path = home() / "assets"
    path.mkdir(parents=True, exist_ok=True)
    (path / "cards").mkdir(parents=True, exist_ok=True)
    return path


def load_texture(loader, path, clamp: bool = False):
    """One of these textures, under the first name Panda3D will open it by.

    ``poker_sfx.panda_names`` explains why a plain absolute Windows path is not
    such a name - the file layer answers "expected Unix-style path" - and that is
    exactly how the compiled build lost its pictures: the sound went silent the
    same way before it was opened by several names.  Asking for each name in turn
    costs nothing on a normal run, where the first one already opens.
    """
    from panda3d.core import Texture     # only needed to hand a texture back
    from poker_sfx import panda_names

    for name in panda_names(path):
        try:
            texture = loader.load_texture(name)
        except Exception:               # noqa: BLE001 - the next name may work
            continue
        if texture is None:
            continue
        texture.set_minfilter(Texture.FT_linear_mipmap_linear)
        texture.set_magfilter(Texture.FT_linear)
        wrap = Texture.WM_clamp if clamp else Texture.WM_repeat
        texture.set_wrap_u(wrap)
        texture.set_wrap_v(wrap)
        return texture
    raise OSError("Could not load texture: %s" % path)


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Prefer a real serif face, fall back to Pillow's bitmap default.

    The game's bundled font folder first (launcher.py names it with
    DRIVE_FONT_DIR), so a compiled build draws the same letters as a source run,
    then the system fonts of Linux and Windows, then whatever Pillow has.
    """
    home_dir = os.environ.get("DRIVE_FONT_DIR")
    for name in ("DejaVuSerif.ttf", "DejaVuSans.ttf"):
        if home_dir:
            try:
                return ImageFont.truetype(os.path.join(home_dir, name), size)
            except OSError:
                pass
    patterns = ("/usr/share/fonts/**/DejaVuSerif.ttf", "/usr/share/fonts/**/*[Ss]erif*.ttf",
                "C:/Windows/Fonts/DejaVuSerif.ttf", "C:/Windows/Fonts/segoeui.ttf",
                "/System/Library/Fonts/Supplemental/Arial.ttf")
    for pattern in patterns:
        for hit in glob.glob(pattern, recursive=True)[:1]:
            try:
                return ImageFont.truetype(hit, size)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                     # very old Pillow
        return ImageFont.load_default()


# ---------------------------------------------------------------------------
# paper, ink and wear
# ---------------------------------------------------------------------------
def aged_paper(size: tuple[int, int], rng: random.Random, base: tuple = PAPER,
               warmth: int = 14) -> Image.Image:
    """Cream card paper, darker at the edges and lightly speckled.

    The vignette is the distance to the nearer border, so the middle of the card
    keeps its cream and the rim goes a little browner. It is built as one 8-bit
    mask with Pillow's own per-pixel minimum - no array library is needed, which
    matters because a compiled release starts each game in its own process and
    an import that is not in the program stops the table before it is dealt.
    """
    w, h = size
    sx = max(1.0, w / 6.0)
    sy = max(1.0, h / 6.0)
    row = bytes(min(255, int(255.0 * min(x, w - 1 - x) / sx)) for x in range(w))
    col = bytes(min(255, int(255.0 * min(y, h - 1 - y) / sy)) for y in range(h))
    edge = ImageChops.darker(                       # the smaller of the two ramps
        Image.frombytes("L", (w, 1), row).resize((w, h), Image.NEAREST),
        Image.frombytes("L", (1, h), col).resize((w, h), Image.NEAREST))

    chans = []
    for channel, mult in enumerate((1.0, 1.0, 1.3)):
        rim = base[channel] - warmth * mult         # what the border is tinted to
        chans.append(edge.point(
            tuple(max(0, min(255, int(rim + (base[channel] - rim) * v / 255.0)))
                  for v in range(256))))
    img = Image.merge("RGB", chans)

    speckle(img, rng, size[0] * size[1] // 900, (246, 238, 219), radius=1)
    return img


def speckle(img: Image.Image, rng: random.Random, count: int, color: tuple,
            radius: int = 1) -> None:
    """Scatter grit and worn flecks over a surface."""
    d = ImageDraw.Draw(img)
    w, h = img.size
    for _ in range(count):
        x, y = rng.randrange(w), rng.randrange(h)
        d.ellipse((x, y, x + radius, y + radius), fill=color)


def nicks(d: ImageDraw.ImageDraw, rng: random.Random, box: tuple[int, int, int, int],
          color: tuple, count: int = 26) -> None:
    """Chew the corners and edges of a card a little."""
    x0, y0, x1, y1 = box
    for _ in range(count):
        edge = rng.randrange(4)
        span = rng.randint(2, 9)
        if edge == 0:
            x = rng.randint(x0, x1 - span)
            d.line((x, y0, x + span, y0 + rng.randint(0, 3)), fill=color, width=2)
        elif edge == 1:
            x = rng.randint(x0 + span, x1)
            d.line((x, y1, x - span, y1 - rng.randint(0, 3)), fill=color, width=2)
        elif edge == 2:
            y = rng.randint(y0, y1 - span)
            d.line((x0, y, x0 + rng.randint(0, 3), y + span), fill=color, width=2)
        else:
            y = rng.randint(y0 + span, y1)
            d.line((x1, y, x1 - rng.randint(0, 3), y - span), fill=color, width=2)


# ---------------------------------------------------------------------------
# suits
# ---------------------------------------------------------------------------
def pip(d: ImageDraw.ImageDraw, shape: str, cx: float, cy: float, s: float,
        color: tuple) -> None:
    """One suit symbol, centred on (cx, cy) with size s."""
    if shape == 1:                                       # diamonds
        d.polygon([(cx, cy - s), (cx + s * 0.68, cy), (cx, cy + s), (cx - s * 0.68, cy)],
                  fill=color)
        return
    if shape == 3:                                       # spades
        r = s * 0.62
        d.ellipse((cx - r, cy - s, cx + r, cy + r * 0.4), fill=color)
        d.polygon([(cx - s * 0.9, cy - s * 0.1), (cx, cy + s), (cx + s * 0.9, cy - s * 0.1)],
                  fill=color)
        d.rectangle((cx - s * 0.13, cy + s * 0.3, cx + s * 0.13, cy + s), fill=color)
        return
    if shape == 2:                                       # hearts
        r = s * 0.55
        d.ellipse((cx - s, cy - s * 0.9, cx, cy + r * 0.4), fill=color)
        d.ellipse((cx, cy - s * 0.9, cx + s, cy + r * 0.4), fill=color)
        d.polygon([(cx - s * 0.95, cy - s * 0.05), (cx, cy + s), (cx + s * 0.95, cy - s * 0.05)],
                  fill=color)
        return
    d.ellipse((cx - s * 0.52, cy - s, cx + s * 0.52, cy - s * 0.02), fill=color)
    d.ellipse((cx - s, cy - s * 0.5, cx - s * 0.02, cy + s * 0.42), fill=color)
    d.ellipse((cx + s * 0.02, cy - s * 0.5, cx + s, cy + s * 0.42), fill=color)
    d.rectangle((cx - s * 0.14, cy + s * 0.2, cx + s * 0.14, cy + s * 0.92), fill=color)


PIP_FIELD = {
    1: [(0.5, 0.5)],
    2: [(0.5, 0.24), (0.5, 0.76)],
    3: [(0.5, 0.2), (0.5, 0.5), (0.5, 0.8)],
    4: [(0.3, 0.24), (0.7, 0.24), (0.3, 0.76), (0.7, 0.76)],
    5: [(0.3, 0.24), (0.7, 0.24), (0.5, 0.5), (0.3, 0.76), (0.7, 0.76)],
    6: [(0.3, 0.22), (0.7, 0.22), (0.3, 0.5), (0.7, 0.5), (0.3, 0.78), (0.7, 0.78)],
    7: [(0.3, 0.2), (0.7, 0.2), (0.5, 0.35), (0.3, 0.5), (0.7, 0.5), (0.3, 0.78), (0.7, 0.78)],
    8: [(0.3, 0.2), (0.7, 0.2), (0.5, 0.35), (0.5, 0.65), (0.3, 0.5), (0.7, 0.5),
        (0.3, 0.78), (0.7, 0.78)],
    9: [(0.3, 0.18), (0.7, 0.18), (0.3, 0.38), (0.7, 0.38), (0.5, 0.5),
        (0.3, 0.62), (0.7, 0.62), (0.3, 0.82), (0.7, 0.82)],
    10: [(0.3, 0.14), (0.7, 0.14), (0.3, 0.34), (0.7, 0.34), (0.3, 0.54),
         (0.7, 0.54), (0.3, 0.74), (0.7, 0.74), (0.5, 0.24), (0.5, 0.64)],
}


def card_face(rank: int, suit: int) -> Path:
    """Draw one card face into assets/cards and return its path."""
    path = root() / "cards" / f"{RANK_TEXT.get(rank, str(rank))}{SUIT_FILE[suit]}.png"
    if path.exists():
        return path

    rng = random.Random(1000 * rank + suit)
    img = aged_paper((CARD_W, CARD_H), rng)
    d = ImageDraw.Draw(img)
    color = SUIT_COLOR[suit]

    d.rectangle((6, 6, CARD_W - 7, CARD_H - 7), outline=(196, 186, 163), width=2)
    d.rectangle((12, 12, CARD_W - 13, CARD_H - 13), outline=(210, 200, 176), width=1)

    index = RANK_TEXT.get(rank, str(rank))
    big = _font(46)
    d.text((20, 16), index, font=big, fill=color)
    pip(d, suit, CARD_W - 32, 40, 13, color)
    d.text((CARD_W - 34, CARD_H - 62), index, font=big, fill=color)
    pip(d, suit, 32, CARD_H - 42, 13, color)

    if rank in (11, 12, 13, 14):
        _court(d, rng, rank, suit, color)
    else:
        s = 21
        for u, v in PIP_FIELD[rank]:
            x, y = 0.18 * CARD_W + u * 0.64 * CARD_W, 0.16 * CARD_H + v * 0.68 * CARD_H
            pip(d, suit, x, y, s, color)
        d.rectangle((CARD_W * 0.18, CARD_H * 0.15, CARD_W * 0.82, CARD_H * 0.85),
                    outline=(222, 212, 188), width=1)

    d.rectangle((0, 0, CARD_W - 1, CARD_H - 1), outline=(176, 164, 140), width=1)
    speckle(img, rng, 260, (250, 244, 226), radius=1)
    nicks(d, rng, (2, 2, CARD_W - 3, CARD_H - 3), (247, 241, 226), count=30)
    img.save(path, "PNG")
    return path


def _court(d: ImageDraw.ImageDraw, rng: random.Random, rank: int, suit: int,
           color: tuple) -> None:
    """Jack / Queen / King / Ace: a framed vintage motif instead of a photo."""
    x0, y0 = CARD_W * 0.2, CARD_H * 0.17
    x1, y1 = CARD_W * 0.8, CARD_H * 0.83
    d.rounded_rectangle((x0, y0, x1, y1), radius=10, outline=color, width=3)
    d.rounded_rectangle((x0 + 7, y0 + 7, x1 - 7, y1 - 7), radius=8,
                        outline=(196, 186, 163), width=1)
    letter = {11: "J", 12: "Q", 13: "K", 14: "A"}[rank]
    d.text((CARD_W / 2 - 34, CARD_H * 0.3), letter, font=_font(96), fill=color)
    pip(d, suit, CARD_W / 2, CARD_H * 0.66, 26, color)
    for off in (-1, 1):                                    # filigree corners
        for fy in (y0 + 4, y1 - 4):
            fx = x0 + 8 if off < 0 else x1 - 8
            d.arc((fx - 12, fy - 12, fx + 12, fy + 12), 0, 180, fill=color, width=2)
    for _ in range(120):                                   # engraved hatch
        x, y = rng.uniform(x0 + 10, x1 - 10), rng.uniform(y0 + 10, y1 - 10)
        d.line((x, y, x + 5, y + 9), fill=(206, 196, 172), width=1)


def card_back() -> Path:
    """Blue checkerboard back, the usual face-down side of a paste card."""
    path = root() / "back.png"
    if path.exists():
        return path
    rng = random.Random(7)
    img = Image.new("RGB", (CARD_W, CARD_H), (233, 224, 202))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, CARD_W - 1, CARD_H - 1), fill=(238, 231, 213))
    d.rectangle((8, 8, CARD_W - 9, CARD_H - 9), fill=(28, 46, 106))
    field = (18, 18, CARD_W - 19, CARD_H - 19)
    d.rectangle(field, fill=(226, 220, 202))
    step = 16
    navy, blue = (26, 44, 102), (72, 104, 176)
    x0, y0 = field[0], field[1]
    for row, y in enumerate(range(y0, field[3], step)):          # checkerboard
        for col, x in enumerate(range(x0, field[2], step)):
            cell = navy if (row + col) % 2 == 0 else blue
            d.rectangle((x, y, min(x + step - 1, field[2]),
                         min(y + step - 1, field[3])),
                        fill=jitter(cell, rng, 10))
    d.rectangle(field, outline=(233, 226, 208), width=1)
    d.rectangle((12, 12, CARD_W - 13, CARD_H - 13), outline=(240, 234, 218), width=2)
    speckle(img, rng, 260, (150, 160, 190), radius=1)
    nicks(d, rng, (2, 2, CARD_W - 3, CARD_H - 3), (236, 228, 206), count=28)
    img.save(path, "PNG")
    return path


# ---------------------------------------------------------------------------
# room surfaces
# ---------------------------------------------------------------------------
def wood(name: str, base: tuple, dark: tuple, planks: int, rng_seed: int) -> Path:
    """Grained boards: pine for the floor, walnut for the saloon table."""
    path = root() / f"{name}.png"
    if path.exists():
        return path
    rng = random.Random(rng_seed)
    img = Image.new("RGB", (TEX, TEX), base)
    d = ImageDraw.Draw(img)
    width = TEX / planks
    for i in range(planks):
        x0 = int(i * width)
        d.rectangle((x0, 0, int(x0 + width) - 1, TEX), fill=base, outline=dark)
        for _ in range(360):                                     # grain streaks
            gx = x0 + rng.randrange(max(2, int(width) - 2))
            y = rng.randrange(TEX)
            length = rng.randint(20, 190)
            shade = _mix(base, dark, rng.uniform(0.05, 0.95))
            d.line((gx, y, gx + length, y + rng.randint(-4, 4)), fill=shade, width=1)
        if rng.random() < 0.8:                                   # knot
            kx, ky = x0 + width / 2, rng.randrange(60, TEX - 60)
            for r in (16, 12, 8, 4, 2):
                d.ellipse((kx - r, ky - r * 0.7, kx + r, ky + r * 0.7),
                          fill=_mix(base, dark, rng.uniform(0.4, 0.9)), width=1)
        d.line((int(x0 + width) - 1, 0, int(x0 + width) - 1, TEX),
               fill=_mix(base, dark, rng.uniform(0.7, 1.0)), width=2)
    for _ in range(2200):                                        # open-grain flecks
        x, y = rng.randrange(TEX), rng.randrange(TEX)
        d.point((x, y), fill=_mix(base, dark, rng.uniform(0.1, 0.9)))
    for _ in range(8):                                           # water/wear stains
        cx, cy = rng.randrange(TEX), rng.randrange(TEX)
        r = rng.randint(30, 90)
        d.ellipse((cx - r, cy - r, cx + r, cy + r),
                  outline=_mix(base, dark, rng.uniform(0.2, 0.6)), width=2)
    img.save(path, "PNG")
    return path


def _mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def jitter(color: tuple, rng: random.Random, amount: int = 14) -> tuple:
    """Same hue, nudged off-register - what old inks actually look like."""
    return tuple(max(0, min(255, c + rng.randint(-amount, amount))) for c in color[:3])


def felt() -> Path:
    """Faded green inlay, with rings left by mugs and a few cigar burns."""
    path = root() / "felt.png"
    if path.exists():
        return path
    rng = random.Random(31)
    img = Image.new("RGB", (TEX, TEX), (58, 96, 70))
    d = ImageDraw.Draw(img)
    for _ in range(9000):                                         # wool nap
        x, y = rng.randrange(TEX), rng.randrange(TEX)
        shade = rng.choice(((50, 88, 62), (66, 104, 76), (54, 92, 66)))
        d.point((x, y), fill=shade)
    for _ in range(4):                                            # faded panels
        cx, cy = rng.randrange(TEX), rng.randrange(TEX)
        r = rng.randint(120, 220)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(66, 108, 78))
    img = img.filter(_blur(3))
    d = ImageDraw.Draw(img)
    for _ in range(7):                                            # coffee rings
        cx, cy = rng.randrange(TEX), rng.randrange(TEX)
        r = rng.randint(16, 34)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(86, 74, 52), width=2)
    for _ in range(4):                                            # cigar burns
        cx, cy = rng.randrange(TEX), rng.randrange(TEX)
        d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(96, 78, 52))
    speckle(img, rng, 900, (36, 62, 44), radius=1)
    img.save(path, "PNG")
    return path


def _blur(radius: int) -> ImageFilter.GaussianBlur:
    return ImageFilter.GaussianBlur(radius)


def plaster() -> Path:
    """Whitewashed boards behind the bar, splintered and yellowed."""
    path = root() / "plaster.png"
    if path.exists():
        return path
    rng = random.Random(91)
    img = Image.new("RGB", (TEX, TEX), (204, 192, 166))
    d = ImageDraw.Draw(img)
    for i in range(8):
        x0 = int(i * TEX / 8)
        d.rectangle((x0, 0, x0 + TEX // 8 - 1, TEX),
                    fill=_mix((210, 198, 172), (182, 168, 142), (i % 3) / 2.0))
        d.line((x0, 0, x0, TEX), fill=(150, 136, 112), width=2)
        for _ in range(90):
            y = rng.randrange(TEX)
            d.line((x0 + 4, y, x0 + TEX // 8 - 4, y + rng.randint(-2, 2)),
                   fill=(190, 178, 152), width=1)
    for _ in range(9):                                            # drips
        x, y = rng.randrange(TEX), rng.randrange(TEX)
        d.polygon([(x, y), (x + 6, y + rng.randint(20, 70)), (x + 12, y)],
                  fill=(222, 212, 186))
    for _ in range(2200):                                          # lime grit
        x, y = rng.randrange(TEX), rng.randrange(TEX)
        d.point((x, y), fill=jitter((168, 152, 126), rng, 24))
    img.save(path, "PNG")
    return path


def poster() -> Path:
    """A sun-bleached print for the wall behind the table."""
    path = root() / "poster.png"
    if path.exists():
        return path
    rng = random.Random(5)
    img = aged_paper((TEX, TEX), rng, base=(226, 214, 186), warmth=26)
    d = ImageDraw.Draw(img)
    d.rectangle((24, 24, TEX - 24, TEX - 24), outline=(70, 56, 40), width=6)
    d.rectangle((44, 44, TEX - 44, TEX - 44), outline=(120, 96, 66), width=2)
    d.text((96, 84), "SALOON", font=_font(112), fill=(64, 46, 34))
    d.text((96, 232), "NO TILL", font=_font(56), fill=(92, 62, 44))
    d.text((96, 300), "NO REST", font=_font(56), fill=(92, 62, 44))
    d.text((96, 388), "Poker up to $100", font=_font(38), fill=(92, 62, 44))
    pip(d, 2, TEX / 2, 190, 34, (120, 42, 34))
    d.line((96, 360, TEX - 96, 360), fill=(120, 96, 66), width=2)
    for _ in range(700):                                            # foxing
        x, y = rng.randrange(TEX), rng.randrange(TEX)
        d.ellipse((x, y, x + 2, y + 2), fill=(198, 182, 150))
    for _ in range(60):                                           # wormholes
        x, y = rng.randrange(TEX), rng.randrange(TEX)
        d.ellipse((x, y, x + 3, y + 3), fill=(150, 136, 110))
    img.save(path, "PNG")
    return path


def _centred(d: ImageDraw.ImageDraw, cx: int, cy: int, text: str,
             font, fill) -> None:
    """Draw ``text`` dead centre of ``(cx, cy)``, whatever font was found."""
    box = d.textbbox((0, 0), text, font=font)
    d.text((cx - (box[0] + box[2]) / 2, cy - (box[1] + box[3]) / 2),
           text, font=font, fill=fill)


def num_plate(number: int) -> Path:
    """Cream plaque carrying one slot number, printed on the felt."""
    path = root() / f"num{number}.png"
    if path.exists():
        return path
    rng = random.Random(11 + number)
    img = aged_paper((128, 128), rng, base=PAPER, warmth=8)
    d = ImageDraw.Draw(img)
    d.rectangle((3, 3, 124, 124), outline=INK, width=3)
    d.rectangle((10, 10, 117, 117), outline=(150, 140, 122), width=1)
    _centred(d, 64, 66, str(number), _font(86), INK)
    speckle(img, rng, 120, (192, 184, 162), radius=1)
    img.save(path, "PNG")
    return path


def status_plate(draw: bool) -> Path:
    """The plate under a slot: ink 'KEEP' on paper, or cream 'DRAW' on clay."""
    path = root() / ("status_draw.png" if draw else "status_keep.png")
    if path.exists():
        return path
    rng = random.Random(23 if draw else 29)
    if draw:
        img = Image.new("RGB", (256, 110), (146, 46, 36))
        ink, edge = (238, 230, 209), (96, 26, 20)
    else:
        img = aged_paper((256, 110), rng, base=PAPER, warmth=10)
        ink, edge = INK, (58, 74, 128)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 255, 109), outline=edge, width=5)
    d.rectangle((10, 10, 245, 99), outline=ink, width=1)
    _centred(d, 128, 57, "DRAW" if draw else "KEEP", _font(62), ink)
    speckle(img, rng, 220, ((190, 176, 152) if not draw else (110, 32, 26)),
            radius=1)
    img.save(path, "PNG")
    return path


def chip() -> Path:
    """Red clay chip face, edge spots worn white."""
    path = root() / "chip.png"
    if path.exists():
        return path
    rng = random.Random(3)
    img = Image.new("RGB", (256, 256), (40, 34, 30))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, 248, 248), fill=(158, 44, 36))
    d.ellipse((28, 28, 228, 228), fill=(188, 176, 148))
    d.ellipse((44, 44, 212, 212), fill=(158, 44, 36))
    for a in range(0, 360, 45):                                   # edge spots
        x = 128 + 108 * math.cos(math.radians(a))
        y = 128 + 108 * math.sin(math.radians(a))
        d.ellipse((x - 12, y - 12, x + 12, y + 12), fill=(236, 228, 206))
    d.ellipse((78, 78, 178, 178), fill=(196, 186, 158))
    d.text((104, 100), "10", font=_font(48), fill=(96, 36, 28))
    speckle(img, rng, 700, (120, 36, 28), radius=1)
    img.save(path, "PNG")
    return path


def box() -> Path:
    """Paste-pack box: the pack that sits at the side of the table."""
    path = root() / "box.png"
    if path.exists():
        return path
    rng = random.Random(17)
    img = Image.new("RGB", (256, 256), (154, 44, 36))
    d = ImageDraw.Draw(img)
    d.rectangle((10, 10, 246, 246), outline=(236, 228, 206), width=4)
    d.rectangle((30, 30, 226, 226), outline=(236, 228, 206), width=1)
    d.text((54, 60), "CLUB", font=_font(58), fill=(238, 230, 205))
    d.text((54, 130), "SALOON", font=_font(40), fill=(238, 230, 205))
    d.line((54, 118, 202, 118), fill=(238, 230, 205), width=2)
    for i, shape in enumerate((0, 1, 2, 3)):
        pip(d, shape, 70 + i * 44, 206, 14, (238, 230, 205))
    speckle(img, rng, 600, (110, 32, 26), radius=1)
    img.save(path, "PNG")
    return path


def ensure_assets() -> dict[str, Path]:
    """Build everything at once and hand back the paths the scene needs."""
    paths = {
        "floor": wood("floor_wood", (166, 138, 100), (96, 74, 50), 6, 12),
        "table": wood("table_wood", (104, 68, 44), (56, 34, 22), 4, 44),
        "back": card_back(),
        "felt": felt(),
        "plaster": plaster(),
        "poster": poster(),
        "chip": chip(),
        "box": box(),
        "status_keep": status_plate(False),
        "status_draw": status_plate(True),
    }
    for number in range(1, 6):
        paths[f"num{number}"] = num_plate(number)
    for rank in range(2, 15):
        for suit in range(4):
            paths[f"card:{rank}:{suit}"] = card_face(rank, suit)
    paths["cards"] = root() / "cards"
    return paths
