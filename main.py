#!/usr/bin/env python3
"""One wordless picture: Santa's reindeer caught napping on Christmas Eve.

Pure-stdlib deterministic rasterizer (2x supersampled) + PNG encoder.
Writes /output/entry.png (1024x1024). No network, no wall clock, fixed seed.
"""
import math
import os
import struct
import sys
import zlib

W = H = 1024
SS = 2                      # supersample factor
CW, CH = W * SS, H * SS    # canvas size


def C(hexs):
    return (int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# palette
INK = C("2b1a2e")        # warm dark outline
SKY_TOP = C("101a45")
SKY_MID = C("1d3572")
SKY_LOW = C("3a5f9e")
MOON = C("ffe9b0")
MOON_D = C("f2cf7e")
PINE = C("123c3a")
PINE_L = C("1d5a50")
SNOW = C("eef4ff")
SNOW_SH = C("b9cdef")
SNOW_DP = C("8fb0dd")
BROWN = C("9a5a33")
BROWN_D = C("7a421f")
BROWN_L = C("c07f47")
CREAM = C("f6e3c2")
CREAM_D = C("e8c795")
ANTLER = C("d9b380")
ANTLER_D = C("b98d54")
RED = C("c1272d")
RED_D = C("8f1a22")
RED_L = C("e8453c")
GOLD = C("f2b63c")
GOLD_L = C("ffd873")
GREEN = C("1e7a4a")
GREEN_D = C("145c36")
GREEN_L = C("35a862")
PINK = C("f28bb4")
NOSE = C("e8323a")
TEAL = C("2a9db8")
PURPLE = C("7a4fa3")
WHITE = C("ffffff")


class Canvas:
    def __init__(self):
        self.rows = [bytearray(CW * 3) for _ in range(CH)]

    def span(self, y, x0, x1, col):
        if y < 0 or y >= CH:
            return
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        row = self.rows[y]
        row[x0 * 3:(x1 + 1) * 3] = bytes(col) * (x1 - x0 + 1)

    def rect(self, x, y, w, h, col):
        x0, y0 = int(x * SS), int(y * SS)
        x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self.span(yy, x0, x1, col)

    def ellipse(self, cx, cy, rx, ry, col, outline=None, ow=5):
        if outline is not None:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline)
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(cy - ry), int(cy + ry)
        for yy in range(y0, y1 + 1):
            t = (yy - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self.span(yy, int(cx - dx), int(cx + dx), col)

    def circle(self, cx, cy, r, col, outline=None, ow=5):
        self.ellipse(cx, cy, r, r, col, outline, ow)

    def ring(self, cx, cy, r, wdt, col):
        cx, cy, r, wdt = cx * SS, cy * SS, r * SS, wdt * SS
        ri = r - wdt
        for yy in range(int(cy - r), int(cy + r) + 1):
            dy = yy - cy
            if abs(dy) > r:
                continue
            dxo = math.sqrt(r * r - dy * dy)
            if abs(dy) < ri:
                dxi = math.sqrt(ri * ri - dy * dy)
                self.span(yy, int(cx - dxo), int(cx - dxi), col)
                self.span(yy, int(cx + dxi), int(cx + dxo), col)
            else:
                self.span(yy, int(cx - dxo), int(cx + dxo), col)

    def poly(self, pts, col, outline=None, ow=5):
        P = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in P]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(P)
            for i in range(n):
                x1, y1 = P[i]
                x2, y2 = P[(i + 1) % n]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i]), int(xs[i + 1]), col)
        if outline is not None:
            self.line(pts + [pts[0]], ow, outline)

    def line(self, pts, wdt, col):
        """Thick polyline: stamp circles along each segment."""
        r = wdt / 2.0
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / max(1.0, r * 0.55)))
            for s in range(steps + 1):
                t = s / steps
                self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, col)

    def curve(self, p0, p1, p2, wdt, col, p3=None):
        pts = []
        for i in range(41):
            t = i / 40.0
            if p3 is None:
                x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
                y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            else:
                x = ((1 - t) ** 3 * p0[0] + 3 * (1 - t) ** 2 * t * p1[0]
                     + 3 * (1 - t) * t * t * p2[0] + t ** 3 * p3[0])
                y = ((1 - t) ** 3 * p0[1] + 3 * (1 - t) ** 2 * t * p1[1]
                     + 3 * (1 - t) * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        self.line(pts, wdt, col)
        return pts

    def arc(self, cx, cy, r, a0, a1, wdt, col, ry=None):
        pts = []
        steps = 36
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + r * math.cos(a), cy + (ry or r) * math.sin(a)))
        self.line(pts, wdt, col)


