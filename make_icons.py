"""One-time helper: draws the 4 app icons into static/img/.  Run: pip install pillow && python make_icons.py"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "static" / "img"
TOP, BOTTOM = (37, 99, 235), (6, 182, 212)  # brand blue → cyan


def icon(size: int, rounded: bool, heart_scale: float) -> Image.Image:
    s = size * 4  # draw 4x bigger, shrink → smooth edges
    grad = Image.new("RGB", (s, s))
    d = ImageDraw.Draw(grad)
    for y in range(s):
        t = y / s
        d.line([(0, y), (s, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s, s], radius=s // 4 if rounded else 0, fill=255)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    # white heart: two circles + the shape joining them to the bottom tip (lines tangent to the circles)
    h = ImageDraw.Draw(img)
    w = s * heart_scale
    r = w * 0.25
    cx, cy = s / 2, s / 2 - w * 0.12
    tip = (cx, cy + w * 0.62)
    pts = []
    for side in (-1, 1):
        ccx = cx + side * r  # circle centre
        dx, dy = tip[0] - ccx, tip[1] - cy
        d = math.hypot(dx, dy)
        a = math.atan2(dy, dx) - side * math.acos(r / d)  # tangent point seen from the tip
        pts.append((ccx + r * math.cos(a), cy + r * math.sin(a)))
    h.polygon([(cx - r, cy), pts[0], tip, pts[1], (cx + r, cy)], fill="white")
    for side in (-1, 1):
        h.ellipse([cx + side * r - r, cy - r, cx + side * r + r, cy + r], fill="white")
    return img.resize((size, size), Image.LANCZOS)


OUT.mkdir(parents=True, exist_ok=True)
icon(192, True, 0.62).save(OUT / "icon-192.png")
icon(512, True, 0.62).save(OUT / "icon-512.png")
icon(512, False, 0.45).save(OUT / "icon-maskable-512.png")   # Android crops corners → keep heart in safe zone
icon(180, False, 0.55).convert("RGB").save(OUT / "apple-touch-icon.png")  # iPhone rounds corners itself
print("4 icons saved in", OUT)