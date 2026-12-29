"""The VR controllers in the look of the room: original cartoon models, laid out so that every stick, button and trigger
sits where it does on the real ones (positions only, from controllers.json; the shapes are our own).

blender -b --factory-startup -P blender/controllers.py [-- quest3 index ...]
    writes blender/out/ctl_*.bytes, ctl.json (which model is for which controller, and how its parts move) and
    renders/ctl_*.png; with names it only makes those, to look at.

Measurements are in millimetres in SteamVR's device space (x right, y up, z towards the player), or on the plate:
r right, d down towards the player, n out of the plate (towards the thumb). The left controller is the mirror image.
Each moving part is a mesh of its own, in its rest position: the mod moves it as SteamVR says the real one moves.
To add a controller: measure_controllers.py, then a line in SPECS. Without a SteamVR model to measure: controllers_extra.py.
"""
import json
import math
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy
from mathutils import Matrix, Quaternion, Vector
from toonkit import *
from room import C, SUN
from controllers_extra import EXTRA

MM = 0.001
with open(os.path.join(HERE, 'controllers.json')) as f:
    DATA = json.load(f)
DATA.update(EXTRA)


def dev(x, y, z):
    """Device space (mm) -> Blender space (m): x right, y forward, z up."""
    return Vector((x, -z, y)) * MM


class Plate:
    """The face with the buttons: its normal is the direction opposite to a button press."""
    def __init__(self, n, top):
        self.n = Vector(n).normalized()
        self.r = (Vector((1, 0, 0)) - self.n * self.n.x).normalized()
        self.d = self.r.cross(self.n)
        self.top = top
        ax = [Vector((v.x, -v.z, v.y)) for v in (self.r, -self.d, self.n)]
        self.M = Matrix(((*[a.x for a in ax], 0), (*[a.y for a in ax], 0), (*[a.z for a in ax], 0), (0, 0, 0, 1))) @ Matrix.Diagonal((MM, MM, MM, 1))

    def pl(self, r, d, n, rx=0, ry=0, rz=0):
        """Local frame on the plate (mm): x right, y away from the player, z out."""
        return self.M @ T(r, -d, n, rx, ry, rz)

    def on(self, p):
        v = Vector(p)
        return v.dot(self.r), v.dot(self.d), v.dot(self.n)

    def dev(self, r, d, n):
        """A point on the plate in device space."""
        return self.r * r + self.d * d + self.n * n


def loft(P, levels):
    """Stacked copies of an outline: levels are (inset in mm, height); round shoulders without a modifier."""
    n = len(P)
    if sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(P, P[1:] + P[:1])) < 0:
        P = P[::-1]
    V, F = [], []
    for ins, z in levels:
        for i in range(n):
            a, b, c = Vector(P[i - 1]), Vector(P[i]), Vector(P[(i + 1) % n])
            t = (c - a).normalized()
            V.append((b.x - t.y * ins, b.y + t.x * ins, z))
    for k in range(len(levels) - 1):
        for i in range(n):
            j = (i + 1) % n
            F.append((k * n + i, k * n + j, k * n + n + j, k * n + n + i))
    F.append(tuple(range(n - 1, -1, -1))); F.append(tuple(range((len(levels) - 1) * n, len(levels) * n)))
    return V, F


def oval(rx, ry, n=32, e=2.0):
    """An ellipse; larger e is boxier."""
    def sp(c):
        return math.copysign(abs(c) ** (2 / e), c)
    return [(rx * sp(math.cos(2 * math.pi * i / n)), ry * sp(math.sin(2 * math.pi * i / n))) for i in range(n)]


def handle(levels, n=28):
    """A grip: ovals (z, x, y, rx, ry) in device mm, from the front to the player."""
    V, F = [], []
    for z, x, y, rx, ry in levels:
        V += [tuple(dev(x + rx * math.cos(2 * math.pi * i / n), y + ry * math.sin(2 * math.pi * i / n), z)) for i in range(n)]
    m = len(levels)
    for k in range(m - 1):
        for i in range(n):
            a, b = k * n + i, k * n + (i + 1) % n
            F.append((a, b, b + n, a + n))
    F.append(tuple(range(n - 1, -1, -1))); F.append(tuple(range((m - 1) * n, m * n)))
    return V, F


def between(levels, z):
    """The grip's oval at z."""
    if z <= levels[0][0]:
        return (z, *levels[0][1:])
    for a, b in zip(levels, levels[1:]):
        if z <= b[0]:
            t = (z - a[0]) / (b[0] - a[0])
            return tuple(p + (q - p) * t for p, q in zip(a, b))
    return (z, *levels[-1][1:])


LETTER = dict(
    A=[[(-.55, -.8), (0, .85), (.55, -.8)], [(-.33, -.2), (.33, -.2)]],
    B=[[(-.45, -.8), (-.45, .8), (.2, .8), (.45, .55), (.4, .2), (.1, .05), (-.45, .05)], [(.1, .05), (.5, -.2), (.5, -.55), (.2, -.8), (-.45, -.8)]],
    X=[[(-.5, -.8), (.5, .8)], [(-.5, .8), (.5, -.8)]],
    Y=[[(-.5, .8), (0, 0), (.5, .8)], [(0, 0), (0, -.8)]],
    cross=[[(-.65, -.65), (.65, .65)], [(-.65, .65), (.65, -.65)]],
    circle=[[(.75 * math.cos(math.pi * i / 10), .75 * math.sin(math.pi * i / 10)) for i in range(21)]],
    square=[[(-.6, 0), (-.6, .6), (.6, .6), (.6, -.6), (-.6, -.6), (-.6, 0)]],
    triangle=[[(0, -.5), (-.75, -.5), (0, .8), (.75, -.5), (0, -.5)]])
CAPS = dict(A='leaf', B='red', X='blue', Y='orange', cross='blue', circle='red', square='pink', triangle='leaf')