class RNG:
    def __init__(self, seed):
        self.s = seed & 0xFFFFFFFF

    def next(self):
        self.s = (self.s * 1664525 + 1013904223) & 0xFFFFFFFF
        return self.s / 4294967296.0

    def between(self, a, b):
        return a + (b - a) * self.next()


cv = Canvas()
rng = RNG(20261220)


def pine(x, base, h, col, col_l):
    w = h * 0.42
    cv.rect(x - h * 0.035, base - h * 0.10, h * 0.07, h * 0.12, C("4a2f1d"))
    for i, (fy, fw) in enumerate([(0.0, 1.0), (0.30, 0.78), (0.58, 0.52)]):
        yb = base - h * fy
        yt = base - h * (fy + 0.48)
        hw = w * fw / 2
        cv.poly([(x - hw, yb), (x + hw, yb), (x, yt)], col if i % 2 == 0 else col_l)
        # snow dusting on the tier
        cv.poly([(x - hw * 0.55, yb - h * 0.055), (x + hw * 0.2, yb - h * 0.055),
                 (x - hw * 0.1, yb - h * 0.16)], SNOW)


def present(x, y, w, h, box, ribbon, tilt=0):
    cv.rect(x, y, w, h, box)
    cv.rect(x, y, w, 5, INK)
    cv.rect(x, y + h - 5, w, 5, INK)
    cv.rect(x, y, 5, h, INK)
    cv.rect(x + w - 5, y, 5, h, INK)
    cv.rect(x + w / 2 - 6, y, 12, h, ribbon)
    cv.rect(x, y + h * 0.30, w, 11, ribbon)
    cv.ellipse(x + w / 2 - 15, y - 8, 16, 10, ribbon, INK, 3)
    cv.ellipse(x + w / 2 + 15, y - 8, 16, 10, ribbon, INK, 3)


def bell(x, y, r=13):
    cv.circle(x, y, r, GOLD, INK, 3.5)
    cv.ellipse(x - r * 0.35, y - r * 0.4, r * 0.32, r * 0.22, GOLD_L)
    cv.line([(x - r * 0.7, y + r * 0.45), (x + r * 0.7, y + r * 0.45)], 4, INK)
    cv.circle(x, y + r * 0.62, r * 0.18, INK)


def antler(base, lean, scale, col=ANTLER):
    """Branching antler from base point, leaning sideways."""
    bx, by = base
    main = [(bx, by),
            (bx + lean * 26 * scale, by - 62 * scale),
            (bx + lean * 44 * scale, by - 128 * scale),
            (bx + lean * 52 * scale, by - 188 * scale)]
    cv.line(main, 15 * scale, INK)
    cv.line(main, 9 * scale, col)
    tines = [
        (main[1], (bx + lean * 74 * scale, by - 96 * scale)),
        (main[2], (bx + lean * 96 * scale, by - 150 * scale)),
        (main[2], (bx + lean * 6 * scale, by - 176 * scale)),
        (main[1], (bx - lean * 16 * scale, by - 108 * scale)),
    ]
    for a, b in tines:
        mid = ((a[0] + b[0]) / 2 + lean * 6 * scale, (a[1] + b[1]) / 2 - 8 * scale)
        cv.curve(a, mid, b, 11 * scale, INK)
        cv.curve(a, mid, b, 6.5 * scale, col)
    return main


# ---------------------------------------------------------------- sky
for yy in range(H):
    t = yy / H
    if t < 0.45:
        col = mix(SKY_TOP, SKY_MID, t / 0.45)
    elif t < 0.72:
        col = mix(SKY_MID, SKY_LOW, (t - 0.45) / 0.27)
    else:
        col = mix(SKY_LOW, C("7d9cc9"), (t - 0.72) / 0.28)
    cv.rect(0, yy, W, 1, col)

