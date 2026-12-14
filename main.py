#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot presents its first sourdough.

Pure standard-library renderer. Draws vector shapes into a 2048x2048 pixel
buffer (2x supersampling), downscales to 1024x1024 for smooth anti-aliasing,
and writes a PNG to /output/entry.png (falling back to ./entry.png).
"""

import math
import os
import random
import struct
import zlib

W = 1024          # final image size (square)
SS = 2            # supersampling factor
S = W * SS        # internal buffer size


def mix(c1, c2, t):
    """Linearly blend two RGB tuples."""
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def rot_point(cx, cy, lx, ly, deg):
    """Rotate a local offset around a centre point (degrees, y down)."""
    a = math.radians(deg)
    ca = math.cos(a)
    sa = math.sin(a)
    return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)


class Canvas:
    """RGB pixel buffer with vector-shape drawing helpers.

    All public coordinates are in final-image space (0..1024); they are
    scaled by SS internally.
    """

    def __init__(self):
        self.px = bytearray(S * S * 3)

    # -- low level row spans -------------------------------------------------
    def _span(self, y, x0, x1, color):
        if y < 0 or y >= S:
            return
        if x0 < 0:
            x0 = 0
        if x1 >= S:
            x1 = S - 1
        if x1 < x0:
            return
        i = (y * S + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    def _blend_span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= S:
            return
        if x0 < 0:
            x0 = 0
        if x1 >= S:
            x1 = S - 1
        if x1 < x0:
            return
        px = self.px
        cr, cg, cb = color
        ia = 1.0 - alpha
        i = (y * S + x0) * 3
        for _ in range(x0, x1 + 1):
            px[i] = int(cr * alpha + px[i] * ia)
            px[i + 1] = int(cg * alpha + px[i + 1] * ia)
            px[i + 2] = int(cb * alpha + px[i + 2] * ia)
            i += 3

    def _row(self, y, x0, x1, color, alpha):
        if alpha >= 1.0:
            self._span(y, x0, x1, color)
        else:
            self._blend_span(y, x0, x1, color, alpha)

    # -- shapes --------------------------------------------------------------
    def rect(self, x0, y0, x1, y1, color, alpha=1.0, top=None, bottom=None):
        X0, Y0 = int(round(x0 * SS)), int(round(y0 * SS))
        X1, Y1 = int(round(x1 * SS)), int(round(y1 * SS))
        span = max(1, Y1 - Y0)
        for y in range(Y0, Y1 + 1):
            col = mix(top, bottom, (y - Y0) / span) if top else color
            self._row(y, X0, X1, col, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, top=None, bottom=None):
        CX, CY = cx * SS, cy * SS
        RX, RY = rx * SS, ry * SS
        for y in range(int(CY - RY), int(CY + RY) + 1):
            t = (y - CY) / RY
            if t < -1.0 or t > 1.0:
                continue
            half = RX * math.sqrt(1.0 - t * t)
            col = mix(top, bottom, (t + 1.0) / 2.0) if top else color
            self._row(y, int(round(CX - half)), int(round(CX + half)), col, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0, top=None, bottom=None):
        self.ellipse(cx, cy, r, r, color, alpha, top, bottom)

    def rounded_rect(self, x0, y0, x1, y1, r, color, alpha=1.0,
                     top=None, bottom=None):
        X0, Y0 = x0 * SS, y0 * SS
        X1, Y1 = x1 * SS, y1 * SS
        R = r * SS
        span = max(1.0, Y1 - Y0)
        for y in range(int(Y0), int(Y1) + 1):
            if y < Y0 + R:
                dy = Y0 + R - y
            elif y > Y1 - R:
                dy = y - (Y1 - R)
            else:
                dy = 0.0
            if dy > 0:
                inset = R - math.sqrt(max(0.0, R * R - dy * dy))
            else:
                inset = 0.0
            col = mix(top, bottom, (y - Y0) / span) if top else color
            self._row(y, int(round(X0 + inset)), int(round(X1 - inset)),
                      col, alpha)

    def polygon(self, points, color, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        y_lo = max(0, int(min(ys)))
        y_hi = min(S - 1, int(max(ys)))
        n = len(pts)
        for y in range(y_lo, y_hi + 1):
            nodes = []
            for i in range(n):
                xa, ya = pts[i]
                xb, yb = pts[(i + 1) % n]
                if (ya <= y < yb) or (yb <= y < ya):
                    nodes.append(xa + (y - ya) * (xb - xa) / (yb - ya))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._row(y, int(round(nodes[i])), int(round(nodes[i + 1])),
                          color, alpha)

    def capsule(self, x0, y0, x1, y1, r, color, alpha=1.0):
        """Thick line segment with round caps."""
        X0, Y0 = x0 * SS, y0 * SS
        X1, Y1 = x1 * SS, y1 * SS
        R = r * SS
        minx = max(0, int(min(X0, X1) - R - 1))
        maxx = min(S - 1, int(max(X0, X1) + R + 1))
        miny = max(0, int(min(Y0, Y1) - R - 1))
        maxy = min(S - 1, int(max(Y0, Y1) + R + 1))
        dx = X1 - X0
        dy = Y1 - Y0
        len2 = dx * dx + dy * dy
        if len2 == 0:
            len2 = 1.0
        r2 = R * R
        px = self.px
        cr, cg, cb = color
        ia = 1.0 - alpha
        for y in range(miny, maxy + 1):
            base = y * S * 3
            for x in range(minx, maxx + 1):
                t = ((x - X0) * dx + (y - Y0) * dy) / len2
                if t < 0.0:
                    t = 0.0
                elif t > 1.0:
                    t = 1.0
                qx = X0 + t * dx - x
                qy = Y0 + t * dy - y
                if qx * qx + qy * qy <= r2:
                    i = base + x * 3
                    if alpha >= 1.0:
                        px[i] = cr
                        px[i + 1] = cg
                        px[i + 2] = cb
                    else:
                        px[i] = int(cr * alpha + px[i] * ia)
                        px[i + 1] = int(cg * alpha + px[i + 1] * ia)
                        px[i + 2] = int(cb * alpha + px[i + 2] * ia)

    def stamp_path(self, points, r, color, alpha=1.0):
        """Stroke a polyline by stamping small circles along it."""
        for i in range(len(points) - 1):
            x0, y0 = points[i]
            x1, y1 = points[i + 1]
            dist = math.hypot(x1 - x0, y1 - y0)
            steps = max(1, int(dist / (r * 0.6)))
            for s in range(steps + 1):
                t = s / steps
                self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                            r, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, r, color, alpha=1.0):
        pts = []
        steps = 44
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.stamp_path(pts, r, color, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, color, alpha=1.0,
                    top=None, bottom=None):
        """Filled ellipse rotated by deg (positive = right side dips down)."""
        a = math.radians(deg)
        ca = math.cos(a)
        sa = math.sin(a)
        CX, CY = cx * SS, cy * SS
        RX, RY = rx * SS, ry * SS
        ext_x = math.sqrt((RX * ca) ** 2 + (RY * sa) ** 2)
        ext_y = math.sqrt((RX * sa) ** 2 + (RY * ca) ** 2)
        px = self.px
        ia = 1.0 - alpha
        for y in range(int(CY - ext_y), int(CY + ext_y) + 1):
            if y < 0 or y >= S:
                continue
            dy = y - CY
            base = y * S * 3
            for x in range(int(CX - ext_x), int(CX + ext_x) + 1):
                if x < 0 or x >= S:
                    continue
                dx = x - CX
                lx = dx * ca + dy * sa
                ly = -dx * sa + dy * ca
                q = (lx / RX) ** 2 + (ly / RY) ** 2
                if q <= 1.0:
                    col = mix(top, bottom, (ly / RY + 1.0) / 2.0) if top else color
                    i = base + x * 3
                    if alpha >= 1.0:
                        px[i] = col[0]
                        px[i + 1] = col[1]
                        px[i + 2] = col[2]
                    else:
                        px[i] = int(col[0] * alpha + px[i] * ia)
                        px[i + 1] = int(col[1] * alpha + px[i + 1] * ia)
                        px[i + 2] = int(col[2] * alpha + px[i + 2] * ia)

    def soft_shadow(self, cx, cy, rx, ry, alpha=0.18):
        self.ellipse(cx, cy, rx, ry, (70, 40, 25), alpha=alpha * 0.45)
        self.ellipse(cx, cy, rx * 0.78, ry * 0.78, (70, 40, 25),
                     alpha=alpha * 0.55)
        self.ellipse(cx, cy, rx * 0.55, ry * 0.6, (60, 35, 22),
                     alpha=alpha * 0.6)


# -- palette -----------------------------------------------------------------
CREAM = (255, 246, 230)
ENAMEL_TOP = (255, 248, 234)
ENAMEL_BOT = (238, 205, 164)
RIM = (214, 175, 128)
TERRA = (211, 106, 72)
TERRA_DARK = (176, 82, 52)
WOOD = (185, 120, 67)
WOOD_DARK = (138, 85, 39)
WOOD_LIGHT = (217, 154, 95)
FACE_TOP = (84, 58, 66)
FACE_BOT = (46, 36, 48)
GLOW = (255, 179, 71)
GLOW_SOFT = (255, 217, 160)
FLOUR = (255, 252, 246)
APRON = (255, 250, 240)


def splatter(cv, cx, cy, scale, rng, n=16):
    """Cluster of flour blobs around a point."""
    for _ in range(n):
        ang = rng.uniform(0, 6.283)
        d = rng.uniform(0, scale)
        x = cx + math.cos(ang) * d
        y = cy + math.sin(ang) * d * 0.72
        r = rng.uniform(3, 12) * (scale / 70.0 + 0.55)
        cv.ellipse(x, y, r, r * 0.8, FLOUR, alpha=rng.uniform(0.5, 0.95))


def cloud(cv, cx, cy, scale, alpha=0.45):
    """Puffy flour cloud made of overlapping soft circles."""
    blobs = [(-0.7, 0.12, 0.45), (-0.32, -0.26, 0.56), (0.14, -0.36, 0.62),
             (0.6, -0.08, 0.5), (0.36, 0.22, 0.46), (-0.12, 0.26, 0.52)]
    for dx, dy, r in blobs:
        cv.ellipse(cx + dx * scale, cy + dy * scale, r * scale,
                   r * scale * 0.78, (255, 250, 240), alpha=alpha)


def sparkle(cv, cx, cy, r, color=(255, 217, 138)):
    pts = [(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
           (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
           (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
           (cx - r * 0.22, cy - r * 0.22)]
    cv.polygon(pts, color, alpha=0.92)


def draw_background(cv):
    # warm kitchen wall
    cv.rect(0, 0, W, 824, None, top=(248, 231, 200), bottom=(238, 196, 144))
    # floor
    cv.rect(0, 820, W, W, None, top=(176, 106, 60), bottom=(138, 79, 42))
    for y in (862, 906, 956):
        cv.rect(0, y, W, y + 4, (110, 62, 34), alpha=0.45)
    for x, y in ((180, 824), (520, 824), (860, 824), (340, 866),
                 (700, 866), (120, 910), (470, 910), (820, 910)):
        cv.rect(x, y, x + 4, y + 40, (110, 62, 34), alpha=0.35)
    cv.rect(0, 800, W, 824, (206, 146, 90))  # baseboard

    # window with morning light (left)
    cv.rounded_rect(66, 86, 304, 364, 26, WOOD_DARK)
    cv.rounded_rect(78, 98, 292, 352, 20, WOOD)
    cv.rounded_rect(94, 114, 276, 336, 14, None,
                    top=(255, 238, 190), bottom=(255, 199, 132))
    cv.circle(218, 178, 58, (255, 243, 207), alpha=0.45)
    cv.circle(218, 178, 36, (255, 248, 222), alpha=0.95)
    cv.ellipse(150, 300, 70, 26, (244, 183, 110), alpha=0.8)   # distant hill
    cv.ellipse(245, 316, 62, 22, (232, 163, 96), alpha=0.8)
    cv.rect(178, 114, 192, 336, WOOD)
    cv.rect(94, 216, 276, 230, WOOD)
    cv.rounded_rect(56, 356, 314, 380, 10, WOOD_LIGHT)        # sill
    # shaft of sunlight across the room
    cv.polygon([(300, 150), (300, 340), (780, 824), (440, 824)],
               (255, 236, 190), alpha=0.10)

    # shelf with jars (right)
    cv.rounded_rect(716, 192, 964, 214, 8, WOOD)
    cv.polygon([(736, 214), (736, 246), (766, 214)], WOOD_DARK)
    cv.polygon([(944, 214), (944, 246), (914, 214)], WOOD_DARK)
    jars = [(742, 122, 798, (233, 195, 154)), (818, 104, 886, (226, 178, 138)),
            (902, 136, 950, (238, 206, 168))]
    for x0, y0, x1, col in jars:
        cv.rounded_rect(x0, y0, x1, 194, 14, col)
        cv.rounded_rect(x0 - 3, y0 - 14, x1 + 3, y0 + 4, 8, TERRA)
        cv.ellipse((x0 + x1) / 2, 168, (x1 - x0) / 2 - 8, 20,
                   (255, 250, 240), alpha=0.55)

    # hanging pan + utensils (kept muted so the robot stays the focus)
    cv.capsule(852, 262, 852, 300, 7, (120, 96, 84))
    cv.circle(852, 356, 60, (128, 100, 88))
    cv.circle(852, 356, 46, (104, 80, 70))
    cv.capsule(84, 438, 272, 438, 6, WOOD_DARK)
    cv.capsule(132, 438, 132, 524, 7, (168, 162, 154))
    cv.ellipse(132, 552, 27, 31, (168, 162, 154))
    cv.ellipse(132, 548, 19, 23, (140, 134, 126))
    cv.capsule(220, 438, 220, 518, 7, WOOD)
    cv.rounded_rect(196, 518, 244, 580, 12, WOOD_LIGHT)

    # oven (right, behind the robot)
    cv.rounded_rect(764, 462, 974, 710, 26, (176, 106, 63))
    cv.ellipse(822, 492, 34, 12, (90, 60, 44))
    cv.ellipse(916, 492, 34, 12, (90, 60, 44))
    for x in (800, 852, 904):
        cv.circle(x, 528, 11, (90, 60, 44))
    cv.capsule(792, 552, 946, 552, 8, (120, 96, 84))
    cv.rounded_rect(796, 570, 942, 682, 18, FACE_BOT)
    cv.ellipse(869, 640, 58, 30, (255, 150, 70), alpha=0.35)

    # counter run behind the robot
    cv.rect(0, 706, W, 824, None, top=(193, 124, 72), bottom=(168, 100, 56))
    cv.rect(0, 690, W, 712, WOOD_LIGHT)
    for x in (60, 300, 700):
        cv.stamp_path([(x, 730), (x + 190, 730), (x + 190, 802),
                       (x, 802), (x, 730)], 3, (120, 72, 40), alpha=0.35)
        cv.circle(x + 168, 766, 6, (120, 72, 40), alpha=0.6)

    # round rug under the robot
    cv.ellipse(512, 932, 368, 64, (201, 111, 74), alpha=0.5)
    cv.ellipse(512, 932, 292, 48, (224, 160, 106), alpha=0.45)


def draw_robot_body(cv, rng):
    cv.soft_shadow(512, 908, 300, 46, alpha=0.30)

    # stubby legs and shoes
    cv.capsule(442, 812, 432, 872, 34, (226, 199, 164))
    cv.capsule(582, 812, 592, 872, 34, (226, 199, 164))
    cv.ellipse(424, 882, 80, 30, TERRA_DARK)
    cv.ellipse(600, 882, 80, 30, TERRA_DARK)
    cv.ellipse(400, 872, 44, 14, TERRA, alpha=0.9)
    cv.ellipse(576, 872, 44, 14, TERRA, alpha=0.9)
    splatter(cv, 430, 878, 34, rng, n=8)
    splatter(cv, 606, 878, 34, rng, n=8)

    # torso with a warm rim edge
    cv.rounded_rect(316, 449, 708, 861, 96, RIM)
    cv.rounded_rect(324, 457, 700, 853, 90, None,
                    top=ENAMEL_TOP, bottom=ENAMEL_BOT)
    cv.ellipse(392, 620, 42, 150, (255, 255, 250), alpha=0.35)  # side light
    cv.ellipse(648, 640, 34, 140, (196, 150, 104), alpha=0.30)  # side shade

    # apron: bib, skirt, straps, trim, pocket
    cv.capsule(436, 552, 458, 472, 15, (243, 222, 196))
    cv.capsule(588, 552, 566, 472, 15, (243, 222, 196))
    apron_pts = [(428, 540), (596, 540), (646, 820), (632, 856),
                 (392, 856), (378, 820)]
    cv.polygon(apron_pts, APRON)
    cv.ellipse(512, 700, 118, 150, (255, 255, 252), alpha=0.5)
    cv.stamp_path([(428, 542), (596, 542)], 5, TERRA, alpha=0.85)
    cv.stamp_path([(596, 542), (644, 822)], 5, TERRA, alpha=0.7)
    cv.stamp_path([(428, 542), (380, 822)], 5, TERRA, alpha=0.7)
    cv.stamp_path([(386, 848), (638, 848)], 5, TERRA, alpha=0.7)
    cv.circle(512, 585, 17, TERRA, alpha=0.9)          # little heart-ish badge
    cv.circle(503, 578, 10, TERRA, alpha=0.9)
    cv.circle(521, 578, 10, TERRA, alpha=0.9)
    # pocket with a wooden spoon poking out
    cv.capsule(535, 740, 565, 692, 8, WOOD_DARK)
    cv.ellipse(572, 678, 18, 24, WOOD_LIGHT)
    cv.ellipse(572, 674, 11, 16, WOOD)
    cv.rounded_rect(460, 718, 564, 802, 18, (247, 232, 210))
    cv.stamp_path([(460, 726), (564, 726)], 4, TERRA, alpha=0.8)
    cv.stamp_path([(464, 798), (560, 798)], 4, TERRA, alpha=0.6)
    # apron waist bow tied at the side
    cv.polygon([(638, 706), (684, 682), (688, 724)], TERRA)
    cv.polygon([(638, 706), (682, 736), (652, 752)], TERRA_DARK)
    cv.circle(638, 706, 11, TERRA_DARK)

    # flour all over the apron, including one clear handprint
    splatter(cv, 466, 756, 78, rng, n=22)
    splatter(cv, 596, 690, 52, rng, n=14)
    splatter(cv, 512, 640, 60, rng, n=12)
    cv.ellipse(424, 688, 24, 28, FLOUR, alpha=0.9)
    for dx, dy in ((-24, -30), (-8, -38), (9, -38), (24, -28)):
        cv.ellipse(424 + dx, 688 + dy, 8, 13, FLOUR, alpha=0.9)

    # neck ring
    cv.ellipse(512, 462, 98, 27, (201, 138, 90))
    cv.ellipse(512, 455, 98, 24, (222, 164, 112))


def draw_arms(cv):
    # straight, proud arms reaching out to hold the board from below
    for sx, sy, hx, hy in ((360, 625, 268, 572), (664, 625, 758, 634)):
        cv.capsule(sx, sy, hx, hy, 44, (180, 130, 88))
        cv.capsule(sx, sy, hx, hy, 37, (236, 198, 152))
        cv.circle(sx, sy, 47, TERRA)                   # shoulder joint
        cv.circle(sx, sy, 29, (232, 150, 110))
        cv.circle(sx, sy, 13, TERRA_DARK)
        cv.circle(hx, hy, 40, (246, 222, 188))         # mitten hand
        cv.ellipse(hx - 13, hy - 13, 15, 10, (255, 248, 232), alpha=0.8)


def draw_head(cv, rng):
    # tilted antenna with a flour-capped ball
    cv.capsule(508, 138, 572, 66, 10, WOOD_DARK)
    cv.circle(584, 56, 27, None, top=(232, 150, 110), bottom=TERRA_DARK)
    cv.ellipse(584, 40, 21, 12, FLOUR, alpha=0.92)
    cv.circle(574, 48, 7, (255, 240, 220), alpha=0.9)

    # ear caps
    for ex in (284, 740):
        cv.circle(ex, 302, 45, TERRA)
        cv.circle(ex, 302, 26, (242, 177, 131))
        cv.circle(ex, 302, 11, TERRA_DARK)
    splatter(cv, 284, 282, 26, rng, n=8)

    # head shell
    cv.rounded_rect(282, 118, 742, 452, 122, RIM)
    cv.rounded_rect(290, 126, 734, 444, 114, None,
                    top=ENAMEL_TOP, bottom=ENAMEL_BOT)
    cv.ellipse(356, 250, 34, 110, (255, 255, 250), alpha=0.4)

    # flour piled on top of the head, dripping down
    cv.ellipse(424, 136, 86, 20, FLOUR, alpha=0.92)
    cv.ellipse(578, 130, 66, 17, FLOUR, alpha=0.92)
    cv.ellipse(378, 162, 17, 27, FLOUR, alpha=0.85)
    cv.ellipse(652, 156, 14, 23, FLOUR, alpha=0.85)
    splatter(cv, 500, 150, 90, rng, n=14)

    # face screen
    cv.rounded_rect(348, 178, 676, 408, 72, None, top=FACE_TOP, bottom=FACE_BOT)
    cv.ellipse(512, 240, 150, 62, (255, 205, 150), alpha=0.10)

    # left eye: big, round, hopeful
    cv.ellipse(445, 285, 41, 49, GLOW, alpha=0.15)
    cv.ellipse(445, 285, 30, 39, GLOW)
    cv.ellipse(445, 278, 16, 24, (255, 205, 120))
    cv.circle(435, 264, 9, (255, 252, 244))
    cv.circle(456, 300, 5, (255, 240, 210), alpha=0.9)
    cv.arc(445, 250, 37, 19, 195, 345, 7, GLOW_SOFT)   # raised brow

    # right eye: squinting shut with pride (happy arc)
    cv.arc(588, 300, 41, 24, 185, 355, 15, GLOW, alpha=0.25)
    cv.arc(588, 300, 41, 24, 185, 355, 9, GLOW)
    cv.capsule(548, 254, 630, 238, 7, GLOW_SOFT)       # proud slanted brow

    # tiny nose, blushing cheeks
    cv.ellipse(514, 324, 9, 6, (255, 207, 135), alpha=0.9)
    cv.ellipse(396, 350, 34, 15, (255, 170, 160), alpha=0.5)
    cv.ellipse(634, 350, 34, 15, (255, 170, 160), alpha=0.5)

    # open grin
    mouth = []
    for i in range(25):
        a = math.radians(12 + (168 - 12) * i / 24)
        mouth.append((512 + 41 * math.cos(a), 338 + 33 * math.sin(a)))
    cv.polygon(mouth, (122, 58, 44))
    cv.ellipse(512, 360, 20, 10, (232, 138, 122))      # tongue
    cv.rounded_rect(489, 341, 535, 353, 5, (255, 250, 240))  # teeth
    cv.arc(512, 338, 41, 33, 12, 168, 6, GLOW)

    # flour smears across the face
    splatter(cv, 382, 208, 36, rng, n=16)
    splatter(cv, 512, 196, 26, rng, n=8)
    splatter(cv, 580, 386, 28, rng, n=10)
    cv.capsule(648, 206, 606, 258, 10, FLOUR, alpha=0.5)
    cv.capsule(372, 330, 404, 372, 8, FLOUR, alpha=0.45)


def draw_board_and_loaf(cv, rng):
    # board shadow cast onto the apron
    cv.capsule(205, 606, 835, 676, 22, (90, 55, 35), alpha=0.16)

    # wooden board, tilted so the loaf slides toward the right edge
    cv.capsule(185, 548, 839, 618, 29, WOOD_DARK)
    cv.capsule(185, 548, 839, 618, 24, WOOD)
    cv.capsule(205, 538, 820, 607, 10, WOOD_LIGHT, alpha=0.85)
    for off, alpha in ((6, 0.30), (14, 0.22)):
        pts = []
        for i in range(21):
            t = i / 20
            x = 215 + (810 - 215) * t
            y = 548 + off + 70 * t + 3 * math.sin(t * 9 + off)
            pts.append((x, y))
        cv.stamp_path(pts, 3, WOOD_DARK, alpha=alpha)
    cv.circle(196, 549, 9, WOOD_DARK)                  # handle hole

    # fingers curled over the front edge of the board
    for fx, fy in ((224, 574), (254, 577), (284, 581),
                   (738, 629), (768, 633), (798, 636)):
        cv.circle(fx, fy + 4, 15, (214, 175, 128))
        cv.circle(fx, fy, 15, (246, 222, 188))
        cv.ellipse(fx - 5, fy - 6, 6, 4, (255, 248, 232), alpha=0.35)

    # loaf shadow on the board, then the loaf itself, sliding right
    cv.ellipse(590, 600, 220, 30, (80, 45, 25), alpha=0.20)
    cx, cy, tilt = 578, 500, 13
    cv.rot_ellipse(cx, cy + 9, 237, 129, tilt, (138, 74, 30))
    cv.rot_ellipse(cx, cy, 235, 128, tilt, None,
                   top=(236, 168, 92), bottom=(168, 90, 34))
    # pale flour dusting baked onto the crust
    for lx, ly, rx, ry in ((-110, -58, 95, 32), (55, -72, 110, 34),
                           (155, -34, 62, 24), (-15, -22, 85, 28)):
        px_, py_ = rot_point(cx, cy, lx, ly, tilt)
        cv.rot_ellipse(px_, py_, rx, ry, tilt, FLOUR, alpha=0.38)
    # three separate diagonal scoring slashes, bloomed open
    for lx in (-132, -6, 120):
        for off, col, r, alpha in ((9, (154, 85, 34), 6, 0.5),
                                   (0, (248, 226, 186), 10, 1.0)):
            pts = []
            for i in range(15):
                t = -1.0 + 2.0 * i / 14
                pts.append(rot_point(cx, cy, lx + t * 46,
                                     -66 + off + t * 22 + 8 * t * t, tilt))
            cv.stamp_path(pts, r, col, alpha=alpha)
    # gentle shading curve at the near end of the loaf
    ex, ey = rot_point(cx, cy, 205, 18, tilt)
    cv.arc(ex, ey, 24, 44, -70, 90, 6, (154, 85, 34), alpha=0.35)
    # crust highlight along the top
    pts = [rot_point(cx, cy, lx, -108 + 0.0006 * lx * lx, tilt)
           for lx in range(-190, 201, 30)]
    cv.stamp_path(pts, 7, (255, 214, 150), alpha=0.65)
    splatter(cv, 470, 430, 55, rng, n=12)

    # crumbs escaping off the downhill end
    for x, y, r in ((858, 660, 9), (880, 712, 7), (850, 748, 6),
                    (894, 772, 5)):
        cv.circle(x, y, r, (214, 150, 84))


def draw_foreground(cv, rng):
    # flour clouds still hanging in the air
    cloud(cv, 282, 428, 52, alpha=0.22)
    cloud(cv, 726, 198, 42, alpha=0.22)
    cloud(cv, 248, 292, 38, alpha=0.18)
    cloud(cv, 812, 452, 34, alpha=0.18)

    # tipped-over flour bag, bottom left: the robot clearly lost this fight
    bag_cx, bag_cy, bag_tilt = 182, 852, -16
    outline = [rot_point(bag_cx, bag_cy + 5, lx, ly, bag_tilt)
               for lx, ly in ((-102, -80), (102, -80), (94, 80), (-94, 80))]
    cv.polygon(outline, (196, 164, 118))
    body = [rot_point(bag_cx, bag_cy, lx, ly, bag_tilt)
            for lx, ly in ((-100, -78), (100, -78), (92, 78), (-92, 78))]
    cv.polygon(body, (230, 207, 168))
    fold = [rot_point(bag_cx, bag_cy, lx, ly, bag_tilt)
            for lx, ly in ((38, -78), (100, -78), (92, 78), (46, 78))]
    cv.polygon(fold, (214, 186, 142))
    ox, oy = rot_point(bag_cx, bag_cy, 6, -76, bag_tilt)
    cv.rot_ellipse(ox, oy, 80, 25, bag_tilt, (138, 106, 66))
    cv.rot_ellipse(ox, oy - 3, 68, 19, bag_tilt, FLOUR, alpha=0.96)
    # terracotta label with a wheat stalk (no text)
    lx_, ly_ = rot_point(bag_cx, bag_cy, -6, 14, bag_tilt)
    cv.circle(lx_, ly_, 43, TERRA, alpha=0.92)
    top = rot_point(bag_cx, bag_cy, -6, -16, bag_tilt)
    bot = rot_point(bag_cx, bag_cy, -6, 44, bag_tilt)
    cv.capsule(top[0], top[1], bot[0], bot[1], 4, (255, 240, 214))
    for k in range(4):
        gy = -8 + k * 13
        for side in (-1, 1):
            gx, gy2 = rot_point(bag_cx, bag_cy, -6 + side * 13, gy, bag_tilt)
            cv.ellipse(gx, gy2, 11, 6, (255, 240, 214), alpha=0.95)
    # spilled flour pile and a dropped scoop
    cv.ellipse(322, 914, 118, 27, FLOUR, alpha=0.95)
    cv.ellipse(252, 928, 84, 20, FLOUR, alpha=0.9)
    splatter(cv, 330, 906, 70, rng, n=16)
    cv.capsule(306, 888, 362, 856, 8, WOOD)
    cv.ellipse(380, 850, 27, 18, WOOD_LIGHT)
    cv.ellipse(380, 846, 20, 12, FLOUR, alpha=0.95)

    # rolling pin abandoned on the floor, right
    cv.capsule(756, 866, 928, 896, 25, WOOD_DARK)
    cv.capsule(756, 866, 928, 896, 20, WOOD_LIGHT)
    cv.capsule(726, 860, 758, 866, 9, WOOD)
    cv.capsule(926, 896, 958, 902, 9, WOOD)
    splatter(cv, 845, 878, 55, rng, n=10)

    # floury footprints wandering away from the bag
    for x, y in ((392, 946), (486, 962), (586, 950)):
        cv.ellipse(x, y, 27, 11, FLOUR, alpha=0.6)
        cv.circle(x - 18, y - 12, 6, FLOUR, alpha=0.6)
        cv.circle(x, y - 15, 6, FLOUR, alpha=0.6)
        cv.circle(x + 18, y - 12, 6, FLOUR, alpha=0.6)

    # drifting flour motes everywhere around the robot
    for _ in range(110):
        ang = rng.uniform(0, 6.283)
        d = math.sqrt(rng.uniform(0, 1))
        x = 512 + math.cos(ang) * d * 440
        y = 440 + math.sin(ang) * d * 370
        r = rng.uniform(1.6, 4.6)
        cv.circle(x, y, r, FLOUR, alpha=rng.uniform(0.45, 0.9))

    # proud little sparkles around the loaf
    sparkle(cv, 298, 330, 26)
    sparkle(cv, 792, 352, 30)
    sparkle(cv, 688, 288, 19)
    sparkle(cv, 360, 238, 16)


def draw_scene(cv):
    rng = random.Random(20261214)
    draw_background(cv)
    draw_robot_body(cv, rng)
    draw_arms(cv)
    draw_head(cv, rng)
    draw_board_and_loaf(cv, rng)
    draw_foreground(cv, rng)


def downscale(px):
    """Average each 2x2 block of the supersampled buffer."""
    out = bytearray(W * W * 3)
    for y in range(W):
        row0 = (2 * y) * S * 3
        row1 = (2 * y + 1) * S * 3
        orow = y * W * 3
        for x in range(W):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            o = orow + 3 * x
            out[o] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) // 4
            out[o + 1] = (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) // 4
            out[o + 2] = (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) // 4
    return out


def write_png(path, pixels, width, height):
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)  # filter: none
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    canvas = Canvas()
    draw_scene(canvas)
    image = downscale(canvas.px)
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", image, W, W)
    except OSError:
        write_png("entry.png", image, W, W)


if __name__ == "__main__":
    main()