class Ctl:
    """One controller being built; the left one is modelled as a right one and mirrored."""
    def __init__(self, family, side, plate, main, light, accent):
        self.K = Kit(3)
        self.family, self.side, self.plate = family, side, plate
        self.left = side == 'left'
        self.F = Matrix.Diagonal((-1, 1, 1, 1)) if self.left else Matrix.Identity(4)
        self.main, self.light, self.accent, self.ink = main, light, accent, C['dark']
        self.how = {}       # part -> how it moves

    def part(self, name, **how):
        self.K.group = f'ctl_{self.family}_{self.side}_{name}'
        if how:
            self.how[name] = how

    def add(self, VF, col, M, **kw):
        self.K.add(VF, col, self.F @ M, **kw)

    def stroke(self, P, M, **kw):
        # Letters must not be mirrored: the stroke is, the glyph is turned back by its caller.
        self.K.stroke(P, M=self.F @ M, **kw)

    def pl(self, r, d, n=None, **kw):
        return self.plate.pl(r, d, self.plate.top if n is None else n, **kw)

    # ---- pieces ------------------------------------------------------------------------------------------------

    def face(self, back):
        """A face on the back of the grip: things have faces here."""
        for s in (-1, 1):
            self.add(blob(4.6, 5.4, 2.2), C['white'], back(s * 5.6, 93, 15.0) @ T(ry=s * 16), smooth=True)
            self.add(blob(2.1, 2.8, 1.2), self.ink, back(s * 5.0, 92.2, 17.0) @ T(ry=s * 14), smooth=True, line=None)
        P = [(5.5 * t, -2.6 * (1 - t * t) , 0) for t in [i / 5 - 1 for i in range(11)]]
        self.stroke([(p[0], p[1], -0.055 * p[0] ** 2) for p in P], back(0, 103, 17.3), w=1.7, ink=INK)

    def socket(self, at, k=1.0):
        M = self.pl(at[0], at[1])
        self.add(lathe([(14 * k, 0), (14 * k, 1.3), (12.6 * k, 1.8), (11.5 * k, 0.9)], 24), self.accent, M, smooth=True)
        self.add(lathe([(11.6 * k, 0), (11.6 * k, 1.1)], 24), self.ink, M, line=None)

    def screws(self, *at):
        for q in at:
            self.add(lathe([(1.7, 0), (1.7, 0.9)], 10), C['steel'], self.pl(*q, self.plate.top + 0.4), angle=60)
            self.stroke([(-1, -0.6, 1.0), (1, 0.6, 1.0)], self.pl(*q, self.plate.top + 0.4), w=0.7, taper=False)

    def stick(self, name, at, k=1.0, lift=2.4, **how):
        """A skateboard wheel on its axle."""
        self.part(name, **how)
        M = self.pl(at[0], at[1])
        add, ink = self.add, self.ink
        add(lathe([(5 * k, -3), (4.6 * k, 6)], 14), ink, M, line=None)
        M = M @ T(z=lift) @ Matrix.Diagonal((k, k, k, 1))      # clear of its socket, also when tilted all the way
        add(lathe([(7, 3.2), (10.2, 4.2), (11.2, 6), (11.2, 8), (10, 10), (7.6, 10.6)], 22), self.light, M, smooth=True)
        add(lathe([(7.4, 10.2), (6.8, 10.9), (5.4, 9.6)], 20), self.accent, M, smooth=True, line=None)
        add(lathe([(5.6, 9.2), (5.6, 9.8)], 16), C['steel'], M, line=None)
        self.K.ring(7.4, self.F @ M @ T(z=10.7), w=0.7, n=20)
        self.K.ring(5.2, self.F @ M @ T(z=9.9), w=0.6, n=16)
        add(lathe([(2.0, 9.5), (2.0, 10.7)], 6), ink, M, line=None)

    def button(self, name, at, col, rad, gap, thick, letter=None, **how):
        """A cap floating on a dark stem. The gap under it is as deep as the press, so a pressed button rests on the
        plate and stays visible as a whole."""
        self.part(name, **how)
        M = self.pl(at[0], at[1])
        low = 0.8 + gap; high = low + thick
        self.add(lathe([(rad * 0.72, -2.5), (rad * 0.72, low + 0.3)], 18), self.ink, M, line=None)
        self.add(lathe([(rad * 0.9, low), (rad, low + 0.4), (rad, high - 1.2), (rad * 0.86, high - 0.2), (rad * 0.6, high)], 18), col, M, smooth=True)
        m = -1 if self.left else 1
        for s in LETTER.get(letter, []):
            self.stroke([(m * x * rad * 0.62, y * rad * 0.62, high + 0.15) for x, y in s], M, w=1.0 if letter in ('B', 'circle', 'square', 'triangle') else 1.25, taper=False, ink=C['white'])

    def well(self, at, rad):
        self.part('body')
        self.add(lathe([(rad, 0.2), (rad, 0.7)], 20), self.ink, self.pl(at[0], at[1]), line=None)

    def lines(self, at, high, n):
        """The menu button's stripes."""
        for y in ((-1.2, 1.2) if n == 2 else (-1.4, 0, 1.4)):
            self.stroke([(-1.8, y, high), (1.8, y, high)], self.pl(at[0], at[1]), w=0.8, taper=False)

    def star(self, at, z):
        star = [((2.9 if i % 2 == 0 else 1.25) * math.sin(math.pi * i / 5), (2.9 if i % 2 == 0 else 1.25) * math.cos(math.pi * i / 5)) for i in range(10)]
        self.add(extrude(star, 0.7), C['butter'], self.pl(at[0], at[1], self.plate.top + z), angle=60)

    def wheel(self, M):
        """The butt of the grip is a skate wheel."""
        self.add(lathe([(9, -1), (15, 0), (17, 3), (17, 8), (14.5, 11), (7, 11.6)], 28), self.accent, M, smooth=True)
        self.add(lathe([(6.5, 11), (6.5, 12.6), (3, 12.8)], 16), self.light, M, smooth=True)


def across(P, half, bevel):
    """A side outline (d, n) made solid along r, its edges rounded."""
    Vv, Ff = loft([(-d, n) for d, n in P], [(bevel, -half), (0, -half + bevel), (0, half - bevel), (bevel, half)])
    return [(z, x, y) for x, y, z in Vv], Ff


# ---- the Steam Frame controllers -------------------------------------------------------------------------------------