# aurora ribbons (stepped translucent-looking bands)
for band, (col, amp, base) in enumerate([
        (C("173f5e"), 52, 116), (C("1c4f5e"), 44, 146), (C("245c58"), 36, 178)]):
    pts_top, pts_bot = [], []
    for x in range(-20, W + 21, 32):
        y = base + amp * math.sin(x / 240.0 + band * 0.7)
        pts_top.append((x, y))
        pts_bot.append((x, y + 22))
    cv.poly(pts_top + pts_bot[::-1], col)

# stars
for _ in range(210):
    x, y = rng.between(4, 1020), rng.between(4, 560)
    r = rng.between(1.2, 3.4)
    col = WHITE if rng.next() > 0.25 else GOLD_L
    cv.circle(x, y, r, col)
    if r > 2.9:
        cv.line([(x - 8, y), (x + 8, y)], 2.2, col)
        cv.line([(x, y - 8), (x, y + 8)], 2.2, col)

# moon + glow (top right)
for r, col in [(150, C("1c2f60")), (128, C("2e4a82")), (110, C("48659c"))]:
    cv.circle(856, 148, r, col)
cv.circle(856, 148, 88, MOON, INK, 5)
for cx, cy, r in [(824, 118, 17), (884, 176, 13), (862, 104, 9), (900, 128, 8),
                  (830, 188, 10)]:
    cv.circle(cx, cy, r, MOON_D)
cv.arc(856, 148, 88, 205, 320, 7, C("fff3cf"))   # rim light

# distant hills + pines
cv.ellipse(120, 760, 560, 190, C("5d7fb2"))
cv.ellipse(920, 780, 560, 200, C("54749f"))
for x, h in [(36, 300), (104, 216), (150, 150), (952, 262), (1002, 340),
             (896, 168), (700, 128), (640, 96)]:
    pine(x, 700, h, PINE, PINE_L)

# snow ground
cv.ellipse(512, 1080, 860, 430, SNOW)
cv.ellipse(180, 1010, 420, 210, C("f7faff"))
cv.ellipse(880, 1030, 430, 220, SNOW)
# drifts shading
cv.ellipse(90, 905, 210, 46, SNOW_SH)
cv.ellipse(950, 920, 220, 50, SNOW_SH)
cv.ellipse(520, 985, 330, 52, C("dce9fb"))
# warm lantern pool on snow (right) + cool moon pool (left)
for rx, ry, col in [(300, 62, C("e6e9dc")), (224, 46, C("f4e8cb")),
                     (152, 32, C("faeed2"))]:
    cv.ellipse(790, 742, rx, ry, col)
for rx, ry, col in [(300, 64, C("d7e5fa")), (210, 46, C("e4eefa"))]:
    cv.ellipse(330, 760, rx, ry, col)

# sleigh tracks + hoofprints in snow
cv.curve((1024, 806), (830, 838), (640, 812), 7, SNOW_DP)
cv.curve((1024, 842), (840, 874), (655, 848), 7, SNOW_DP)
for i in range(7):
    x = 120 + i * 62
    y = 852 + (18 if i % 2 else -6) + i * 4
    cv.ellipse(x, y, 15, 8, SNOW_DP)
    cv.ellipse(x + 8, y + 3, 9, 5, SNOW_SH)

