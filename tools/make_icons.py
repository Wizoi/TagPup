"""Draw the apps' icons: a paw print on a dog tag, orange for TagPup, teal for TagTuner; and Status's, the tag in
graphite with an amber pulse in place of the paw (owner, 2026-12-07).

    .venv/Scripts/python.exe tools/make_icons.py

Writes web/common/icons/tagpup.ico, tagtuner.ico and status.ico (16 to 256 pixels), and tagpup-mark.png, the header's
picture of TagPup's tag at 64 pixels (chrome.js shows it at 28), drawn by the same draw() as the .ico. They are
committed; run this again only to change them. Each page links its own as its tab's icon; scripts/install_app.py
also puts TagPup's and TagTuner's beside the launchers and gives the shortcuts it makes these icons. It also writes TagPup's at
the two sizes Chrome on Android asks a home-screen page for, beside the phone's page
(web/tagpup/mobile-icon-192.png and -512.png, named by web/tagpup/manifest.webmanifest).

The tag is one plate, a rounded rectangle with a darker rim, hung from a ball chain
whose two strands rise from its hole and leave the top of the square. Up to 32 pixels
the chain would be grey speckle, so those sizes are the plate alone, filling the square. The manifest gives no `purpose`, so Android
shows the icons whole ("any") and crops none, on a white circle with the tag small inside it; so the manifest also
names a "maskable" icon (mobile-icon-maskable-512.png): the app's dark colour to the edges and the tag larger, which the
phone crops to its own shape with no white behind it. (A launcher never shows a clear background for a home-screen page.)
"""

import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(ROOT, "web", "common", "icons")
COLOURS = {"tagpup": (232, 131, 58), "tagtuner": (42, 157, 143)}
#: Status's plate, graphite, and its pulse, the theme's amber (web/common/theme.css --accent); its rim light, so the
#: dark plate keeps its edge on a dark tab strip.
STATUS = (58, 58, 60)
STATUS_RIM = (138, 146, 158, 255)
AMBER = (242, 177, 52, 255)
SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
MARK_SIZE = 64   # the header's picture, shown at 28 px
SCALE = 4   # drawn large and scaled down, for smooth edges
PHONE = os.path.join(ROOT, "web", "tagpup")
PHONE_SIZES = (192, 512)
MASKABLE = (26, 26, 26, 255)  # the manifest's theme_color, #1A1A1A (the theme's --bg-secondary)
MASKABLE_GROWTH = 1.0  # the plate fills the icon as the plain one does, with no white circle shrinking it; its corners stay inside a circle
SMALL = 32  # this size and under: the plate alone
CHAIN = (138, 146, 158, 255)  # steel grey, seen on a dark page and a light one
WHITE = (255, 255, 255, 255)
PLATE = (54, 52, 202, 252)  # the plate's box on the 256 grid
HOLE = (128, 80, 11)  # the hole: centre and radius


def box(x0, y0, x1, y1):
    return [v * SCALE for v in (x0, y0, x1, y1)]


def disc(pen, x, y, r, fill):
    pen.ellipse(box(x - r, y - r, x + r, y + r), fill=fill)


def plate(colour, rim=None, pulse=False):
    """The plate, its rim, its hole and the paw on it (or the pulse), on a clear square."""
    image = Image.new("RGBA", (256 * SCALE, 256 * SCALE), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    rim = rim or tuple(int(c * 0.72) for c in colour[:3]) + (255,)
    x0, y0, x1, y1 = PLATE
    pen.rounded_rectangle(box(x0, y0, x1, y1), radius=40 * SCALE, fill=rim)
    pen.rounded_rectangle(box(x0 + 8, y0 + 8, x1 - 8, y1 - 8), radius=32 * SCALE, fill=colour)
    hx, hy, hr = HOLE
    disc(pen, hx, hy, hr + 5, rim)
    disc(pen, hx, hy, hr, (0, 0, 0, 0))
    if pulse:
        # The Status line of the pages' icons (web/common/icons/icons.svg#status), across the plate below the hole.
        line = [(70 + (u - 2) * 5.8, 170 + (v - 12) * 5.8) for u, v in ((2, 12), (6, 12), (9, 5), (15, 19), (18, 12), (22, 12))]
        pen.line([(x * SCALE, y * SCALE) for x, y in line], fill=AMBER, width=16 * SCALE, joint="curve")
        return image
    # The paw: a pad and four toes.
    pen.ellipse(box(95, 172, 161, 226), fill=WHITE)
    for cx, cy in ((84, 156), (111, 130), (145, 130), (172, 156)):
        pen.ellipse(box(cx - 12, cy - 16, cx + 12, cy + 16), fill=WHITE)
    return image


def chain():
    """Two strands of ball chain, from the plate's hole up and out of the square."""
    image = Image.new("RGBA", (256 * SCALE, 256 * SCALE), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    hx, hy, _ = HOLE
    step, rise, spread = 12.5, 0.89, 0.46  # a ball every 12.5 units, along a line this steep
    k = 0
    while hy - k * step * rise > -6:
        for side in (-1, 1):
            disc(pen, hx + side * k * step * spread, hy - k * step * rise, 5, CHAIN)
        k += 1
    return image


def draw(colour, size, **look):
    """The icon at one size: the chain behind the plate, seen through its hole; small, the plate alone."""
    tag = plate(colour, **look)
    if size <= SMALL:
        x0, y0, x1, y1 = PLATE
        side = y1 - y0
        left = (x0 + x1 - side) // 2
        return tag.crop(box(left, y0, left + side, y1)).resize((size, size), Image.LANCZOS)
    image = chain()
    image.alpha_composite(tag)
    return image.resize((size, size), Image.LANCZOS)


def draw_maskable(colour, size):
    """The tag on the app's dark colour to every edge, larger than the plain icon, for the phone to crop."""
    whole = size * 2
    side = int(whole * MASKABLE_GROWTH)
    grown = draw(colour, whole).resize((side, side), Image.LANCZOS)
    off = (side - whole) // 2
    image = Image.new("RGBA", (whole, whole), MASKABLE)
    image.alpha_composite(grown.crop((off, off, off + whole, off + whole)))
    return image.resize((size, size), Image.LANCZOS)


def main():
    os.makedirs(FOLDER, exist_ok=True)
    for name, colour in COLOURS.items():
        path = os.path.join(FOLDER, name + ".ico")
        images = [draw(colour + (255,), side) for side, _ in SIZES]
        images[-1].save(path, sizes=SIZES, append_images=images[:-1])
        print(path)
    path = os.path.join(FOLDER, "tagpup-mark.png")
    draw(COLOURS["tagpup"] + (255,), MARK_SIZE).save(path, optimize=True)
    print(path)
    path = os.path.join(FOLDER, "status.ico")
    images = [draw(STATUS + (255,), side, rim=STATUS_RIM, pulse=True) for side, _ in SIZES]
    images[-1].save(path, sizes=SIZES, append_images=images[:-1])
    print(path)
    for size in PHONE_SIZES:
        path = os.path.join(PHONE, "mobile-icon-%d.png" % size)
        draw(COLOURS["tagpup"] + (255,), size).save(path, optimize=True)
        print(path)
    path = os.path.join(PHONE, "mobile-icon-maskable-512.png")
    draw_maskable(COLOURS["tagpup"] + (255,), 512).save(path, optimize=True)
    print(path)


if __name__ == "__main__":
    main()