def frame(side):
    P = Plate((-0.1654, 0.8063, -0.5679), -25.0)
    on_plate = lambda *p: P.on(p)
    STICK = on_plate(-24.7, 9.4, 46.4)
    A, B, X, Y = (on_plate(*p) for p in ((3.99, 8.0, 46.13), (11.84, 3.16, 37.68), (-5.57, 2.31, 40.49), (2.19, -2.42, 31.94)))
    MENU, SYSTEM = on_plate(-13.36, -6.67, 32.34), on_plate(-5.24, 11.25, 59.39)
    DPAD = on_plate(3.45, 0.99, 40.3)       # mirrored from the left controller
    TOP = P.top
    left = side == 'left'
    main, dark, light, accent = (C['turq'], C['teal'], C['cream'], C['orange']) if left else (C['yolk'], C['mustard'], C['cream'], C['pink'])
    c = Ctl('frame', side, P, main, light, accent)
    add, stroke, part, ink, pl = c.add, c.stroke, c.part, c.ink, P.pl

    # ---- body: a fat rounded plate, a neck under it and a grip like a rolled-up piece of griptape
    part('body')
    out = rounded([(-50, -18), (-42, -2), (-20, 1), (4, -1), (19, -15), (21, -36), (12, -55), (-6, -66), (-26, -64), (-46, -50), (-53, -34)], 3)
    add(loft(out, [(9, -45), (3, -42), (0, -37), (0, -31), (1.2, -27.5), (4, TOP)]), main, P.M, smooth=True)
    add(loft(out, [(4.5, TOP - 0.6), (5.2, TOP + 0.5)]), light, P.M, smooth=False, angle=60)
    add(blob(18, 20, 15, 2.6, 32, 16), main, Matrix.Translation(dev(-2, -13, 60)) @ T(rx=-32, s=MM), smooth=True)
    path, R = smooth_path([dev(-1, -14, 62), dev(0, -7, 82), dev(1, -4, 104), dev(1.5, -4, 126), dev(1.5, -5, 141)], [15.5 * MM, 15.5 * MM, 17 * MM, 17.5 * MM, 15 * MM], 4)
    add(tube(path, R, 28), main, Matrix.Identity(4), smooth=True)
    # Griptape round the grip: a dark sleeve, and the butt as a skate wheel.
    a, Ra = smooth_path([dev(1.2, -4, 121), dev(1.5, -4, 130), dev(1.5, -5, 140)], [18.2 * MM, 18.0 * MM, 16.2 * MM], 3)
    add(tube(a, Ra, 28), ink, Matrix.Identity(4), smooth=True)
    c.wheel(Matrix.Translation(dev(1.5, -5, 140)) @ T(rx=90, s=MM))
    c.face(lambda x, z, h: Matrix.Translation(dev(1 + x, -4 + h, z)) @ T(s=MM))
    c.socket(STICK)
    c.screws((-35, 15), (9, 13))
    c.stick('thumbstick', STICK, follow=1.0)
    if left:
        # The D-pad: one cross, tilting as a whole, with arrows.
        c.well(DPAD, 13.2)
        part('dpad', follow=1.0)
        M = pl(DPAD[0], DPAD[1], TOP)
        w, l = 3.9, 11.5
        Q = [(-w, -l), (w, -l), (w, -w), (l, -w), (l, w), (w, w), (w, l), (-w, l), (-w, w), (-l, w), (-l, -w), (-w, -w)]
        add(lathe([(6.5, -2.5), (6.5, 3.6)], 18), ink, M, line=None)
        M = M @ T(z=2.4)      # room for an arm to go down
        add(extrude(Q, 3.1), C['pink'], M @ T(z=1.1), angle=30)
        for k in range(4):
            stroke([(-1.7, 7.0, 4.35), (0, 9.4, 4.35), (1.7, 7.0, 4.35)], M @ T(rz=90 * k), w=1.4, taper=False, ink=C['white'])
        add(lathe([(2.2, 4.0), (1.6, 4.7)], 12), C['cream'], M, line='edge', angle=50)
    else:
        for name, at in (('A', A), ('B', B), ('X', X), ('Y', Y)):
            c.well(at, 5.9)
            c.button('button_' + name.lower(), at, C[CAPS[name]], 5.0, 2.1, 3.0, name, follow=1.5)
    c.well(MENU, 4.9)
    c.button('button_view' if left else 'button_menu', MENU, C['white'], 4.0, 1.7, 2.0, follow=2.0)
    c.lines(MENU, 4.65, 2 if left else 3)
    c.well(SYSTEM, 5.4)
    c.button('button_system', SYSTEM, C['violet'], 4.5, 1.7, 2.0, follow=2.0)
    c.star(SYSTEM, 4.3)

    # ---- trigger: a curled finger hook; bumper: a fat bar under the plate's edge; grip button on the inner side
    part('trigger', follow=1.0)
    prof = rounded([(33, -46), (16, -48), (8, -57), (4, -72), (9, -77), (15, -73), (20, -64), (34, -58)], 2)
    add(across(prof, 12.5, 2.6), accent, pl(-15, 0, 0), smooth=True)
    part('bumper', follow=1.0)
    add(blob(18.5, 7.5, 5.6, 3.2), dark, pl(-15, 11, -47), smooth=True)
    part('button_grip', follow=0.3)
    add(blob(4, 11, 6.5, 2.8), ink, Matrix.Translation(dev(-16, -5.5, 86)) @ T(s=MM), line=None)
    add(blob(3, 13, 8.5, 2.8), accent, Matrix.Translation(dev(-21.5, -5.5, 86)) @ T(s=MM), smooth=True)
    for z in (80, 86, 92):
        stroke([(-3.1, 0, -3.5), (-3.2, 0, 0), (-3.1, 0, 3.5)], Matrix.Translation(dev(-21.5, -5.5, z)) @ T(s=MM), w=1.0)
    return c


# ---- all the others: from their measurements and a few lines each ------------------------------------------------------

def band(P, middle, width, thick, closed, n=14):
    """A flat hoop along points (Blender space), its flat side facing the middle."""
    def sp(c, e=3.0):
        return math.copysign(abs(c) ** (2 / e), c)
    V, F, m = [], [], len(P)
    for i, p in enumerate(P):
        t = (P[(i + 1) % m] - P[i - 1]) if closed or 0 < i < m - 1 else (P[1] - P[0] if i == 0 else P[-1] - P[-2])
        out = p - middle; out = (out - t.normalized() * out.dot(t.normalized())).normalized(); wide = t.normalized().cross(out)
        V += [tuple(p + wide * (width / 2 * sp(math.cos(2 * math.pi * k / n))) + out * (thick / 2 * sp(math.sin(2 * math.pi * k / n)))) for k in range(n)]
    for i in range(m if closed else m - 1):
        for k in range(n):
            a, b, j = i * n + k, i * n + (k + 1) % n, (i + 1) % m * n
            F.append((a, b, j + (k + 1) % n, j + k))
    if not closed:
        F += [tuple(range(n - 1, -1, -1)), tuple(range((m - 1) * n, m * n))]
    return V, F


def circle(c, u, v, ru, rv, n=36):
    """A closed ring through device space: centre, two directions and radii."""
    c, u, v = Vector(c), Vector(u).normalized(), Vector(v).normalized()
    return [c + u * (ru * math.cos(2 * math.pi * i / n)) + v * (rv * math.sin(2 * math.pi * i / n)) for i in range(n)]