# ================================================================ buddy reindeer
# standing behind, awake, harness on properly, hoof to forehead (facepalm)
BX, BY = 502, 436          # body centre
cv.ellipse(BX + 6, 668, 128, 24, SNOW_DP)                    # shadow
# far legs
cv.line([(BX - 62, BY + 66), (BX - 70, 648)], 30, INK)
cv.line([(BX - 62, BY + 66), (BX - 70, 648)], 21, BROWN_D)
cv.line([(BX + 66, BY + 66), (BX + 76, 648)], 30, INK)
cv.line([(BX + 66, BY + 66), (BX + 76, 648)], 21, BROWN_D)
cv.ellipse(BX - 70, 654, 24, 13, INK)
cv.ellipse(BX + 78, 654, 24, 13, INK)
# tail
cv.circle(BX + 118, BY - 34, 24, CREAM, INK, 4)
# body
cv.ellipse(BX, BY, 124, 92, BROWN, INK, 6)
cv.ellipse(BX - 8, BY + 38, 92, 52, CREAM)                   # belly
cv.ellipse(BX - 52, BY - 48, 62, 30, BROWN_L)                # back highlight
# harness done right: chest strap + bells
cv.curve((BX - 96, BY - 58), (BX - 118, BY + 6), (BX - 88, BY + 72), 26, INK)
cv.curve((BX - 96, BY - 58), (BX - 118, BY + 6), (BX - 88, BY + 72), 18, RED)
for bx_, by_ in [(BX - 112, BY - 18), (BX - 110, BY + 26), (BX - 96, BY + 64)]:
    bell(bx_, by_, 12)
cv.rect(BX - 122, BY + 38, 26, 22, GOLD)                     # buckle
cv.rect(BX - 116, BY + 43, 14, 12, RED_D)
# neck + head (tilted down toward sleeper)
cv.line([(BX - 84, BY - 52), (BX - 128, BY - 128)], 74, INK)
cv.line([(BX - 84, BY - 52), (BX - 128, BY - 128)], 60, BROWN)
HX, HY = BX - 148, BY - 158                                  # head centre
antler((HX + 26, HY - 42), 1, 0.78)
antler((HX - 16, HY - 48), -1, 0.78)
cv.ellipse(HX + 52, HY - 18, 30, 15, BROWN_D, INK, 4)        # far ear
cv.ellipse(HX, HY, 62, 56, BROWN, INK, 6)                    # skull
cv.ellipse(HX - 44, HY + 26, 42, 32, CREAM, INK, 5)          # muzzle
cv.circle(HX - 76, HY + 16, 15, C("5a3423"), INK, 4)         # nose
cv.ellipse(HX - 81, HY + 10, 5, 4, WHITE)
cv.arc(HX - 46, HY + 40, 18, 15, 120, 5, INK)                # flat unimpressed mouth
cv.ellipse(HX - 58, HY + 30, 7, 5, C("8a5a3a"))              # nostril
# half-lidded eye looking down-left at the sleeper
cv.ellipse(HX - 14, HY - 8, 15, 16, WHITE, INK, 4)
cv.circle(HX - 20, HY + 2, 7.5, INK)
cv.circle(HX - 23, HY - 1, 2.6, WHITE)
cv.line([(HX - 30, HY - 20), (HX + 2, HY - 13)], 8, INK)     # heavy lid
cv.line([(HX - 32, HY - 36), (HX + 4, HY - 26)], 7, BROWN_D)  # raised brow
cv.ellipse(HX + 38, HY + 6, 26, 13, BROWN, INK, 4)           # near ear, drooped
cv.ellipse(HX + 38, HY + 6, 14, 6, PINK)
# facepalm: front leg bent up, hoof pressed to forehead
cv.line([(BX - 70, BY + 58), (HX + 104, HY + 74), (HX + 44, HY - 30)], 34, INK)
cv.line([(BX - 70, BY + 58), (HX + 104, HY + 74), (HX + 44, HY - 30)], 24, BROWN)
cv.ellipse(HX + 34, HY - 40, 30, 20, C("4a2c1c"), INK, 4)    # hoof pressed to forehead
cv.line([(HX + 34, HY - 57), (HX + 34, HY - 24)], 5, INK)
# exasperation marks (shapes, no letters): sweat drop + vein puff
cv.poly([(HX + 88, HY - 66), (HX + 102, HY - 38), (HX + 74, HY - 38)], TEAL, INK, 3.5)
cv.circle(HX + 88, HY - 40, 13, TEAL)
cv.ellipse(HX + 84, HY - 46, 4, 6, WHITE)

# ================================================================ sleigh (waiting, right)
# sack of presents behind seat
cv.ellipse(902, 512, 96, 104, GREEN_D, INK, 6)
cv.ellipse(872, 478, 58, 62, GREEN)
cv.ellipse(936, 540, 52, 58, GREEN)
cv.curve((842, 452), (902, 420), (962, 452), 20, INK)
cv.curve((842, 452), (902, 420), (962, 452), 13, GOLD)
present(838, 392, 74, 62, RED, GOLD)
present(916, 404, 64, 54, TEAL, WHITE)
cv.circle(902, 388, 26, PURPLE, INK, 4)                      # bauble ball gift
cv.ellipse(893, 378, 8, 6, WHITE)
# seat back + body
cv.poly([(668, 560), (668, 470), (724, 438), (800, 452), (952, 470),
         (972, 560), (940, 636), (712, 636), (678, 606)], RED_D, INK, 6)
cv.poly([(684, 556), (686, 486), (730, 458), (800, 470), (936, 486),
         (954, 556), (928, 618), (720, 618), (694, 592)], RED)
cv.ellipse(818, 520, 128, 58, RED_L)                         # sheen
cv.curve((686, 486), (818, 442), (954, 486), 13, GOLD)       # gold trim
cv.curve((694, 592), (818, 632), (928, 592), 10, GOLD)
# empty seat cushion (nobody home — Santa is waiting too)
cv.ellipse(786, 502, 78, 27, GREEN_D, INK, 5)
cv.ellipse(786, 495, 78, 23, GREEN_L)
for gx in (726, 786, 846):
    cv.circle(gx, 494, 7, GOLD)
# holly sprig on sleigh side
for dx, dy, a in [(0, 0, 0), (-26, 10, 0), (26, 10, 0)]:
    cv.ellipse(818 + dx, 566 + dy, 26, 12, GREEN, INK, 3.5)
for dx, dy in [(-10, 16), (10, 16), (0, 26)]:
    cv.circle(818 + dx, 566 + dy, 10, NOSE, INK, 3)
# runners + struts
cv.curve((648, 668), (800, 700), (966, 668), 17, INK, (1006, 616))
cv.curve((648, 668), (800, 700), (966, 668), 10, GOLD, (1006, 616))
cv.curve((648, 668), (626, 640), (640, 612), 15, INK)
cv.curve((648, 668), (626, 640), (640, 612), 9, GOLD_L)
for sx in (716, 818, 918):
    cv.line([(sx, 624), (sx - 8, 678)], 15, INK)
    cv.line([(sx, 624), (sx - 8, 678)], 9, C("8a5a2a"))
# lantern on a post at sleigh front — warm glow
for r, col in [(72, C("3d4470")), (54, C("6d5c4e")), (38, C("b98d52"))]:
    cv.circle(640, 452, r, col)
cv.line([(668, 560), (644, 492)], 13, INK)
cv.line([(668, 560), (644, 492)], 8, C("5a3a22"))
cv.poly([(618, 470), (640, 438), (662, 470)], INK)
cv.rect(620, 470, 40, 52, GOLD)
cv.rect(620, 470, 40, 7, INK)
cv.rect(620, 515, 40, 7, INK)
cv.ellipse(640, 496, 13, 19, C("fff0b8"))
cv.ellipse(640, 500, 7, 12, C("ffb03a"))
cv.ring(640, 436, 11, 5, INK)
for a in range(0, 360, 45):                                  # glow rays
    x1 = 640 + 52 * math.cos(math.radians(a))
    y1 = 496 + 52 * math.sin(math.radians(a))
    x2 = 640 + 66 * math.cos(math.radians(a))
    y2 = 496 + 66 * math.sin(math.radians(a))
    cv.line([(x1, y1), (x2, y2)], 6, GOLD_L)

# slack harness traces: sleigh -> sleeper, sagging into the snow
cv.curve((676, 584), (560, 700), (452, 668), 15, INK)
cv.curve((676, 584), (560, 700), (452, 668), 9, RED_D)
cv.curve((676, 612), (580, 742), (470, 706), 13, INK)
cv.curve((676, 612), (580, 742), (470, 706), 8, RED)
bell(566, 690, 13)
bell(586, 724, 11)