# face: the plate's outline (r, d of its middle, half width, half height, boxiness)
# grip: ovals (z, x, y, half width, half height), its end
# ring: the tracking ring as a fat tube (points, thickness, closed)
# hoop: or as flat bands round a middle: (points, width, thickness, closed) each
# main, accent: colours (left, right)
SPECS = dict(
    quest3=dict(models=['oculus_quest_plus_controller'], lift=5.8, face=(-7.5, 40, 34, 32, 2.2), end=147,
                grip=[(80, 5, -3, 15, 18), (95, 6.5, -2.5, 15, 19), (110, 7, -2.6, 15.3, 19.5), (125, 7.3, -3, 14.8, 18.8), (136, 7.3, -3.5, 13.5, 16.5)],
                main=('blue', 'coral'), accent=('butter', 'turq')),
    quest2=dict(models=['oculus_quest2_controller'], lift=5.4, face=(-12, 42, 30, 32, 2.1), end=150,
                grip=[(80, 2, -5, 14.5, 19), (95, 3.3, -4.5, 15, 20), (110, 3.6, -4.8, 15.2, 20.5), (125, 3.8, -5.2, 14.6, 19.8), (138, 3.8, -5.5, 13, 17)],
                ring=(circle((-14, 18, 36), (1, 0, 0), (0, 1, 0), 39, 42), 8.5, True),
                main=('lilac', 'leaf'), accent=('yolk', 'pink')),
    questpro=dict(models=['oculus_quest_pro_controller'], lift=5.4, face=(-7, 43, 34, 32, 2.6), end=148,
                  grip=[(80, 5, -3, 15, 18), (95, 6.5, -2.5, 15, 19), (110, 7.1, -2.5, 15.2, 19.5), (125, 7.4, -2.9, 14.8, 18.8), (136, 7.4, -3.5, 13.5, 16.5)],
                  main=('plum', 'orange'), accent=('aqua', 'violet')),
    rifts=dict(models=['oculus_rifts_controller', 'oculus_quest_controller'], lift=5.8, smile=8, face=(2, 48, 25, 30, 2.0), end=141,
               grip=[(80, 4.5, -7, 14.5, 18.5), (95, 4.5, -6.5, 14.5, 19.5), (110, 3.2, -6.3, 14.1, 19.6), (120, 2.9, -6, 13.2, 18.6), (131, 2.6, -5.8, 12, 15.5)],
               ring=(circle((2.6, 17, 36), (1, 0, 0), (0, 1, 0), 38, 41), 7, True),
               main=('teal', 'mustard'), accent=('pink', 'blue')),
    rift=dict(models=['oculus_cv1_controller'], smile=7, face=(-5, 39, 30, 29, 2.0), end=139,
              grip=[(80, 6, -7, 14, 18), (95, 7, -7, 14, 18.6), (110, 7.2, -7.4, 14.1, 18.8), (120, 7, -7.6, 13.4, 18), (129, 6.9, -7.8, 12, 15.5)],
              ring=(circle((10, -45, 60), (1, 0, 0), (0, -0.64, 0.77), 47, 47), 7.5, True),
              main=('red', 'blue'), accent=('butter', 'orange')),
    index=dict(models=['valve_controller_knu'], face=(-5, 46, 32, 31, 2.1), end=202,
               grip=[(78, 1.2, -5, 16.5, 16), (95, 1.2, -5.8, 16.5, 16.2), (125, 0.8, -10.1, 15.5, 16.5), (155, -1, -19.5, 13.8, 15.2), (175, -3.3, -28, 13, 14), (190, -5, -35, 12.5, 13.2)],
               ring=([(25, -13, 50), (36, 6, 42), (52, 28, 35), (67, 32, 46), (78, 25, 67), (84, 13, 95), (82, 0, 125), (71, -13, 155), (44, -29, 182), (16, -37, 194), (0, -39, 195)], 6, False),
               main=('violet', 'turq'), accent=('yolk', 'red')),
    vive=dict(models=['vr_controller_vive'], face=(0, 55, 23.5, 47, 3.0), depth=9, top=4.5, end=174, smile=33,
              grip=[(8, 0, -6, 25, 9), (30, 0, -8, 24.5, 11), (60, 0, -10.5, 23, 13), (90, 0, -12, 21, 14), (120, 0, -13, 19.3, 13.5), (145, 0, -14, 18, 12), (163, 0, -14, 16, 10.5)],
              ring=(circle((0, -35, -16), (1, 0, 0), (0, 0.86, 0.5), 35, 33), 13, True),
              main=('sea', 'salmon'), accent=('orange', 'violet')),
    pico4=dict(models=['pico_4_controller', 'pico_controller'], face=(12, 46, 31, 30, 2.1), end=159,
               grip=[(82, 13, -6, 15.5, 18), (95, 13.3, -6.2, 16, 18.6), (110, 13.4, -6.7, 16.2, 19), (125, 12.8, -7, 15.6, 18.2), (140, 12, -7, 14, 16), (148, 11.8, -7, 13.2, 14.8)],
               ring=([(29, -15, 33), (40, 0, 21), (44, 22, 20), (38, 46, 32), (26, 62, 52), (8, 69, 82), (-10, 61, 110), (-20, 41, 132), (-16, 14, 148), (4, -6, 152)], 6.5, False),
               main=('candy', 'mint'), accent=('teal', 'red')),
    pico4ultra=dict(models=['pico_4_ultra_controller'], face=(6, 45, 35, 31, 2.2), end=158,
                    grip=[(82, 15, -5, 16.5, 18), (95, 14.6, -5.5, 17, 19.2), (110, 12.8, -6.7, 17, 19.8), (125, 10.3, -7.6, 16.1, 19.2), (147, 7.2, -7.6, 13.4, 16)],
                    main=('grass', 'peach'), accent=('pink', 'blue')),
    focus3=dict(models=['vive_focus3_controller'], face=(-8, 43, 33, 31, 2.1), end=173,
                grip=[(80, 1, -6, 16, 18), (95, 1.6, -6.5, 16, 19), (125, 1.2, -7.3, 16.3, 20), (150, 1.2, -5, 15.6, 18), (162, 1.2, -4.4, 14, 16)],
                ring=(circle((-10, 19, 24), (1, 0, 0), (0, 1, 0), 42, 44), 7.5, True),
                main=('navy', 'butter'), accent=('coral', 'turq')),
    # Its ring goes round the whole hand: from the end of the grip over the wrist, and an arm to the front of the plate.
    psvr2=dict(models=['playstation_vr2', 'psvr2'], types=['playstation_vr2_sense'], face=(-3, 47, 31, 27, 2.2), end=163, lift=4.8,
               grip=[(86, -4, -6, 15, 17), (100, -4, -5.5, 15.5, 18), (120, -4, -6, 15.5, 18.5), (138, -4, -7, 14.5, 17), (151, -4, -7.5, 13.5, 15)],
               middle=(14.3, 7.7, 104),
               hoop=[([(-1, 68, 82), (-35, 52, 103), (-46, 25, 125), (-35, 7, 152), (0, -7, 168), (38, -15, 160), (67, -2, 142), (81, 10, 117), (78, 32, 92), (52, 58, 82)], 22, 7, True),
                     ([(6, -20, 56), (26, -20, 53), (46, -16, 55), (64, -7, 67), (76, 8, 86), (80, 20, 105)], 19, 7, False)],
               main=('white', 'navy'), accent=('blue', 'violet')),
    cosmos=dict(models=['vive_cosmos', 'cosmos_controller'], types=['vive_cosmos_controller'], face=(-3, 37, 31, 27, 2.3), end=157, lift=4.8,
                grip=[(80, 0, -3.5, 16, 18), (100, 0, -3.5, 16.5, 19), (125, 0, -3.5, 17, 19), (138, 0.2, -3.2, 16.5, 18), (147, 0.3, -3, 15, 16.5)],
                middle=(-8, 22, 36), hoop=[(circle((-8, 22, 36), (1, 0, 0), (0, 1, 0), 51, 46), 34, 7, True)],
                main=('aqua', 'plum'), accent=('red', 'yolk')))