# ================================================================ sleeping reindeer
# sprawled on its back in the snow, belly up, legs flopped
cv.ellipse(386, 826, 300, 52, SNOW_DP)                       # shadow hollow
cv.ellipse(386, 818, 268, 44, SNOW_SH)
# gift-sack pillow under the head
cv.ellipse(168, 736, 118, 82, GREEN_D, INK, 6)
cv.ellipse(140, 706, 76, 56, GREEN)
cv.ellipse(214, 762, 62, 48, GREEN)
cv.curve((92, 690), (168, 652), (244, 690), 16, INK)
cv.curve((92, 690), (168, 652), (244, 690), 10, GOLD)
present(66, 792, 78, 64, PURPLE, GOLD_L)
# tail puff
cv.circle(612, 742, 34, CREAM, INK, 5)
cv.circle(596, 724, 22, WHITE)
# hind legs kicked up / flopped (drawn before body so hips tuck in)
def leg_up(hip, knee, hoof, wdt=44):
    cv.line([hip, knee, hoof], wdt + 11, INK)
    cv.line([hip, knee, hoof], wdt, BROWN)
    cv.ellipse(hoof[0], hoof[1], 30, 21, C("4a2c1c"), INK, 5)
    cv.line([(hoof[0], hoof[1] - 18), (hoof[0], hoof[1] + 14)], 6, INK)
    cv.ellipse(hoof[0] - 10, hoof[1] - 8, 8, 5, C("7a5238"))

leg_up((540, 700), (612, 596), (576, 500))                   # hind leg up, bent
leg_up((500, 726), (586, 668), (668, 612), 40)              # hind leg flopped sideways
# body: big belly-up oval
cv.ellipse(402, 716, 238, 142, BROWN, INK, 7)
cv.ellipse(402, 690, 196, 112, BROWN_L)
cv.ellipse(402, 682, 136, 86, CREAM, INK, 5)                # cream belly
cv.ellipse(402, 668, 100, 60, C("fbf0d8"))
cv.arc(402, 716, 224, 25, 155, 16, BROWN_D, ry=130)          # underside shading
cv.arc(402, 716, 230, 205, 300, 10, BROWN_L, ry=136)         # rim light
# belly fur tufts
for cx, cy in [(322, 716), (404, 736), (478, 706)]:
    cv.poly([(cx - 20, cy), (cx - 6, cy - 16), (cx + 2, cy - 2),
             (cx + 12, cy - 18), (cx + 22, cy)], CREAM_D)
# front legs curled in the air
leg_up((282, 660), (228, 548), (262, 452), 40)               # front leg curled
leg_up((352, 640), (366, 532), (446, 474), 38)               # front leg flopped over
# half-on harness: one strap across the belly, buckled askew...
cv.curve((286, 612), (402, 668), (522, 600), 40, INK)
cv.curve((286, 612), (402, 668), (522, 600), 29, RED)
cv.curve((286, 612), (402, 668), (522, 600), 8, RED_L)
cv.rect(386, 622, 44, 36, GOLD)                              # big buckle
cv.rect(386, 622, 44, 36, INK)
cv.rect(394, 629, 28, 22, RED_D)
cv.line([(408, 629), (408, 651)], 6, GOLD_L)
for bx_, by_ in [(316, 630), (492, 618)]:
    bell(bx_, by_, 15)
# ...and the other strap undone, trailing off into the snow
cv.curve((500, 640), (596, 760), (690, 806), 30, INK)
cv.curve((500, 640), (596, 760), (690, 806), 21, RED)
cv.rect(676, 790, 40, 30, GOLD)
cv.rect(684, 797, 24, 16, SNOW)
for i in range(5):                                           # strap holes
    t = i / 4.0
    cv.circle(540 + 118 * t, 700 + 96 * t * t, 5, INK)
bell(636, 788, 13)

# neck + head resting sideways on the sack
cv.line([(252, 676), (196, 640)], 96, INK)
cv.line([(252, 676), (196, 640)], 80, BROWN)
# collar askew, half slipped off, bells hanging
cv.curve((238, 596), (286, 660), (252, 724), 34, INK)
cv.curve((238, 596), (286, 660), (252, 724), 24, RED)
bell(262, 728, 15)
bell(282, 664, 13)
# antlers tangled with tinsel + baubles (behind skull)
antler((196, 566), -1, 1.06)
antler((252, 556), 1, 0.96)
# tinsel swag between antlers
tpts = cv.curve((128, 452), (206, 540), (292, 440), 7, GOLD)
for i in range(1, 10):
    x, y = tpts[i * 4]
    col = [NOSE, TEAL, GOLD_L, PINK][i % 4]
    cv.circle(x, y + 16, 13, col, INK, 3.5)
    cv.ellipse(x - 4, y + 11, 4, 3, WHITE)
    cv.line([(x, y + 2), (x, y + 6)], 4, INK)
# skull, tilted, cheek squished on the sack
cv.ellipse(218, 634, 90, 78, BROWN, INK, 7)
cv.ellipse(192, 606, 58, 44, BROWN_L)
cv.ellipse(152, 670, 60, 46, CREAM, INK, 6)                  # muzzle
cv.ellipse(142, 656, 38, 27, C("fbf0d8"))
# glowing red nose (Rudolph on break)
cv.circle(104, 642, 38, C("d98a8a"))
cv.circle(104, 642, 27, NOSE, INK, 5)
cv.ellipse(94, 630, 10, 7, WHITE)
cv.ellipse(114, 654, 6, 4, C("ff8a8a"))
# closed eye: happy sleeping curve + lashes, cheek blush
cv.arc(222, 628, 30, 18, 162, 10, INK, ry=22)
for dx in (-22, 0, 22):
    cv.line([(222 + dx, 648), (222 + dx - 4, 661)], 6, INK)
cv.arc(222, 590, 32, 200, 330, 7, BROWN_D, ry=17)            # relaxed brow
cv.ellipse(258, 666, 27, 17, PINK)                           # blush
cv.ellipse(174, 692, 15, 9, C("8a5a3a"))                     # nostril
# open snoring mouth, tongue lolling out
cv.ellipse(164, 708, 31, 22, C("6d2a33"), INK, 5)
cv.ellipse(146, 730, 17, 27, PINK, INK, 4)
cv.line([(146, 712), (146, 746)], 5, C("d96a94"))
cv.ellipse(140, 718, 5, 8, C("ffb9d2"))
# drool drop + puddle
cv.poly([(128, 750), (140, 774), (116, 774)], TEAL, INK, 3.5)
cv.circle(128, 772, 12, TEAL)
cv.ellipse(128, 802, 34, 10, C("bfe3f2"))
# flopped ear
cv.ellipse(296, 616, 40, 19, BROWN_D, INK, 5)
cv.ellipse(296, 616, 24, 10, PINK)
# Santa hat slipped over the forehead / one antler
cv.poly([(172, 580), (274, 550), (322, 472), (360, 502), (304, 592),
         (218, 608)], RED, INK, 6)
cv.curve((172, 580), (236, 602), (304, 592), 34, INK)
cv.curve((172, 580), (236, 602), (304, 592), 24, WHITE)
cv.circle(358, 508, 27, WHITE, INK, 5)                       # pompom
cv.circle(348, 498, 12, C("e8eefc"))
# snore bubbles rising from the nose (shapes only, no letters)
for bx_, by_, r in [(76, 584, 15), (100, 528, 22), (78, 458, 30), (118, 382, 40)]:
    cv.ring(bx_, by_, r, 6, C("cfe8ff"))
    cv.ellipse(bx_ - r * 0.38, by_ - r * 0.42, r * 0.26, r * 0.16, WHITE)
    cv.circle(bx_ + r * 0.42, by_ + r * 0.36, r * 0.14, C("cfe8ff"))

# ================================================================ foreground props
# alarm clock ringing in the snow, ignored
AX, AY = 300, 884
for a in (205, 245, 295, 335):                               # ring motion arcs
    cv.arc(AX, AY, 92, a, a + 26, 7, GOLD)