def role(part, side, family):
    """What a SteamVR component is, from its name."""
    p = part.lower()
    if family == 'focus3':
        p = dict(button='x' if side == 'left' else 'a', buttonb='y' if side == 'left' else 'b', buttonc='menu').get(p, p)
    if family == 'pico4ultra':
        p = dict(sys_button='menu', button='system').get(p, p)
    if family == 'vive' and p == 'button':
        p = 'menu'
    if p in LETTER:
        return p
    if p in ('options', 'create'):
        return 'menu'
    for r, keys in dict(trigger=('trigger',), stick=('stick',), bumper=('bumper',), squeeze=('squeeze',), grip=('grip',), pad=('trackpad',),
                        menu=('menu', 'enter'), system=('sys', 'home')).items():
        if any(k in p for k in keys):
            return r
    for l in 'abxy':
        if p in (l, 'button_' + l, l + '_button'):
            return l.upper()
    raise ValueError(f'{family}: what is {part}?')


def other(family, side):
    s, data = SPECS[family], DATA[family]
    P = Plate(data['plate']['normal'], s.get('top', data['plate']['height']))
    TOP, i = P.top, 0 if side == 'left' else 1
    c = Ctl(family, side, P, C[s['main'][i]], C['cream'], C[s['accent'][i]])
    add, stroke, ink = c.add, c.stroke, c.ink
    m = -1 if side == 'left' else 1
    at = {k: Vector((m * v['at'][0], *v['at'][1:])) for k, v in data[side].items()}       # as on a right one
    parts = {k: role(k, side, family) for k in at}
    r0, d0, rx, ry, e = s['face']
    grip, end = s['grip'], s['end']

    # ---- body: the plate, a neck, the grip with its sleeve and wheel, a face
    c.part('body')
    out = [(r0 + x, -d0 + y) for x, y in oval(rx, ry, 40, e)]
    dp = s.get('depth', 17)
    add(loft(out, [(dp * 0.5, TOP - dp - 3), (dp * 0.18, TOP - dp), (0, TOP - dp * 0.7), (0, TOP - 6 * dp / 20), (1.2, TOP - 2.5), (4, TOP)]), c.main, P.M, smooth=True)
    add(loft(out, [(4.5, TOP - 0.6), (5.2, TOP + 0.5)]), c.light, P.M, smooth=False, angle=60)
    g0 = grip[0]
    if family != 'vive':
        a = P.dev(r0 + (g0[1] - r0) * 0.4, d0 + ry * 0.12, TOP - dp * 0.9)
        mid = Vector((g0[1], g0[2] - 2, g0[0] - 12)); q = Vector((g0[1], g0[2], g0[0] + 6))
        path, R = smooth_path([dev(*a), dev(*((a + mid) / 2)), dev(*mid), dev(*q)], [15.5 * MM, 16.5 * MM, 16.5 * MM, min(g0[3], g0[4]) * MM], 4)
        # Keep it under the plate: buttons go down there.
        low = []
        for p, w in zip(path, R):
            v = Vector((p.x, p.z, -p.y)) / MM; r, d, h = P.on(v)
            over = h + w / MM - (TOP - 2.5)
            if d < d0 + ry - 2 and over > 0:
                v = v - P.n * over
            low.append(dev(*v))
        add(tube(low, R, 28), c.main, Matrix.Identity(4), smooth=True)
    stop = grip[-1][0]
    n = 14
    lv = [between(grip, grip[0][0] + (stop - grip[0][0]) * k / n) for k in range(n + 1)]
    add(handle(lv), c.main, Matrix.Identity(4), smooth=True)
    z0 = stop - (14 if end < 145 else 20)
    sl = [between(grip, z0 + (stop + 1 - z0) * k / 5) for k in range(6)]
    add(handle([(z, x, y, a + 1.1, b + 1.1) for z, x, y, a, b in sl]), ink, Matrix.Identity(4), smooth=True)
    z, x, y, a, b = grip[-1]
    slope = math.degrees(math.atan2(grip[-1][2] - grip[-2][2], grip[-1][0] - grip[-2][0]))
    k = (end - stop) / 12.6
    c.wheel(Matrix.Translation(dev(x, y, stop)) @ T(rx=90 - slope, s=MM) @ Matrix.Diagonal((a / 15.6, b / 15.6, k, 1)))
    fz = grip[0][0] + s.get('smile', 14 if family != 'index' else 24)
    gz, gx, gy, ga, gb = between(grip, fz + 8)
    # c.face places the eyes at z 93 and 15 mm above the middle of a grip like the Frame's: move that here.
    tilt = math.degrees(math.atan2(between(grip, fz + 18)[2] + between(grip, fz + 18)[4] - gy - gb, 10))
    top = Matrix.Translation(dev(gx, gy + gb, gz)) @ T(rx=-tilt)
    if family == 'vive':
        top = Matrix.Translation(dev(0, between(grip, 118)[2] + between(grip, 118)[4], 118)) @ T(rx=-0)
    c.face(lambda x, z, h: top @ Matrix.Translation(dev(x, h - 16.4, z - 97)) @ T(s=MM))
    if 'ring' in s:
        pts, thick, closed = s['ring']
        pts = [dev(*p) for p in pts]
        if not closed:
            pts, _ = smooth_path(pts, [1] * len(pts), 5)
        add(tube(pts, thick * MM, 14, closed), c.accent, Matrix.Identity(4), smooth=True)
        # Bands round it, like a swim ring's.
        N = len(pts)
        for q in range(0, N, max(3, N // 9)):
            if not closed and not N * 0.12 < q < N * 0.93:
                continue
            w = [pts[(q + j) % N] for j in range(2)]
            if closed or q + 1 < N:
                add(tube(w, (thick + 0.5) * MM, 14), c.light, Matrix.Identity(4), smooth=True, line=None)

    for pts, width, thick, closed in s.get('hoop', []):
        pts = [dev(*p) for p in pts]; mid = dev(*s['middle'])
        if len(pts) < 20:
            # smooth_path has open ends: go round further, and keep one round.
            q = pts[-3:] + pts + pts[:3] if closed else pts
            q, _ = smooth_path(q, [1] * len(q), 5)
            pts = q[15:15 + 5 * len(pts)] if closed else q
        add(band(pts, mid, width * MM, thick * MM, closed), c.accent, Matrix.Identity(4), smooth=True)
        N = len(pts)
        for q in range(2, N - 2, max(4, N // (9 if closed else 3))):
            add(band(pts[q:q + 2], mid, (width + 1) * MM, (thick + 1) * MM, False), c.light, Matrix.Identity(4), smooth=True, line=None)

    # ---- what you press
    seat = {k: P.on(at[k]) for k in at}
    size = {k: data[side][k]['size'] for k in at}
    press = lambda k, travel: dict(press=travel)
    for k, what in parts.items():
        if what == 'stick':
            s1 = max(size[k][0], size[k][2]) / 24.7 * 1.08
            c.part('body'); c.socket(seat[k], s1)
            c.stick(k, seat[k], s1, s.get('lift', 4.2), follow=1.0)
        elif what in LETTER:
            c.well(seat[k], 5.8)
            c.button(k, seat[k], C[CAPS[what]], 5.0, 2.1, 3.0, what, press=2.1)
        elif what == 'menu':
            c.well(seat[k], 4.9)
            c.button(k, seat[k], C['white'], 4.0, 1.7, 2.0, press=1.7)
            c.lines(seat[k], 4.65, 2 if k == 'create' else 3)
        elif what == 'system':
            f = 0.8 if family == 'index' else 1.0
            c.well(seat[k], 5.4 * f)
            c.button(k, seat[k], C['violet'], 4.5 * f, 1.7, 2.0, press=1.7)
            c.star(seat[k], 4.3)
        elif what == 'pad' and family == 'vive':
            c.part('body')
            M = c.pl(*seat[k][:2])
            add(lathe([(23.4, 0), (23.4, 1.3), (22.4, 1.8), (21.6, 0.9)], 32), c.accent, M, smooth=True)
            add(lathe([(21.7, 0), (21.7, 1.1)], 32), ink, M, line=None)
            c.part(k, follow=0.5)
            add(lathe([(14, -2), (14, 4)], 24), ink, M, line=None)
            add(lathe([(19, 3.2), (20.4, 3.8), (20.4, 5), (19, 5.8), (12, 5.2)], 32), c.light, M, smooth=True)
            for j in range(4):
                stroke([(-3, 13.2, 5.8), (0, 16.6, 6.0), (3, 13.2, 5.8)], M @ T(rz=90 * j), w=1.5, taper=False)
            c.K.ring(5, c.F @ M @ T(z=5.6), w=0.8, n=20)
        elif what == 'pad':
            # The Index's: a slim skateboard deck you slide your thumb over. It does not move.
            c.part('body')
            M = c.pl(*seat[k][:2]) @ T(rz=8)
            deck = oval(7.6, 12.6, 28, 2.6)
            add(loft([(x * 1.15, y * 1.09) for x, y in deck], [(0, 0.2), (0, 0.9)]), ink, M, line=None)
            add(loft(deck, [(0, 0.4), (0, 1.6), (1, 2.2)]), C['pink'], M, smooth=True)
            for sx in (-1, 1):
                for sy in (-1, 1):
                    add(lathe([(0.8, 2.0), (0.8, 2.6)], 8), C['cream'], M @ T(sx * 2, sy * 8), line=None)
        elif what == 'trigger':
            # A curled finger hook under the front, its top inside the body.
            c.part(k, follow=0.5)
            q, w = at[k], size[k]
            y1, y0, z1, z0 = q.y + w[1] / 2 + 3, q.y - w[1] / 2 - 1, q.z + w[2] / 2, q.z - w[2] / 2
            prof = rounded([(z0 + 3, y1), (z0 + 2, y1 - w[1] * 0.45), (z1 - 15, y0 + 5), (z1 - 9, y0), (z1 - 3, y0 + 1), (z1 - 3, y0 + w[1] * 0.45), (z1, y1)], 2)
            half = min(12.5, w[0] / 2)
            Vv, Ff = loft(prof, [(2.4, -half), (0, -half + 2.4), (0, half - 2.4), (2.4, half)])
            V2 = [tuple(dev(q.x + b, y, z)) for z, y, b in Vv]
            add((V2, [f[::-1] for f in Ff]), c.accent, Matrix.Identity(4), smooth=True)
        elif what == 'bumper':
            c.part(k, press=1.5)
            r, d, h = seat[k]
            add(blob(min(15, size[k][0] / 2 + 2), 7, 5.6, 3.2), c.light, P.pl(r, d, h), smooth=True)
        elif what in ('grip', 'squeeze'):
            q = at[k]
            zs = (112 if what == 'squeeze' else q.z)
            gz, gx, gy, ga, gb = between(grip, zs)
            sg = -1 if q.x < gx else 1
            if family == 'vive':
                sg = -1 if (k == 'lgrip') == (side == 'right') else 1
            long, tall = (34, 8) if what == 'squeeze' else (12.5, 8.5) if family != 'vive' else (14, 6)
            tz = math.degrees(math.atan2(between(grip, zs + 20)[2] - between(grip, zs - 20)[2], 40)) if what == 'squeeze' else 0
            edge = 0 if family == 'vive' else 16.8
            edge = max(edge, *(abs(between(grip, zs + a)[1] - gx) + between(grip, zs + a)[3] for a in (-long * 0.8, 0, long * 0.8))) if what != 'squeeze' else ga
            c.part(k, press=2.0, out=(sg, 0, 0)) if what == 'squeeze' else c.part(k, side=2.0, out=(sg, 0, 0))
            M = lambda x: Matrix.Translation(dev(gx + sg * (edge + x), gy if what == 'squeeze' or family == 'vive' else q.y, zs)) @ T(rx=-tz, s=MM)
            add(blob(4, long - 2, tall - 2, 2.8), ink, M(1.0), line=None)
            add(blob(3, long, tall, 2.8), c.accent, M(5.9), smooth=True)
            for z in ((-20, -10, 0, 10, 20) if what == 'squeeze' else (-6, 0, 6)):
                stroke([(sg * 3.1, z, -3.5), (sg * 3.2, z, 0), (sg * 3.1, z, 3.5)], M(5.9), w=1.0)
    return c


# ---- how far everything moves ------------------------------------------------------------------------------------------

def from_device(M):
    """A movement in device space (metres) in Blender space."""
    S = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    return S @ M @ S.inverted()


def turned(pivot, axis, deg):
    """Right-handed, about an axis through a point: as SteamVR does it (checked against the game for the Frame)."""
    R = Quaternion(Vector(axis).normalized(), math.radians(deg)).to_matrix().to_4x4()
    return Matrix.Translation(Vector(pivot)) @ R @ Matrix.Translation(-Vector(pivot))


def scaled(M, k):
    """Part of a movement, or more than all of it: the same sum as the mod's."""
    ax, an = M.to_quaternion().to_axis_angle()
    return Matrix.Translation(M.to_translation() * k) @ Quaternion(ax, an * k).to_matrix().to_4x4()


def real(c, part):
    """SteamVR's fully pressed positions of a part, as matrices in device space: one, or one per direction."""
    mo = DATA[c.family][c.side][part]['motion']
    kind = mo.get('type')
    end = mo.get('pressed_value_override', mo.get('value_mapping', [0, 0])[1])
    if kind == 'translate':
        return [Matrix.Translation(Vector(mo['axis']).normalized() * end)]
    if kind == 'rotate':
        return [turned(mo.get('pivot', DATA[c.family][c.side][part].get('pivot', (0, 0, 0))), mo['axis'], end)]
    if kind in ('joystick', 'dpad', 'trackpad'):
        a = [math.radians(v) for v in mo['rotate_xyz']]
        R = Matrix.Rotation(a[2], 4, 'Z') @ Matrix.Rotation(a[1], 4, 'Y') @ Matrix.Rotation(a[0], 4, 'X')
        if c.family == 'frame' or 'estimated' in DATA[c.family]:     # its own frame lies along the plate
            pn = c.plate; f = -1 if c.left else 1
            cols = [Vector((f * v.x, v.y, v.z)) for v in (pn.r * f, pn.n, pn.d)]
            R = Matrix(((*[v.x for v in cols], 0), (*[v.y for v in cols], 0), (*[v.z for v in cols], 0), (0, 0, 0, 1)))
        tx = abs(mo.get('joystick_rotation_x', mo.get('press_rotation_x'))[0]); ty = abs(mo.get('joystick_rotation_y', mo.get('press_rotation_y'))[0])
        push = R @ Matrix.Translation(Vector(mo['press_translate'])) @ R.inverted()
        o = Matrix.Translation(Vector(mo['center'])) @ R
        n = 4 if kind == 'dpad' else 8
        return [push @ o @ Quaternion(Vector((math.cos(2 * math.pi * i / n), 0, math.sin(2 * math.pi * i / n))),
                                      math.radians(math.hypot(tx * math.cos(2 * math.pi * i / n), ty * math.sin(2 * math.pi * i / n)))).to_matrix().to_4x4() @ o.inverted() for i in range(n)]
    return []


def moves(c, part):
    """Where the mod draws the part when it is pressed all the way: matrices in Blender space."""
    how = c.how[part]
    if not DATA[c.family][c.side][part]['motion'] or part == 'squeeze':
        return [Matrix.Identity(4)]
    if 'follow' in how:
        return [from_device(scaled(m, how['follow'])) for m in real(c, part)]
    return [from_device(Matrix.Translation(shift(c, part)))]


def shift(c, part):
    """For a part that moves in a straight line: how far, in device space (metres)."""
    how = c.how[part]
    f = Vector((-1 if c.left else 1, 1, 1))
    v = Vector(how['out']) * -(how.get('press') or how.get('side')) if 'out' in how else -c.plate.n * how['press']
    return Vector((v.x * f.x, v.y, v.z)) * MM


def describe(c):
    """The mod's half of it: which mesh is which SteamVR component, and how to move it. In Unity's space."""
    out = []
    for part, how in c.how.items():
        d = dict(name=part)
        if 'estimated' in DATA[c.family]:
            # By what is pressed on the gamepad: a stick tilts about a point, a trigger turns about its hinge.
            p = DATA[c.family][c.side][part]; mo = p['motion']
            u = lambda v, k=1: [round(v[0] * k, 7), round(v[1] * k, 7), round(-v[2] * k, 7)]
            if p['input']:
                d['input'] = p['input']
                if mo['type'] == 'joystick':
                    f = -1 if c.left else 1
                    up = c.plate.n; back = c.plate.d
                    d.update(pivot=u(mo['center']), angle=mo['joystick_rotation_x'][0], normal=u((up.x * f, up.y, up.z)), ahead=u((back.x * f, back.y, back.z), -1),
                             move=u((up.x * f, up.y, up.z), mo['press_translate'][1]))
                elif mo['type'] == 'rotate':
                    # A turn about an axis, seen in a mirror (z flips), goes the other way round.
                    d.update(pivot=u(mo['pivot']), angle=mo['value_mapping'][1] * how['follow'], axis=u(mo['axis'], -1))
                else:
                    d['move'] = u(shift(c, part))
        elif not DATA[c.family][c.side][part]['motion'] or part == 'squeeze':
            pass        # SteamVR does not say how it is pressed: it stays as it is
        elif 'follow' in how:
            d['follow'] = how['follow']
        else:
            # Pressed how far? By the distance SteamVR moved the part from its rest position (or by its turn).
            mo = DATA[c.family][c.side][part]['motion']
            if mo['type'] == 'translate':
                a = Vector(mo['axis']).normalized(); r, e = mo['value_mapping']
                d['rest'] = [round(v, 7) for v in (a.x * r, a.y * r, -a.z * r)]
                d['full'] = round(min(abs(e - r), 0.02), 7)
            else:
                d['angle'] = abs(mo['value_mapping'][1])
            v = shift(c, part); d['move'] = [round(v.x, 7), round(v.y, 7), round(-v.z, 7)]
        out.append(d)
    return out


def check(c, obs):
    """How much of each part's visible surface goes into the rest of the controller when it is pressed all the way."""
    from mathutils.bvhtree import BVHTree
    bad = 0
    part = {g[len(f'ctl_{c.family}_{c.side}_'):]: ob.data for g, ob in obs.items() if not g.endswith('_ink')}
    for name, me in part.items():
        if name == 'body':
            continue
        V, P = [], []
        for oth, m in part.items():
            if oth != name:
                o = len(V)
                V += [v.co / MM for v in m.vertices]; P += [[i + o for i in f.vertices] for f in m.polygons]
        tree = BVHTree.FromPolygons(V, P)
        what = 'grip' if 'grip' in name or name == 'squeeze' else name
        up = c.F.to_3x3() @ c.plate.M.to_3x3() @ Vector((0, 0, 1))
        if what == 'grip':
            up = Vector(((-1 if c.left else 1) * (c.how[name].get('out', (-1, 0, 0))[0]), 0, 0))
        elif name in ('trigger', 'bumper'):
            up = dev(0, -0.5, -1)
        up = up.normalized()

        def depth(p):
            """How deep p is inside something, along 'up' (0 = in the open)."""
            n, far, q = 0, 0.0, p
            for _ in range(60):
                hit, no, _, d = tree.ray_cast(q, up)
                if hit is None:
                    break
                n += 1 if no.dot(up) > 0 else -1
                far = (hit - p).dot(up)
                q = hit + up * 1e-3
            return far if n > 0 else 0.0
        # Not the dark stems under the caps: those are meant to go in.
        ink = {j for j, col in enumerate(me.color_attributes['Col'].data) if sum(abs(a - b) for a, b in zip(col.color[:3], C['dark'])) < 1e-3}
        pts = []
        for f in me.polygons:
            if f.loop_start in ink:
                continue
            q = [me.vertices[i].co / MM for i in f.vertices]
            for i in range(len(q)):      # spread over the face: a side is one tall face
                a, b, m = q[i], q[(i + 1) % len(q)], f.center / MM
                area = (a - m).cross(b - m).length / 2
                pts += [(m.lerp(a.lerp(b, u), t), area * t) for t in (0.3, 0.6, 0.9) for u in (0.1, 0.5, 0.9)]
        seen = [(p, a) for p, a in pts if depth(p) == 0]
        total = sum(a for _, a in pts)
        worst = (0, 0)
        for M in moves(c, name):
            D = [(depth((M @ (p * MM)) / MM), a) for p, a in seen]
            worst = max(worst, (sum(a for d, a in D if d > 0.05) / sum(a for _, a in seen), max(d for d, _ in D)))
        # The trigger and bumper hinge inside the body: a little of their back edge goes in, their front stays out.
        # A grip button's front end may tuck in under the neck.
        limit = 0.12 if name in ('trigger', 'bumper') else 0.07 if what == 'grip' else 0.015
        rest = sum(a for _, a in seen) / total
        flag = worst[0] > limit or (rest < 0.97 and what not in ('trigger', 'bumper', 'grip'))
        bad += flag
        print(f'[ctl] {c.family} {c.side} {name}: {100 * worst[0]:.1f}% goes under when pressed, {worst[1]:.1f} mm deep; {100 * rest:.0f}% visible at rest{"   <<<" if flag else ""}')
    return bad


# ---- pictures ------------------------------------------------------------------------------------------------------------

def toon():
    """The mod's look for a held thing: two hard tones over the vertex colour."""
    m = bpy.data.materials.new('Held'); m.use_nodes = True
    N = m.node_tree.nodes; N.clear(); L = m.node_tree.links.new
    ge = N.new('ShaderNodeNewGeometry'); dt = N.new('ShaderNodeVectorMath'); dt.operation = 'DOT_PRODUCT'
    L(ge.outputs['Normal'], dt.inputs[0]); dt.inputs[1].default_value = -SUN
    gt = N.new('ShaderNodeMath'); gt.operation = 'GREATER_THAN'; gt.inputs[1].default_value = 0.12; L(dt.outputs['Value'], gt.inputs[0])
    tone = N.new('ShaderNodeMix'); tone.data_type = 'RGBA'; L(gt.outputs[0], tone.inputs[0])
    tone.inputs[6].default_value = (0.56, 0.40, 0.55, 1); tone.inputs[7].default_value = (0.97, 0.91, 0.89, 1)
    c = N.new('ShaderNodeVertexColor'); c.layer_name = 'Col'
    mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1
    L(c.outputs[0], mx.inputs[6]); L(tone.outputs[2], mx.inputs[7])
    e = N.new('ShaderNodeEmission'); o = N.new('ShaderNodeOutputMaterial'); L(mx.outputs[2], e.inputs[0]); L(e.outputs[0], o.inputs[0])
    return m


def studio():
    sc = bpy.context.scene
    im = bpy.data.materials.new('Ink'); im.use_nodes = True; im.use_backface_culling = True
    N = im.node_tree.nodes; N.clear()
    c = N.new('ShaderNodeVertexColor'); c.layer_name = 'Col'; e = N.new('ShaderNodeEmission'); o = N.new('ShaderNodeOutputMaterial')
    im.node_tree.links.new(c.outputs[0], e.inputs[0]); im.node_tree.links.new(e.outputs[0], o.inputs[0])
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    for n in w.node_tree.nodes:
        if n.type == 'BACKGROUND':
            n.inputs[0].default_value = (*C['salmon'], 1)
    for e in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            sc.render.engine = e; break
        except TypeError:
            pass
    sc.eevee.taa_render_samples = 16
    sc.view_settings.view_transform = 'Standard'
    sc.render.resolution_x, sc.render.resolution_y = 900, 640
    cam = bpy.data.cameras.new('cam'); cam.clip_start = 0.01; cam.angle = math.radians(42)
    co = bpy.data.objects.new('cam', cam); sc.collection.objects.link(co); sc.camera = co
    return toon(), im, co


OFF = 0.1


def render(family, pair, mats):
    """At rest and with everything held down (sticks and D-pad one way), a pair at a time: ctl_<family>_<view>.png"""
    sc = bpy.context.scene
    tm, im, co = mats
    os.makedirs(os.path.join(HERE, 'renders'), exist_ok=True)
    for c, obs in pair:
        for g, ob in obs.items():
            ob.data.materials.append(im if g.endswith('_ink') else tm)
            ob.location.x = -OFF if c.left else OFF
    aim = dev(0, -4, 75)
    for name, at, pressed in (('player', (0, -0.24, 0.38), False), ('pressed', (0, -0.24, 0.38), True), ('front', (0.12, 0.42, 0.14), False), ('side', (0.44, -0.10, 0.10), False)):
        for c, obs in pair:
            for g, ob in obs.items():
                part = g[len(f'ctl_{c.family}_{c.side}_'):].replace('_ink', '')
                ob.matrix_world = Matrix.Translation((-OFF if c.left else OFF, 0, 0)) @ (moves(c, part)[0] if pressed and part != 'body' else Matrix.Identity(4))
        co.location = aim + Vector(at)
        co.rotation_euler = (aim - co.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(HERE, 'renders', f'ctl_{family}_{name}.png')
        bpy.ops.render.render(write_still=True)
    for _, obs in pair:
        for ob in obs.values():
            ob.hide_render = True


def main(only):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    out = os.path.join(HERE, 'out')
    os.makedirs(out, exist_ok=True)
    families = ['frame'] + list(SPECS)
    if not only:
        for f in os.listdir(out):
            if f.startswith('ctl'):
                os.remove(os.path.join(out, f))
    mats, info, bad = studio(), [], 0
    for family in only or families:
        pair, sides, tris = [], {}, 0
        for side in ('left', 'right'):
            c = frame(side) if family == 'frame' else other(family, side)
            obs = c.K.build('ctl', eye=(0, -0.3, 0.45), wmin=0.0003)
            for g, ob in obs.items():
                tris += write_mesh(ob, os.path.join(out, g + '.bytes'), g.endswith('_ink'))[1]
            pair.append((c, obs)); sides[side] = describe(c)
            bad += check(c, obs)
        info.append(dict(name=family, models=['frame_controller'] if family == 'frame' else SPECS[family]['models'], types=SPECS.get(family, {}).get('types', []),
                         render=[DATA[family]['model_left'], DATA[family]['model_right']], **sides))
        print(f'[ctl] {family}: {tris} triangles')
        render(family, pair, mats)
    if not only:
        with open(os.path.join(out, 'ctl.json'), 'w', newline='\n') as f:
            json.dump(dict(controllers=info), f, indent=1)
    if bad:
        print(f'[ctl] WARNING: {bad} pressed parts sink into their controller')
    print('[ctl] DONE')


main(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