cv.line([(AX - 34, AY + 52), (AX - 52, AY + 88)], 13, INK)
cv.line([(AX + 34, AY + 52), (AX + 52, AY + 88)], 13, INK)
cv.circle(AX - 44, AY - 62, 24, GOLD, INK, 5)                # bells
cv.circle(AX + 44, AY - 62, 24, GOLD, INK, 5)
cv.line([(AX - 30, AY - 48), (AX - 12, AY - 30)], 9, INK)
cv.line([(AX + 30, AY - 48), (AX + 12, AY - 30)], 9, INK)
cv.circle(AX, AY, 66, RED, INK, 6)
cv.circle(AX, AY, 52, C("fff6e0"))
for i in range(12):                                          # tick dots, no numerals
    a = math.radians(i * 30)
    cv.circle(AX + 42 * math.cos(a), AY + 42 * math.sin(a),
              4.5 if i % 3 else 6.5, INK)
cv.line([(AX, AY), (AX - 6, AY - 36)], 9, INK)               # hands: nearly midnight
cv.line([(AX, AY), (AX + 26, AY - 20)], 7, RED_D)
cv.circle(AX, AY, 8, GOLD, INK, 3)
# tipped cocoa mug + spill
cv.ellipse(508, 906, 66, 17, C("7a4a2a"))
cv.ellipse(478, 900, 30, 11, C("96603a"))
cv.poly([(540, 862), (596, 874), (590, 918), (546, 910)], TEAL, INK, 5)
cv.ellipse(568, 868, 29, 10, C("5a3423"), INK, 4)
cv.arc(596, 892, 20, -70, 80, 9, TEAL)
cv.circle(486, 892, 12, WHITE, INK, 3.5)                     # escaped marshmallow
# candy cane stuck in snow + spilling presents, foreground corners
cv.line([(918, 946), (918, 848)], 30, INK)
cv.line([(918, 946), (918, 848)], 21, WHITE)
cv.arc(890, 848, 28, 270, 90, 30, INK)
cv.arc(890, 848, 28, 270, 90, 21, WHITE)
for yy in range(866, 940, 26):
    cv.line([(906, yy), (930, yy - 13)], 11, RED)
cv.arc(890, 848, 28, 300, 360, 11, RED)
cv.arc(890, 848, 28, 20, 70, 11, RED)
present(742, 884, 92, 76, GREEN, RED_L)
present(150, 916, 84, 68, TEAL, GOLD)
cv.circle(96, 900, 24, RED_L, INK, 4)
cv.ellipse(88, 890, 7, 5, WHITE)
# holly + berries bottom-left
for dx, dy in [(0, 0), (34, 14), (-30, 16)]:
    cv.ellipse(56 + dx, 962 + dy, 30, 13, GREEN, INK, 3.5)
for dx, dy in [(0, 22), (20, 30), (-18, 32)]:
    cv.circle(56 + dx, 962 + dy, 11, NOSE, INK, 3)

# falling snow (front layer, sparse) + sparkles on drifts
for _ in range(150):
    x, y = rng.between(2, 1022), rng.between(2, 1010)
    cv.circle(x, y, rng.between(2.0, 5.2), WHITE)
for _ in range(26):
    x, y = rng.between(10, 1014), rng.between(740, 1006)
    cv.line([(x - 5, y), (x + 5, y)], 2.0, WHITE)
    cv.line([(x, y - 5), (x, y + 5)], 2.0, WHITE)


# ---------------------------------------------------------------- output
def downsample():
    out = []
    for y in range(H):
        r0 = cv.rows[2 * y]
        r1 = cv.rows[2 * y + 1]
        row = bytearray(W * 3)
        for x in range(W):
            i = 6 * x
            j = 3 * x
            row[j] = (r0[i] + r0[i + 3] + r1[i] + r1[i + 3] + 2) >> 2
            row[j + 1] = (r0[i + 1] + r0[i + 4] + r1[i + 1] + r1[i + 4] + 2) >> 2
            row[j + 2] = (r0[i + 2] + r0[i + 5] + r1[i + 2] + r1[i + 5] + 2) >> 2
        out.append(bytes(row))
    return out


def write_png(path, rows):
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    n = write_png(out, downsample())
    print(f"wrote {out} {W}x{H} {n} bytes")
