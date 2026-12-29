"""The OlliVR room: a skater's beach shack on the Radlandia boardwalk, in the look of OlliOlli World.

Look, taken from the game's screenshots and key art:
  * the scenery sits in one hue family (coral, salmon, peach); what you skate on is the complement (turquoise)
  * flat colours, one hard-edged shadow tone in the same hue, no textures, no highlights
  * thin dark ink lines, with a few drawn details: cracks, grain ticks, dots
  * chunky, crooked shapes: hand-cut planks of uneven length, leaning posts
  * the distance fades to pale sky colours; everyday things come with faces
"""
import math
from mathutils import Vector, Matrix
from toonkit import *

C = {k: srgb(v) for k, v in dict(
    coral='#f07a6c', salmon='#fa9a86', peach='#ffc49c', sand='#ffd9a8', rose='#e0605f', brick='#b8434e', maroon='#74263c',
    wine='#4c1a30', cream='#f7efd4', white='#fffaf0', butter='#ffe07a', yolk='#ffc52e', mustard='#e9a21f', orange='#f5803a',
    red='#e5304a', pink='#ff5d8f', candy='#ff9fc0', turq='#35c6cf', turq2='#22aec2', aqua='#7fe0d6', mint='#a8ecc6', sea='#5cc0c9',
    blue='#3b9fe0', sky='#d9f3ea', sky2='#a9e2e3', navy='#24506e', teal='#1d7d8c', lilac='#a58ad8', violet='#7a5cba', plum='#50357f',
    sage='#9cc39a', leaf='#5fae7b', grass='#86c06c', dark='#33283a', steel='#b9c3cc', char='#4a4152').items()}

# Room box: walls at x = +-HW, back YB, front YF, wall height H. Window (the hatch) in the right wall.
HW, YB, YF, H = 3.5, -3.0, 2.62, 3.05
WY0, WY1, WZ0, WZ1 = -1.35, 1.75, 0.86, 2.62
SUN = Vector((-0.80, 0.27, -0.43)).normalized()     # direction the sunlight travels
TV = dict(c=(0, 2.0, 1.275), hw=1.067, hh=0.60)


def build(seed=5):
    K = Kit(seed)
    r = K.r
    rng = K.rng

    def vary(c, a=0.07):
        return mul(c, 1 + r(a))

    # ---- drawn details on flat things: local xy plane at z ----
    def ticks(M, L, W, z, ink, n=3):
        """Grain ticks and nail dots on a plank's top."""
        for _ in range(n):
            x, y, l = r(L * 0.42), r(W * 0.3), r(0.05, 0.22)
            K.stroke([(x, y, z), (x + l / 2, y + r(0.006), z), (x + l, y + r(0.01), z)], ink, M, 0.55)
        for sx in (-1, 1):
            if rng.random() < 0.6:
                K.ring(0.008, M @ T(sx * (L / 2 - 0.06), r(W * 0.2), z), ink, 0.5, 8)

    def knot(M, z, ink, s=0.03):
        K.ring(s, M @ T(0, 0, z), ink, 0.55, 12, s * 0.55)
        K.ring(s * 0.45, M @ T(0, 0, z), ink, 0.5, 8, s * 0.25)

    def crack(M, z, ink, s=0.12):
        x = y = 0
        P = [(0, 0, z)]
        for i in range(4):
            x += s * r(0.18, 0.4); y += r(s * 0.22)
            P.append((x, y, z))
        K.stroke(P, ink, M, 0.9)
        K.stroke([P[2], (P[2][0] + s * 0.18, P[2][1] + s * 0.25, z)], ink, M, 0.6)

    def do_plank(M, L, W, D, col, det=3, wonk=0.012, split=0.12, shade=0.07, back=True):
        c = vary(col, shade)
        K.add(plank(L, W, D, rng, wonk, split), c, M, back=back)
        ink = mix(mul(c, 0.35), INK, 0.35)
        ticks(M, L, W, D + 0.0006, ink, det)
        if rng.random() < 0.18:
            knot(M @ T(r(L * 0.35), r(W * 0.15), 0), D + 0.0006, ink)
        if rng.random() < 0.10:
            crack(M @ T(r(L * 0.3), r(W * 0.2), 0, rz=r(40)), D + 0.0006, ink)

    def face(M, s, mood='happy', ink=None, eye=None):
        """Dot eyes with a little mouth, on the xy plane (y up), s = eye distance."""
        ink = ink or INK
        for sx in (-1, 1):
            K.add(extrude([(math.cos(a) * s * 0.13, math.sin(a) * s * 0.2) for a in [i * math.pi / 6 for i in range(12)]], 0.004), eye or C['dark'],
                  M @ T(sx * s / 2, 0, 0), line=None)
            K.stroke([(sx * s * 0.72, s * 0.36, 0.003), (sx * s * 0.5, s * 0.44, 0.003), (sx * s * 0.3, s * 0.4, 0.003)], ink, M, 1.2)
        sg = {'happy': -1, 'meh': 0.0, 'sad': 1}[mood]
        K.stroke([(x * s * 0.28, -s * 0.34 + sg * s * 0.16 * (1 - x * x), 0.003) for x in (-1, -0.6, -0.2, 0.2, 0.6, 1)], ink, M, 1.6)

    # =========================================== shell ==========================================================
    K.group = 'shell'
    # Floor: wide boards along y with uneven ends, gaps showing dark.
    K.group = 'backing'; K.add(box(2 * HW + 0.3, YF - YB + 0.3, 0.02), C['wine'], T(0, (YF + YB) / 2, -0.075), line=None); K.group = 'shell'
    x = -HW
    while x < HW - 0.02:
        w = min(r(0.24, 0.34), HW - x)
        y = YB
        while y < YF - 0.05:
            L = min(r(1.4, 2.8), YF - y)
            if YF - (y + L) < 0.5:
                L = YF - y
            do_plank(T(x + w / 2, y + L / 2, -0.05, rz=90), L - 0.012, w - 0.012, 0.05 + r(0.002), C['peach'], 2, 0.004, 0.06, 0.045, back=False)
            y += L
        x += w

    # Walls: horizontal planks, proud of each other, over a dark backing.
    def wall(M, L, col, holes=(), h=H, det=2):
        """M maps local x along the wall, y up, z into the room."""
        K.group = 'backing'; K.add(box(L + 0.2, h + 0.3, 0.02), C['wine'], M @ T(L / 2, h / 2, -0.06) @ T(0, 0, 0), line=None) if not holes else None; K.group = 'shell'
        y = 0
        while y < h - 0.02:
            w = min(r(0.21, 0.31), h - y)
            spans = [(0, L)]
            for hx0, hx1, hy0, hy1 in holes:
                if y + w > hy0 + 0.02 and y < hy1 - 0.02:
                    spans = [(0, hx0), (hx1, L)]
            for a, b in spans:
                x = a
                while x < b - 0.02:
                    l = r(1.3, 2.7)
                    if b - (x + l) < 0.6:
                        l = b - x
                    do_plank(M @ T(x + l / 2, y + w / 2, -0.045 + r(0.008), rz=r(0.25)), l - 0.008, w - 0.010, 0.045, col, det, 0.0035, 0.07, 0.06, back=False)
                    x += l
            y += w

    LX = 2 * HW
    LY = YF - YB
    Mfront = Matrix(((1, 0, 0, -HW), (0, 0, -1, YF), (0, 1, 0, 0), (0, 0, 0, 1)))
    Mback = Matrix(((-1, 0, 0, HW), (0, 0, 1, YB), (0, 1, 0, 0), (0, 0, 0, 1)))
    Mleft = Matrix(((0, 0, 1, -HW), (1, 0, 0, YB), (0, 1, 0, 0), (0, 0, 0, 1)))
    Mright = Matrix(((0, 0, -1, HW), (-1, 0, 0, YF), (0, 1, 0, 0), (0, 0, 0, 1)))
    wall(Mfront, LX, C['rose'])
    wall(Mback, LX, C['coral'])
    wall(Mleft, LY, C['coral'])
    wall(Mright, LY, C['coral'], holes=[(YF - WY1, YF - WY0, WZ0, WZ1)])

    # Corner posts and leaning studs: chunky and crooked.
    def post(x, y, z0, z1, s=0.17, col=None, lean=0):
        K.add(box(s, s, z1 - z0, 0.012, rng, 0.86), col or vary(C['maroon']), T(x, y, z0, ry=lean, rz=r(3)))
    for sx in (-1, 1):
        post(sx * (HW - 0.09), YF - 0.09, 0, H + 0.1, 0.2)
        post(sx * (HW - 0.09), YB + 0.09, 0, H + 0.1, 0.2)
    # Skirting.
    K.add(box(LX, 0.05, 0.13, 0.006, rng), C['maroon'], T(0, YF - 0.03, 0))
    K.add(box(LX, 0.05, 0.13, 0.006, rng), C['maroon'], T(0, YB + 0.03, 0))
    K.add(box(0.05, LY, 0.13, 0.006, rng), C['maroon'], T(HW - 0.03, (YF + YB) / 2, 0))

    # Ceiling: planks on crooked beams.
    K.group = 'backing'; K.add(box(LX + 0.3, LY + 0.3, 0.02), C['wine'], T(0, (YF + YB) / 2, H + 0.1), line=None); K.group = 'shell'
    y = YB
    while y < YF - 0.02:
        w = min(r(0.26, 0.36), YF - y)
        do_plank(T(0, y + w / 2, H + 0.08, rx=180), LX, w - 0.012, 0.045, C['salmon'], 3, 0.004, 0, back=False)
        y += w
    for y in (-2.0, -0.45, 1.1):
        K.add(box(LX, 0.17, 0.2, 0.012, rng), vary(C['brick']), T(0, y, H - 0.17, rz=r(0.8)))
        for _ in range(4):
            xx = r(3)
            K.stroke([(xx, y - 0.088, H - 0.1), (xx + r(0.1, 0.3), y - 0.088, H - 0.095 + r(0.02))], mul(C['brick'], 0.3), None, 0.7)
        for sx in (-1, 1):   # knee braces
            if sx > 0 and WY0 - 0.1 < y < WY1 + 0.1:
                continue
            K.add(box(0.11, 0.12, 0.62, 0.008, rng), vary(C['brick']), T(sx * (HW - 0.02), y, H - 0.62, ry=-sx * 45))

    # =========================================== the hatch: sill counter, frame, awning ===========================
    yc, wl = (WY0 + WY1) / 2, WY1 - WY0
    for a, b, z0, z1 in ((YB - 0.1, YF + 0.1, -0.1, WZ0), (YB - 0.1, YF + 0.1, WZ1, H + 0.45), (YB - 0.1, WY0, WZ0, WZ1), (WY1, YF + 0.1, WZ0, WZ1)):
        K.group = 'backing'; K.add(box(0.03, b - a, z1 - z0), C['wine'], T(HW + 0.075, (a + b) / 2, z0), line=None); K.group = 'shell'
    for y in (WY0 - 0.02, WY1 + 0.02):
        K.add(box(0.26, 0.15, WZ1 - WZ0 + 0.3, 0.01, rng, 0.95), vary(C['maroon']), T(HW, y, WZ0 - 0.1))
    K.add(box(0.26, wl + 0.5, 0.17, 0.012, rng), vary(C['maroon']), T(HW, yc, WZ1 - 0.03, rx=0.6))
    # The counter: two thick turquoise boards.
    for i, dx in enumerate((-0.27, 0.0)):
        do_plank(T(HW + dx, yc + r(0.03), WZ0 - 0.035, rz=90), wl + 0.34 + r(0.06), 0.262, 0.065, C['turq'], 4, 0.01, 0.4, 0.04)
    for y in (WY0 + 0.3, yc, WY1 - 0.3):
        K.add(extrude([(0, 0), (0.3, 0), (0, -0.3)], 0.06), C['maroon'], Matrix(((-1, 0, 0, HW), (0, 0, 1, y - 0.03), (0, 1, 0, WZ0 - 0.04), (0, 0, 0, 1))))
    K.group = 'awning'
    # Awning outside: striped, scalloped front edge.
    ns = 11
    for i in range(ns):
        a, b = WY0 - 0.15 + (wl + 0.3) * i / ns, WY0 - 0.15 + (wl + 0.3) * (i + 1) / ns
        c = C['cream'] if i % 2 else C['red']
        x0, z0, x1, z1 = HW + 0.08, WZ1 + 0.10, HW + 0.72, WZ1 - 0.10
        V = [(x0, a, z0), (x0, b, z0), (x1, b, z1), (x1, a, z1)]
        m = 6
        arc = [(x1, a + (b - a) * t / m, z1 - 0.05 - 0.09 * math.sin(math.pi * t / m)) for t in range(m + 1)]
        V += arc
        F = [(0, 1, 2, 3), tuple([3, 2] + [4 + t for t in range(m, -1, -1)])]
        n = len(V)
        V += [(x - 0.004, y, z - 0.012) for x, y, z in V]
        F += [tuple(j + n for j in reversed(f)) for f in F]
        K.add((V, F), c, line='edge')

    K.group = 'room'
    # =========================================== quarter pipe on the left =======================================
    ry0, ry1, R = -2.05, 1.30, 1.62
    cx, x_lip = -1.35, None
    top = 1.22
    a_max = math.acos(1 - top / R)
    n = 9
    prev = None
    yl = ry1 - ry0
    ym = (ry0 + ry1) / 2
    for i in range(n):
        a0, a1 = a_max * i / n, a_max * (i + 1) / n
        p0 = (cx - R * math.sin(a0), R * (1 - math.cos(a0)))
        p1 = (cx - R * math.sin(a1), R * (1 - math.cos(a1)))
        dx, dz = p1[0] - p0[0], p1[1] - p0[1]
        l = math.hypot(dx, dz)
        t = math.degrees(math.atan2(dz, -dx))
        M = Matrix.Translation(((p0[0] + p1[0]) / 2, ym + r(0.03), (p0[1] + p1[1]) / 2 + 0.03)) @ T(ry=t) @ T(rz=90) @ T(0, 0, -0.03)
        do_plank(M, yl + r(0.05), l - 0.012, 0.04, C['turq'] if i % 3 else C['turq2'], 5, 0.01, 0.35, 0.05)
    x_lip = cx - R * math.sin(a_max)
    # Side panels: the arc cut out of a board, with crossing battens.
    for sy, y in ((-1, ry0 - 0.03), (1, ry1 + 0.03)):
        P = [(cx + 0.02, 0.0)] + [(cx - R * math.sin(a_max * i / 14), R * (1 - math.cos(a_max * i / 14)) - 0.012) for i in range(15)] + [(-HW + 0.02, top - 0.012), (-HW + 0.02, 0)]
        K.add(extrude(P, 0.05), C['brick'], Matrix(((1, 0, 0, 0), (0, 0, 1, y - 0.025), (0, 1, 0, 0), (0, 0, 0, 1))))
        yy = y + sy * 0.032
        for a, b in (((-3.42, 0.08), (-2.62, 0.62)), ((-3.42, 1.02), (-2.5, 0.12))):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            K.add(box(L, 0.03, 0.09, 0.006, rng), vary(C['maroon']), T((a[0] + b[0]) / 2, yy, (a[1] + b[1]) / 2 - 0.045, ry=-math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))))
    # Deck on top, with its front fascia and the coping pipe.
    w = (x_lip + HW) / 3
    for i in range(3):
        do_plank(T(-HW + w * (i + 0.5), ym + r(0.03), top - 0.015, rz=90), yl + 0.1 + r(0.05), w - 0.01, 0.045, C['turq2'], 4, 0.01, 0.3, 0.05)
    K.add(tube([(x_lip + 0.015, ry0 - 0.09, top + 0.035), (x_lip + 0.015, ry1 + 0.09, top + 0.035)], 0.036, 12), C['cream'], line='both', smooth=True)
    # Paint on the ramp: a big arrow pointing up it, and wear marks.
    def on_ramp(u, v, lift=0.052):
        """u along y, v = angle fraction."""
        a = a_max * v
        return (cx - (R - lift) * math.sin(a), u, R - (R - lift) * math.cos(a) + 0.0)
    for _ in range(16):
        u, v = r(ry0 + 0.4, ry1 - 0.4), r(0.15, 0.85)
        d = r(0.06)
        K.stroke([on_ramp(u + d * t, v + 0.05 * t, 0.047) for t in (0, 0.5, 1, 1.5)], mul(C['turq'], 0.45), None, 0.8)

    # =========================================== giant letters on the ramp deck ======================================
    def ring_poly(P):
        return P
    A = [[(0, 0), (0.17, 0), (0.22, 0.2), (0.42, 0.2), (0.47, 0), (0.65, 0), (0.44, 0.8), (0.21, 0.8)], [(0.26, 0.35), (0.325, 0.62), (0.39, 0.35)]]
    Rr = [[(0, 0), (0.18, 0), (0.18, 0.26), (0.25, 0.26), (0.38, 0), (0.6, 0), (0.43, 0.31), (0.55, 0.42), (0.57, 0.58), (0.5, 0.73), (0.36, 0.8), (0, 0.8)],
          [(0.18, 0.42), (0.18, 0.64), (0.33, 0.64), (0.385, 0.58), (0.385, 0.48), (0.33, 0.42)]]
    D = [[(0, 0), (0.32, 0), (0.5, 0.1), (0.6, 0.28), (0.6, 0.53), (0.5, 0.71), (0.32, 0.8), (0, 0.8)], [(0.18, 0.17), (0.18, 0.63), (0.3, 0.63), (0.41, 0.52), (0.41, 0.29), (0.3, 0.17)]]
    zt = top + 0.03
    for L, y, c, tilt, sc in ((Rr, -1.62, 'pink', 4, 1.18), (A, -0.78, 'yolk', -3, 1.3), (D, 0.18, 'pink', 5, 1.2)):
        # Letters read from the room: local x runs along +y, front towards +x.
        M = Matrix(((0, 0, 1, -3.24), (1, 0, 0, y), (0, 1, 0, zt), (0, 0, 0, 1))) @ T(0, 0, 0, rx=-4, rz=tilt * 0.6, s=(sc, sc, 1))
        K.add(letters([L], 0.2), C[c], M)
        for k in range(3):   # bulbs along the letters' base line and a few cracks
            K.stroke([(0.05 + 0.18 * k, 0.70 - 0.02 * k, 0.102), (0.09 + 0.18 * k, 0.74 - 0.02 * k, 0.102)], mul(C[c], 0.35), M, 0.8)

    # =========================================== TV bench ============================================================
    for x in (-1.12, 1.12):    # painted barrels as legs
        K.add(lathe([(0.15, 0), (0.185, 0.12), (0.19, 0.2), (0.185, 0.3), (0.15, 0.42)], 18), C['orange'], T(x, 2.13, 0), smooth=True, line='hull')
        for z in (0.1, 0.32):
            K.add(lathe([(0.186, 0), (0.194, 0.0), (0.194, 0.045), (0.186, 0.045)], 18, False), C['steel'], T(x, 2.13, z), line='edge', angle=50)
    for i, y in enumerate((2.0, 2.24)):
        do_plank(T(r(0.04), y, 0.42), 3.0 + r(0.1), 0.235, 0.10, C['blue'], 6, 0.012, 1.0, 0.04)
    # Under the bench: a games console, a stack of tapes, a bucket.
    K.add(box(0.44, 0.3, 0.09, 0.004, rng), C['cream'], T(-0.1, 2.12, 0, rz=4))
    K.add(box(0.2, 0.05, 0.012), C['dark'], T(-0.13, 2.0, 0.09, rz=4))
    for i in range(2):
        K.add(lathe([(0.012, 0), (0.012, 0.012)], 10), C['red'] if i else C['turq'], T(0.02 + 0.05 * i, 1.99, 0.09))
    z = 0
    for c in ('violet', 'yolk', 'red', 'turq', 'cream'):
        K.add(box(0.25, 0.17, 0.042, 0.002, rng), C[c], T(0.5 + r(0.012), 2.1, z, rz=r(9))); z += 0.043
    # Cables.
    K.add(tube([(0.12, 2.3, 0.05), (0.26, 2.4, 0.02), (0.6, 2.45, 0.02), (0.9, 2.36, 0.02), (1.3, 2.45, 0.02), (1.62, 2.4, 0.02)], 0.008, 5), C['dark'], line=None)

    # =========================================== speaker monster (right of the TV) =====================================
    M = T(1.98, 2.16, 0, rz=-7)
    for sx in (-1, 1):       # feet
        K.add(blob(0.13, 0.19, 0.075, 2.6, 16, 8), C['yolk'], M @ T(sx * 0.17, -0.12, 0.07), smooth=True)
        for t in (-0.05, 0.03):
            K.stroke([(sx * 0.17 + t, -0.31, 0.06), (sx * 0.17 + t, -0.26, 0.115)], INK, M, 0.9)
    K.add(box(0.66, 0.5, 0.72, 0.01, rng, 0.97), C['violet'], M @ T(0, 0, 0.12))
    K.add(box(0.54, 0.44, 0.5, 0.01, rng, 0.95), C['lilac'], M @ T(0.02, 0, 0.85, rz=5))
    def disc(M, rad, d, col, line='edge'):
        K.add(lathe([(rad, 0), (rad, d)], 28), col, M, line=line, angle=50)
    Mf = M @ Matrix(((1, 0, 0, 0), (0, 0, -1, -0.245), (0, 1, 0, 0), (0, 0, 0, 1)))    # local z out of the front
    disc(Mf @ T(0, 0.48, 0), 0.265, 0.025, C['dark'])
    disc(Mf @ T(0, 0.48, 0.02), 0.215, 0.014, C['red'])
    # The big cone is the mouth: teeth and a tongue.
    K.add(extrude([(-0.17, 0.02), (0.17, 0.02), (0.15, 0.075), (-0.15, 0.075)], 0.012), C['white'], Mf @ T(0, 0.50, 0.034))
    for x in (-0.08, 0, 0.08):
        K.stroke([(x, 0.522, 0.047), (x, 0.573, 0.047)], INK, Mf, 0.8)
    K.add(extrude(wobble(0.1, 0.07, 20, 0.05, rng), 0.012), C['candy'], Mf @ T(0.01, 0.375, 0.034))
    # Tweeters are the eyes.
    Me = M @ T(0.02, 0, 0.85, rz=5) @ Matrix(((1, 0, 0, 0), (0, 0, -1, -0.215), (0, 1, 0, 0), (0, 0, 0, 1)))
    for sx, rr in ((-1, 0.105), (1, 0.125)):
        disc(Me @ T(sx * 0.125, 0.27, 0), rr, 0.022, C['dark'])
        disc(Me @ T(sx * 0.125, 0.27, 0.02), rr * 0.78, 0.01, C['white'])
        disc(Me @ T(sx * 0.125 - 0.025, 0.255, 0.03), rr * 0.32, 0.006, C['dark'], None)
    for sx in (-1, 1):       # little horns
        K.add(lathe([(0.055, 0), (0.045, 0.06), (0.028, 0.12), (0.004, 0.17)], 12), C['yolk'], M @ T(0.02 + sx * 0.18, 0, 1.33, ry=sx * 14), smooth=True)

    # =========================================== strongman cactus (left of the TV) ======================================
    cxp, cyp = -1.88, 2.12
    K.add(lathe([(0.2, 0), (0.25, 0.3), (0.29, 0.3), (0.29, 0.39), (0.25, 0.39)], 20), C['turq'], T(cxp, cyp, 0), line='edge', angle=30)
    for i in range(10):   # zigzag painted on the pot
        a0, a1 = -math.pi + math.pi * i / 10, -math.pi + math.pi * (i + 1) / 10
        z0, z1 = (0.1, 0.2) if i % 2 else (0.2, 0.1)
        rr = lambda z: 0.2 + 0.05 * z / 0.3 + 0.004
        K.stroke([(cxp + rr(z0) * math.cos(a0), cyp + rr(z0) * math.sin(a0), z0), (cxp + rr(z1) * math.cos(a1), cyp + rr(z1) * math.sin(a1), z1)], C['cream'], None, 2.4, False)
    K.add(blob(0.24, 0.24, 0.03, 2, 18, 6), C['wine'], T(cxp, cyp, 0.375), smooth=True, line=None)
    K.add(blob(0.2, 0.19, 0.5, 2.5, 36, 28), C['leaf'], T(cxp, cyp, 0.82), smooth=True)
    arms = [[(-0.16, 0, 0.72), (-0.33, -0.02, 0.70), (-0.40, -0.03, 0.80), (-0.36, -0.04, 0.95), (-0.27, -0.05, 1.03)],
            [(0.16, 0, 0.80), (0.31, -0.02, 0.79), (0.38, -0.03, 0.89), (0.36, -0.04, 1.04), (0.29, -0.05, 1.13)]]
    for P in arms:
        K.add(tube(*smooth_path([(cxp + x, cyp + y, z) for x, y, z in P], [0.075, 0.09, 0.088, 0.09, 0.08]), 16), C['leaf'], smooth=True)
        x, y, z = P[-1]
        K.add(blob(0.085, 0.085, 0.08, 2.3, 14, 10), C['leaf'], T(cxp + x, cyp + y, z + 0.03), smooth=True)
    for i in range(46):    # spines
        a, z = r(-math.pi, 0), r(0.5, 1.2)
        k = (1 - abs((z - 0.82) / 0.5) ** 2.5) ** 0.4
        p = Vector((cxp + 0.2 * k * math.cos(a), cyp + 0.19 * k * math.sin(a), z))
        n = Vector((math.cos(a), math.sin(a), 0))
        if abs(math.cos(a)) < 0.55 and 0.75 < z < 1.12:
            continue
        K.stroke([p, p + n * 0.02 + Vector((0, 0, 0.012))], mul(C['leaf'], 0.25), None, 0.8, False)
    face(T(cxp, cyp - 0.192, 0.98, rx=90), 0.16, 'happy')

    # =========================================== arrow sign above the TV ================================================
    M = Matrix(((1, 0, 0, 0.1), (0, 0, -1, YF - 0.05), (0, 1, 0, 2.42), (0, 0, 0, 1))) @ T(rz=2.2)
    P = [(-1.25, -0.17), (0.62, -0.17), (0.62, -0.33), (1.12, 0.02), (0.62, 0.36), (0.62, 0.19), (-1.25, 0.19), (-1.1, 0.01)]
    K.add(extrude(P, 0.13), C['brick'], M)
    K.add(extrude([(x * 0.94 - 0.0, y * 0.72 + 0.003) for x, y in P], 0.012), C['red'], M @ T(0, 0, 0.13))
    S = [[(0.42, 0.62), (0.42, 0.8), (0.0, 0.8), (0.0, 0.34), (0.24, 0.34), (0.24, 0.18), (0.0, 0.18), (0.0, 0), (0.42, 0), (0.42, 0.5), (0.18, 0.5), (0.18, 0.62)]]
    Kk = [[(0, 0), (0.17, 0), (0.17, 0.24), (0.3, 0), (0.5, 0), (0.29, 0.41), (0.49, 0.8), (0.29, 0.8), (0.17, 0.56), (0.17, 0.8), (0, 0.8)]]
    Tt = [[(0.14, 0), (0.32, 0), (0.32, 0.62), (0.46, 0.62), (0.46, 0.8), (0, 0.8), (0, 0.62), (0.14, 0.62)]]
    Ee = [[(0, 0), (0.42, 0), (0.42, 0.17), (0.18, 0.17), (0.18, 0.32), (0.36, 0.32), (0.36, 0.48), (0.18, 0.48), (0.18, 0.63), (0.42, 0.63), (0.42, 0.8), (0, 0.8)]]
    x = -0.92
    for i, L in enumerate((S, Kk, A, Tt, Ee)):
        K.add(letters([L], 0.05), C['cream'], M @ T(x, -0.10 + 0.012 * (-1) ** i, 0.165, rz=(-1) ** i * 2.5, s=(0.27, 0.27, 1)))
        x += 0.165 if L is not A else 0.2
    bulbs = []
    edge = [(-1.2 + 0.262 * i, 0.165) for i in range(7)] + [(-1.2 + 0.262 * i, -0.145) for i in range(7)] + [(0.70, 0.25), (0.88, 0.12), (1.04, 0.02), (0.88, -0.10), (0.70, -0.22)]
    for i, (x, y) in enumerate(edge):
        bulbs.append((M @ T(x, y, 0.155), ('butter', 'mint', 'candy')[i % 3], 0.024))
    # A chain on each side holding the sign.
    for x in (-0.95, 0.75):
        K.add(tube([(0.1 + x, YF - 0.1, 2.6), (0.1 + x * 1.02, YF - 0.12, H + 0.05)], 0.012, 6), C['char'], line=None)

    # =========================================== festoon of bulbs ======================================================
    def festoon(a, b, sag, n):
        a, b = Vector(a), Vector(b)
        P = [a.lerp(b, i / 24) - Vector((0, 0, sag * 4 * (i / 24) * (1 - i / 24))) for i in range(25)]
        K.add(tube(P, 0.007, 5), C['wine'], line=None)
        for i in range(n):
            t = (i + 0.5) / n
            p = a.lerp(b, t) - Vector((0, 0, sag * 4 * t * (1 - t)))
            K.add(lathe([(0.017, -0.045), (0.02, 0)], 10), C['char'], T(*p))
            bulbs.append((T(p.x, p.y, p.z - 0.075), ('butter', 'candy', 'mint', 'butter', 'orange')[i % 5], 0.038))
    festoon((-HW + 0.1, 2.35, 2.92), (0.4, 1.1, 2.86), 0.20, 9)
    festoon((0.4, 1.1, 2.86), (HW - 0.1, 2.35, 2.9), 0.18, 8)
    festoon((-HW + 0.1, -2.7, 2.85), (0, -2.0, 2.86), 0.2, 8)
    festoon((0, -2.0, 2.86), (HW - 0.1, -2.7, 2.85), 0.2, 8)
    K.group = 'glow'
    for M, c, s in bulbs:
        K.add(blob(s, s, s * 1.12, 2, 12, 8), C[c], M, smooth=True, ink=C['wine'])
    K.group = 'room'

    # =========================================== fried-egg rug, spool table ============================================
    K.add(extrude(wobble(1.62, 1.12, 72, 0.17, rng), 0.014), C['cream'], T(0.08, 0.86, 0.004))
    K.add(extrude(wobble(0.70, 0.62, 48, 0.04, rng), 0.016), C['yolk'], T(0.12, 0.86, 0.019))
    for a0, rr in ((3.75, 0.55), (3.95, 0.46)):
        K.stroke([(0.12 + rr * math.cos(a0 + 0.12 * t), 0.86 + rr * 0.9 * math.sin(a0 + 0.12 * t), 0.036) for t in range(5)], C['white'], None, 3)
    tx, ty, tz = 0.05, 1.10, 0.45
    K.add(lathe([(0.34, 0), (0.34, 0.05)], 30), C['sand'], T(tx, ty, 0.035), angle=50)
    K.add(lathe([(0.17, 0), (0.17, 0.33)], 18), C['coral'], T(tx, ty, 0.08), angle=50)
    for i in range(18):
        a = 2 * math.pi * i / 18
        K.stroke([(tx + 0.171 * math.cos(a), ty + 0.171 * math.sin(a), 0.1), (tx + 0.171 * math.cos(a), ty + 0.171 * math.sin(a), 0.39)], mul(C['coral'], 0.35), None, 0.6, False)
    K.add(lathe([(0.47, 0), (0.475, 0.055)], 44), C['sand'], T(tx, ty, tz - 0.055), angle=50)
    for i in (-2, -1, 0, 1, 2):     # the top's boards
        yy = 0.17 * i + 0.085 if i < 2 else 0.6
        if abs(yy) < 0.46:
            hw = math.sqrt(0.47 ** 2 - yy ** 2)
            K.stroke([(tx - hw, ty + yy, tz + 0.001), (tx, ty + yy + 0.003, tz + 0.001), (tx + hw, ty + yy, tz + 0.001)], mul(C['sand'], 0.3), None, 0.9, False)
    for _ in range(9):
        x, y = r(0.28), r(0.28)
        K.stroke([(tx + x, ty + y, tz + 0.001), (tx + x + r(0.05, 0.14), ty + y + r(0.004), tz + 0.001)], mul(C['sand'], 0.35), None, 0.6)
    K.ring(0.045, T(tx, ty, tz + 0.001), mul(C['sand'], 0.3), 1.0, 14)

    # On the table: a donut on a plate, a melting drink, a game pad, stickers.
    M = T(tx + 0.3, ty - 0.16, tz)
    K.add(lathe([(0.075, 0), (0.115, 0.014), (0.118, 0.018), (0.07, 0.01)], 26), C['white'], M, angle=40)
    def torus(R, rr, n=28, m=12, flat=1.0, z0=0.0, z1=1.0):
        V, F = [], []
        ks = [k for k in range(m)]
        for i in range(n):
            a = 2 * math.pi * i / n
            for k in ks:
                b = 2 * math.pi * k / m
                V.append(((R + rr * math.cos(b)) * math.cos(a), (R + rr * math.cos(b)) * math.sin(a), rr * flat * math.sin(b)))
        for i in range(n):
            for k in ks:
                a, b = i * m + k, i * m + (k + 1) % m
                c = ((i + 1) % n) * m
                F.append((a, c + k, c + (k + 1) % m, b))
        return V, F
    K.add(torus(0.052, 0.034), C['mustard'], M @ T(0, 0, 0.042), smooth=True)
    V, F = torus(0.052, 0.0365, 28, 12)
    V = [(x, y, z if z > -0.004 else -0.004 + 0.012 * math.sin(7 * math.atan2(y, x))) for x, y, z in V]
    F = [f for f in F if max(V[i][2] for i in f) > 0.004]
    K.add((V, F), C['pink'], M @ T(0, 0, 0.044), smooth=True, line=None)
    for _ in range(22):
        a, b = r(0, 6.28), r(0.5, 2.6)
        p = ((0.052 + 0.038 * math.cos(b)) * math.cos(a), (0.052 + 0.038 * math.cos(b)) * math.sin(a), 0.044 + 0.038 * math.sin(b))
        K.add(box(0.012, 0.0035, 0.0035), C[rng.choice(['butter', 'aqua', 'white', 'violet'])], M @ T(*p, rz=r(180)), line=None)
    M = T(tx - 0.27, ty + 0.12, tz)       # cup with a straw, slime running down
    K.add(lathe([(0.036, 0), (0.05, 0.15), (0.054, 0.15), (0.054, 0.162), (0.047, 0.162)], 20), C['red'], M, angle=30)
    K.add(blob(0.05, 0.05, 0.035, 2, 18, 8), C['mint'], M @ T(0, 0, 0.165), smooth=True)
    for a, l in ((-1.9, 0.09), (-1.3, 0.05), (-0.8, 0.075), (2.6, 0.06)):
        x, y = 0.052 * math.cos(a), 0.052 * math.sin(a)
        K.add(tube([(x, y, 0.17), (x * 1.06, y * 1.06, 0.16), (x * 1.0, y * 1.0, 0.16 - l * 0.6), (x * 0.95, y * 0.95, 0.16 - l)], [0.009, 0.011, 0.009, 0.012], 8), C['mint'], M, smooth=True)
    K.add(tube([(0.01, 0, 0.16), (0.018, 0.0, 0.26), (0.055, -0.01, 0.285)], 0.0065, 8), C['white'], M, smooth=True)
    M = T(tx - 0.08, ty - 0.24, tz, rz=16)       # game pad
    K.add(blob(0.075, 0.042, 0.018, 3, 20, 8), C['cream'], M @ T(0, 0, 0.018), smooth=True)
    for sx in (-1, 1):
        K.add(blob(0.028, 0.045, 0.02, 2.2, 14, 8), C['cream'], M @ T(sx * 0.06, -0.025, 0.018, rz=sx * 16), smooth=True)
        K.add(lathe([(0.01, 0), (0.008, 0.01), (0.013, 0.011), (0.013, 0.015)], 12), C['dark'], M @ T(sx * 0.028, -0.014, 0.034))
    for a, c in ((0, 'red'), (90, 'turq'), (180, 'yolk'), (270, 'violet')):
        K.add(lathe([(0.0055, 0), (0.0055, 0.005)], 8), C[c], M @ T(0.052 + 0.012 * math.cos(math.radians(a)), 0.012 + 0.012 * math.sin(math.radians(a)), 0.033), line=None)
    K.add(box(0.026, 0.008, 0.004), C['dark'], M @ T(-0.052, 0.012, 0.034), line=None)
    K.add(box(0.008, 0.026, 0.004), C['dark'], M @ T(-0.052, 0.012, 0.034), line=None)

    # =========================================== the couch you sit on =====================================================
    col, dk = C['lilac'], C['violet']
    K.add(box(2.25, 0.86, 0.20, 0.01, rng), dk, T(0, -0.42, 0.10))
    for x in (-1.0, 1.0):
        for y in (-0.76, -0.08):
            K.add(box(0.09, 0.09, 0.11, 0.004, rng, 1.2), C['maroon'], T(x, y, 0))
    for i, x in enumerate((-0.70, 0, 0.70)):
        K.add(blob(0.352, 0.36, 0.115, 5, 52, 26, 0.05, i, 1.6), vary(col, 0.03), T(x, -0.34, 0.395, rz=r(1.2)), smooth=True)
        K.add(blob(0.352, 0.115, 0.27, 4.5, 52, 30, 0.06, i + 5, 1.6), vary(col, 0.03), T(x, -0.755, 0.70, rx=-9, rz=r(1.5)), smooth=True)
    K.add(blob(1.14, 0.10, 0.36, 7, 64, 28), dk, T(0, -0.9, 0.55, rx=-6), smooth=True)
    for sx in (-1, 1):
        K.add(blob(0.135, 0.46, 0.30, 4, 44, 26, 0.04, sx, 1.5), dk, T(sx * 1.17, -0.44, 0.38), smooth=True)
        K.add(blob(0.155, 0.48, 0.095, 3, 44, 22), col, T(sx * 1.18, -0.44, 0.655), smooth=True)
    # Patches: tape on the arm, a heart on a cushion.
    for a in (35, -35):
        K.add(box(0.17, 0.045, 0.006), C['cream'], T(1.18, -0.20, 0.752, rz=a, rx=-4))
    for x, c, rz, s in ((-0.92, 'yolk', 28, 1.0), (0.95, 'turq', -24, 0.95)):
        K.add(blob(0.24 * s, 0.085, 0.22 * s, 3.2, 44, 28, 0.08, x, 1.4), C[c], T(x, -0.52, 0.70, rx=-24, rz=rz), smooth=True)

    # =========================================== back wall: decks, door, fridge ================================================
    # Rails for the game's own decks (placed by the mod).
    for z in (1.18, 1.92):
        do_plank(Mback @ T(HW + 1.25, z, 0.0), 2.3, 0.09, 0.03, C['cream'], 3, 0.006, 0)
    for x in (-0.45, -0.95, -1.45, -1.95):
        for dx in (-0.06, 0.06):
            K.add(lathe([(0.012, 0), (0.012, 0.075)], 8), C['maroon'], Mback @ T(HW - x + dx, 1.17, 0.03), line='edge', angle=50)
    # The door: crooked planks, a porthole, a rope handle.
    dx0 = 1.10
    for i in range(4):
        do_plank(Mback @ T(HW - (dx0 - 0.36 + 0.24 * i), 1.02, 0.01, rz=90), 2.0 + r(0.03), 0.23, 0.05, C['turq2'], 4, 0.008, 0.5, 0.05)
    for z in (0.36, 1.62):
        K.add(plank(0.94, 0.13, 0.03, rng), C['turq'], Mback @ T(HW - dx0, z, 0.06, rz=r(2)))
    for x, z, L, rz in ((dx0 - 0.56, 1.05, 2.16, 90.6), (dx0 + 0.56, 1.05, 2.16, 89.2), (dx0, 2.16, 1.42, 1.2)):
        K.add(plank(L, 0.15, 0.09, rng, 0.01, 0), vary(C['maroon']), Mback @ T(HW - x, z, 0.0, rz=rz))
    Md = Mback @ T(HW - dx0, 1.62 - 0.0, 0.06)
    K.add(lathe([(0.155, 0), (0.155, 0.06)], 26), C['cream'], Mback @ T(HW - dx0, 1.38 + 0.0, 0.06), angle=50)
    K.add(lathe([(0.115, 0), (0.115, 0.008)], 26), C['sky2'], Mback @ T(HW - dx0, 1.38, 0.12), angle=50)
    K.stroke([(-0.05, -0.04, 0.129), (0.04, 0.06, 0.129)], C['white'], Mback @ T(HW - dx0, 1.38, 0), 3)
    K.add(tube([(0, 0.0, 0.05), (0.0, 0.0, 0.09), (0.02, -0.16, 0.1), (0.0, -0.3, 0.09), (0, -0.3, 0.05)], 0.016, 8), C['sand'], Mback @ T(HW - dx0 + 0.36, 1.1, 0.01), smooth=True)

    # The fridge with a face, on its own feet.
    M = T(2.72, -2.60, 0, rz=8)
    for sx in (-1, 1):
        K.add(blob(0.12, 0.17, 0.07, 2.6, 16, 8), C['turq2'], M @ T(sx * 0.19, 0.1, 0.065), smooth=True)
    K.add(box(0.76, 0.62, 1.62, 0.012, rng, 0.94), C['mint'], M @ T(0, 0, 0.11))
    Mf = M @ Matrix(((-1, 0, 0, 0), (0, 0, 1, 0.302), (0, 1, 0, 0), (0, 0, 0, 1)))
    K.stroke([(-0.37, 1.16, 0.006), (0, 1.155, 0.004), (0.37, 1.165, 0.004)], INK, Mf, 1.6, False)
    for z in (0.92, 1.28):
        K.add(box(0.035, 0.2, 0.04, 0.003, rng), C['steel'], Mf @ T(-0.29, z, 0.0))
    face(Mf @ T(0.03, 1.46, 0.0, rx=2), 0.26, 'meh')
    K.add(extrude(wobble(0.12, 0.05, 20, 0.05, rng), 0.004), C['candy'], Mf @ T(-0.18, 1.36, -0.002), line=None)
    K.add(extrude(wobble(0.05, 0.04, 20, 0.05, rng), 0.004), C['candy'], Mf @ T(0.24, 1.36, -0.002), line=None)
    # Slime out of the bottom door.
    P = [(-0.2, 0.62), (0.18, 0.62), (0.18, 0.40), (0.14, 0.33), (0.10, 0.40), (0.08, 0.5), (0.03, 0.5), (0.0, 0.25), (-0.045, 0.2), (-0.09, 0.25), (-0.11, 0.46), (-0.15, 0.46), (-0.17, 0.36), (-0.2, 0.4)]
    K.add(extrude(rounded(P), 0.02), C['pink'], Mf @ T(0.05, 0, -0.004))
    # On top: a cereal box and a banana.
    K.add(box(0.2, 0.07, 0.28, 0.003, rng), C['orange'], M @ T(-0.18, 0.02, 1.73, rz=14))
    K.add(extrude(wobble(0.06, 0.06, 18, 0.05, rng), 0.004), C['butter'], M @ T(-0.18, 0.02, 1.73, rz=14) @ Matrix(((-1, 0, 0, 0), (0, 0, 1, 0.036), (0, 1, 0, 0.16), (0, 0, 0, 1))))
    K.add(tube([(0.05 + 0.13 * math.cos(a), 0.08, 1.85 + 0.12 * math.sin(a)) for a in [3.6 + 0.36 * i for i in range(7)]], [0.012, 0.024, 0.031, 0.033, 0.03, 0.022, 0.01], 8), C['yolk'], M, smooth=True, line='hull')

    # Locker in the back-left corner beside the ramp, with stickers (slots) and a cone on top.
    M = T(-2.95, -2.68, 0, rz=0)
    K.add(box(0.72, 0.5, 1.55, 0.008, rng, 0.98), C['orange'], M)
    for sx in (-1, 1):
        K.add(box(0.33, 0.02, 1.42, 0.004, rng), vary(C['yolk'], 0.04), M @ T(sx * 0.172, 0.255, 0.06))
        for i in range(4):
            K.stroke([(sx * 0.172 - 0.09, 0.268, 1.36 - 0.035 * i), (sx * 0.172 + 0.09, 0.268, 1.36 - 0.035 * i)], INK, M, 1.2, False)
        K.add(box(0.02, 0.02, 0.1), C['maroon'], M @ T(sx * 0.03, 0.272, 0.75))
    K.add(box(0.27, 0.27, 0.03, 0.003, rng), C['red'], M @ T(0.05, 0, 1.55, rz=18))
    K.add(lathe([(0.105, 0), (0.077, 0.1)], 20, False), C['red'], M @ T(0.05, 0, 1.58, rz=18), line='edge', angle=50)
    K.add(lathe([(0.077, 0), (0.05, 0.1)], 20, False), C['white'], M @ T(0.05, 0, 1.68), line='edge', angle=50)
    K.add(lathe([(0.05, 0), (0.022, 0.1)], 20), C['red'], M @ T(0.05, 0, 1.78), line='edge', angle=50)

    # =========================================== right wall: counter things, crates =============================================
    # Boom box on the counter.
    M = T(HW - 0.14, -0.86, WZ0 + 0.03, rz=-78)
    K.add(box(0.5, 0.17, 0.25, 0.005, rng), C['red'], M)
    Mf = M @ Matrix(((1, 0, 0, 0), (0, 0, -1, -0.087), (0, 1, 0, 0), (0, 0, 0, 1)))
    for sx in (-1, 1):
        disc(Mf @ T(sx * 0.155, 0.105, 0), 0.083, 0.012, C['cream'])
        disc(Mf @ T(sx * 0.155, 0.105, 0.012), 0.058, 0.006, C['dark'])
        disc(Mf @ T(sx * 0.155, 0.105, 0.018), 0.02, 0.006, C['yolk'])
    K.add(box(0.13, 0.08, 0.008), C['cream'], Mf @ T(0, 0.09, 0))
    for i in range(4):
        K.add(box(0.03, 0.022, 0.01), C[('yolk', 'turq', 'cream', 'cream')[i]], Mf @ T(-0.06 + 0.04 * i, 0.20, 0))
    K.add(tube([(-0.2, 0, 0.25), (-0.2, 0, 0.31), (0.2, 0, 0.31), (0.2, 0, 0.25)], 0.011, 8), C['char'], M, line='hull', smooth=False)
    K.add(tube([(0.17, 0.05, 0.25), (0.33, 0.05, 0.55)], 0.004, 5), C['steel'], M, line=None)
    # Two small cacti and an ice cream that has given up.
    for y, s, c in ((1.42, 1.0, 'yolk'), (1.16, 0.8, 'violet')):
        M = T(HW - 0.16, y, WZ0 + 0.03, s=s)
        K.add(lathe([(0.055, 0), (0.075, 0.09), (0.085, 0.09), (0.085, 0.12), (0.07, 0.12)], 16), C[c], M, angle=30)
        K.add(blob(0.062, 0.062, 0.085, 2.2, 16, 12), C['grass'], M @ T(0, 0, 0.18), smooth=True)
        for _ in range(14):
            a, z = r(3.14), r(0.13, 0.25)
            k = 0.063 * math.sqrt(max(0.05, 1 - ((z - 0.18) / 0.085) ** 2))
            K.stroke([(k * math.cos(a), k * math.sin(a), z), (k * 1.25 * math.cos(a), k * 1.25 * math.sin(a), z + 0.008)], mul(C['grass'], 0.2), M, 0.6, False)
        if s < 1:
            K.add(blob(0.022, 0.022, 0.016, 2, 10, 6), C['pink'], M @ T(0, 0, 0.268), smooth=True)
    M = T(HW - 0.2, 0.42, WZ0 + 0.03)
    K.add(extrude(wobble(0.13, 0.10, 30, 0.2, rng), 0.012), C['candy'], M)
    K.add(blob(0.07, 0.07, 0.055, 2, 16, 10), C['candy'], M @ T(0, 0, 0.035), smooth=True)
    K.add(lathe([(0.055, 0), (0.004, 0.15)], 14), C['mustard'], M @ T(0.0, 0, 0.07, rx=16, ry=-10), smooth=True)

    # Milk crates with wheels and tools under the counter.
    def crate(M, c):
        s, h, t = 0.36, 0.30, 0.018
        for sx, sy, lx, ly in ((0, -1, s, t), (0, 1, s, t), (-1, 0, t, s), (1, 0, t, s)):
            for z, hh in ((0, 0.07), (0.115, 0.07), (0.23, 0.07)):
                K.add(box(lx, ly, hh), C[c], M @ T(sx * (s - t) / 2, sy * (s - t) / 2, z))
        for sx in (-1, 1):
            for sy in (-1, 1):
                K.add(box(0.03, 0.03, h), C[c], M @ T(sx * (s / 2 - 0.012), sy * (s / 2 - 0.012), 0))
        K.add(box(s, s, 0.012), C[c], M)
    crate(T(3.18, 1.35, 0, rz=6), 'yolk')
    crate(T(3.17, 0.93, 0, rz=-4), 'turq')
    crate(T(3.18, 1.14, 0.31, rz=12), 'red') if False else None
    # A beach ball and a plank bench along the wall under the counter.
    for i in range(6):
        V, F = blob(0.19, 0.19, 0.19, 2, 24, 14)
        fs = [f for f in F if int(((math.degrees(math.atan2(sum(V[j][1] for j in f), sum(V[j][0] for j in f))) + 360) % 360) // 60) == i]
        K.add((V, fs), C[('red', 'white', 'yolk', 'white', 'turq', 'white')[i]], T(2.98, -0.45, 0.19, rx=28, ry=20), smooth=True, line=None)
    K.add(blob(0.19, 0.19, 0.19, 2, 24, 14), C['white'], T(2.98, -0.45, 0.19), smooth=True, line='hull') if False else None
    K._hull([T(2.98, -0.45, 0.19) @ Vector(v) for v in blob(0.19, 0.19, 0.19, 2, 24, 14)[0]], blob(0.19, 0.19, 0.19, 2, 24, 14)[1], C['wine'])

    # Life ring and frames on the walls.
    M = Mright @ T(YF - 2.18, 1.62, 0.05)
    V, F = torus(0.2, 0.055, 32, 10)
    K.add((V, F), C['cream'], M, smooth=True, colf=lambda i, f: C['red'] if (i // 10) % 8 < 3 else C['cream'])

    # Poster boards (the art on them comes from the game).
    def poster(M, w, h, c):
        K.add(box(w + 0.08, h + 0.08, 0.02, 0.004, rng), C[c], M @ T(0, -(h + 0.08) / 2 + 0, 0) @ T(0, (h + 0.08) / 2, 0))
        for sx in (-1, 1):
            K.add(box(0.12, 0.04, 0.004), C['butter'], M @ T(sx * w / 2, h / 2, 0.021, rz=-sx * 40))
    slots = []
    for nm, MM, x, z, w, h, c, a in (('poster_front_l', Mfront, -2.62, 2.12, 0.62, 0.84, 'cream', 3), ('poster_right', Mright, YF + 2.15, 1.70, 0.78, 0.56, 'cream', -3)):
        M = MM @ T((HW + x) if MM is Mfront else x, z, 0.012, rz=a)
        poster(M, w, h, c)
        slots.append(dict(name=nm, kind='poster', M=M @ T(0, 0, 0.0235), w=w, h=h, tone=1 if MM is Mfront else 0))

    # Stickers on the locker and the fridge.
    ML = T(-2.95, -2.68, 0)
    for nm, M, w, tone in (('sticker_locker_a', ML @ T(-0.17, 0.269, 0.98), 0.24, 0), ('sticker_locker_b', ML @ T(0.17, 0.269, 0.42), 0.22, 0)):
        # Upright on a +y face, seen from the front: x runs to the viewer's right.
        slots.append(dict(name=nm, kind='sticker', M=M @ Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1))) @ T(rz=r(12)), w=w, h=0, tone=tone))
    outside(K)
    return K, slots


# ---- the game's own gear ------------------------------------------------------------------------------------------
# Loaded by the mod from the game (src/SkateProps.cs); here only where each piece goes. Unity room space (x right,
# y up, z forward); slot frames as described in SkateProps: deck/board length +y, graphic +z; wheel axle +x;
# helmet and shoes y up, front +z; posters and stickers x to the viewer's right, y up.
ITEMS = 'Assets/Art/Player/Customisation Item Prefabs/'
NEW = ITEMS + 'New Customisation Items/Skateboard_'
DECK = lambda n: NEW + f'Board - {n}.prefab'
NPC = lambda n: ITEMS + f'NPC/Skateboard_Board - {n}.prefab'
TRUCKS = lambda n: NEW + f'Trucks - {n}.prefab'
WHEELS = lambda n: NEW + f'Wheels - {n}.prefab'
ART = dict(poster_front_l='Assets/Design/Levels/Burnt Rock/CactusGuy_b_Green_2021.jpg',
           poster_right='Assets/Design/Levels/Sketchside/SludgeGuy_2021.png',
           sticker_locker_a='Assets/Design/Levels/Cloverbrook/CrustyGreensCrew_2021_Trans.png',
           sticker_locker_b='Assets/Design/Levels/Burnt Rock/P6_BoneDawgs_12Oct2020.png')


def export_slots(slots):
    from mathutils import Quaternion
    ax = lambda a, d: Quaternion(a, math.radians(d))
    X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
    I = Quaternion()
    out = []

    def put(name, kind, pos, q, keys, size=0.0, w=0.0, h=0.0, tone=1):
        # Quaternions only hold rotations; the numbers are the same in Unity's left-handed space.
        out.append(dict(name=name, kind=kind, keys=keys, pos=list(pos), rot=[q.x, q.y, q.z, q.w], size=size, w=w, h=h, tone=tone))
    # Deck wall: standing on the pegs of the lower rail.
    for i, (x, d) in enumerate(((-0.45, 'HERO_01'), (-0.95, 'CRUZ_01'), (-1.45, 'SUZE-STEEZE_01'), (-1.95, 'GNARLY-MIKE_01'))):
        put(f'walldeck{i}', 'deck', (x, 1.59, YB + 0.115), ax(Z, 180), [DECK(d)], 0.8, tone=0)
    # Boards: by the door, on the ramp's deck beside the letters, and left lying on the floor.
    put('doorboard', 'board', (0.22, 0.41, YB + 0.20), ax(X, -15), [DECK('CHIFFON_01'), TRUCKS('SILVAS_01'), WHEELS('FRESH_01')], 0.8, tone=0)
    put('rampboard', 'board', (-HW + 0.20, 1.25 + 0.40, 1.13), ax(Y, 90) @ ax(X, -15), [NPC('DUSTY_01'), TRUCKS('TENZAS_01'), WHEELS('JUICE_01')], 0.8)
    put('floorboard', 'board', (2.05, 0.115, 0.62), ax(Y, 62) @ ax(X, 90), [DECK('CRUZ_01'), TRUCKS('SILVAS_01'), WHEELS('PINK_01')], 0.8)
    put('helmet', 'helmet', (-1.88, 1.31, 2.03), ax(Y, 168) @ ax(X, -6), [ITEMS + 'New Customisation Items/Hat - NOTEC-HELMET_01.prefab'], 0.54)
    for k, x, a in (('shoeL', 1.62, 24), ('shoeR', 1.80, 8)):
        put(k, k, (x, 0.0, 0.02), ax(Y, a), [ITEMS + 'NPC/Feet - DUSTY-SHOES_01.prefab'], 0.28)
    put('tablewheel0', 'wheel', (-0.10, 0.45 + 0.018, 1.36), ax(Z, 90), [WHEELS('PINK_01')], 0.054)
    put('tablewheel1', 'wheel', (0.0, 0.45 + 0.027, 1.40), ax(Y, 70), [WHEELS('SLIME_01')], 0.054)
    for s in slots:      # posters and stickers: only position, viewer's right and up matter
        M = s['M']; p = M.translation
        r_, u_ = M.col[0].xyz.normalized(), M.col[1].xyz.normalized()
        r_, u_ = Vector((r_.x, r_.z, r_.y)), Vector((u_.x, u_.z, u_.y))
        n = r_.cross(u_)      # the same formula gives Unity's z axis for x = r, y = u
        q = Matrix((r_, u_, n)).transposed().to_quaternion()
        put(s['name'], s['kind'], (p.x, p.z, p.y), q, [ART[s['name']]], w=s['w'], h=s['h'], tone=s['tone'])
    return out


def outside(K):
    """The view: boardwalk, beach, sea and clouds. Unlit colours, paler with distance, as in the game."""
    K.group = 'outside'
    r, rng = K.r, K.rng
    far = lambda c, t: mix(C[c] if isinstance(c, str) else c, C['sky'], t)
    li = lambda c, t: mix(mix(mul(c, 0.25), INK, 0.4), C['sky'], t)

    def add(VF, c, M=None, t=0.0, **kw):
        c = far(c, t)
        K.add(VF, c, M, ink=li(c, t), **kw)
    # Sky dome: a big curved backdrop in bands.
    V, F, Cc = [], [], []
    n, m = 24, 14
    for j in range(m + 1):
        z = -14 + 100 * (j / m) ** 1.4
        for i in range(n + 1):
            a = -1.9 + 3.8 * i / n
            V.append((HW + 130 * math.cos(a), 130 * math.sin(a), z))
    for j in range(m):
        for i in range(n):
            a = j * (n + 1) + i
            F.append((a, a + n + 1, a + n + 2, a + 1))
    K.add((V, F), C['sky'], line=None, colf=lambda i, f: mix(C['sky'], C['sky2'], min(1, (i // n) / 7)))
    # Sea and beach.
    add((([(HW + 5, -120, -1.5), (HW + 128, -120, -1.5), (HW + 128, 120, -1.5), (HW + 5, 120, -1.5)]), [(0, 1, 2, 3)]), 'sea', t=0.12, line=None)
    P = [(HW + 9 + 1.3 * math.sin(y * 0.22) + 0.5 * math.sin(y * 0.61), y) for y in range(-60, 61, 2)]
    add(extrude([(HW, 60), (HW, -60)] + P, 0.02), 'sand', T(0, 0, -1.48), 0.05)
    for k, (off, th, t) in enumerate(((0.5, 0.35, 0), (1.9, 0.2, 0.1), (3.6, 0.16, 0.2))):
        Q = [(x + off + 0.18 * math.sin(y * 0.9 + k), y) for x, y in P]
        add(extrude(Q + [(x + th * (1 + 0.6 * math.sin(y * 1.3 + k)), y) for x, y in Q[::-1]], 0.02), 'white', T(0, 0, -1.47), t * 0.5, line=None)
    for _ in range(26):      # glints on the water
        x, y, l = HW + r(16, 95), r(-60, 60), r(1.5, 5)
        add(extrude([(-l / 2 * 0.2, -l), (l * 0.03, 0), (0, l), (-l * 0.06, 0.1)], 0.01), 'white', T(x, y, -1.48), 0.35, line=None)
    # Islands with an odd rock: soft, pale silhouettes.
    for y, s, h, t in ((-34, 15, 7, 0.55), (26, 20, 9, 0.6), (52, 14, 15, 0.68)):
        add(blob(s * 0.5, s, h, 2.6, 26, 12, 0.35, y, 1.7), 'sage', T(HW + 92, y, -2), t, smooth=True)
    # A sleepy volcano made of ice cream.
    M = T(HW + 84, -6, -2)
    add(lathe([(15, 0), (11, 6), (7.5, 12), (5, 17), (4.2, 18)], 28), 'coral', M, 0.52, smooth=True)
    add(blob(6.4, 6.4, 4.2, 2.3, 24, 12, 0.25, 3, 2.0), 'cream', M @ T(0, 0, 19), 0.35, smooth=True)
    add(blob(4.6, 4.6, 3.2, 2.2, 22, 12, 0.2, 8, 2.0), 'candy', M @ T(0.2, 0.4, 23), 0.4, smooth=True)
    add(blob(1.1, 1.1, 1.1, 2, 14, 10), 'red', M @ T(0, 0.3, 27), 0.3, smooth=True)
    ink = li(C['coral'], 0.35)
    for sy in (-1, 1):
        K.stroke([(HW + 84 - 9.1, -6 + sy * 2.6 + a, 9 - 0.9 * math.sin(math.pi * (a + 1.1) / 2.2) - 2 + 1.6) for a in (-1.1, -0.6, 0, 0.6, 1.1)], ink, None, 5)
    K.stroke([(HW + 84 - 10.6, -6 + a, 5.4 - 0.7 * math.cos(a * 1.5) - 1) for a in (-1.2, -0.7, 0, 0.7, 1.2)], ink, None, 5)
    # Clouds: flat puffs.
    for x, y, z, s, t in ((95, -44, 30, 8, .2), (100, 12, 36, 10, .2), (92, 40, 24, 7, .25), (105, -20, 48, 9, .1), (88, 66, 38, 9, .15)):
        for dx, dz, k in ((0, 0, 1), (1.0, -0.15, 0.72), (-1.05, -0.2, 0.66), (0.45, 0.45, 0.7)):
            add(blob(s * 0.3 * k, s * k, s * 0.62 * k, 2.2, 22, 12), 'white', T(HW + x - k, y + dx * s, z + dz * s), t, smooth=True)

    # Palms on the beach: leaning trunks, chunky leaves.
    def palm(x, y, h, lean, t):
        base = Vector((HW + x, y, -1.5))
        P = [base + Vector((0.02 * h * i * 0.2, lean * (i / 7) ** 1.8, h * i / 7)) for i in range(8)]
        add(tube(P, [0.17, 0.15, 0.13, 0.12, 0.115, 0.11, 0.105, 0.12], 9), 'brick', None, t, smooth=True)
        for i in range(1, 7):
            K.ring(0.135, T(*P[i]), li(C['brick'], t), 0.8, 10)
        for i in range(9):
            a = 40 * i + r(8)
            L = r(1.25, 1.75)
            V, F = [], []
            for j in range(7):
                u = j / 6
                w = 0.30 * math.sin(math.pi * min(1, u * 0.92 + 0.08)) ** 0.8 * (1 - 0.15 * (j % 2)) + 0.012
                z = 0.42 * math.sin(u * 2.4) - 1.0 * u * u
                V += [(u * L, -w, z - 0.10), (u * L, 0, z), (u * L, w, z - 0.10)]
            for j in range(6):
                b = 3 * j
                F += [(b, b + 3, b + 4, b + 1), (b + 1, b + 4, b + 5, b + 2)]
            c = mix(C['leaf'], C['sage'], rng.random() * 0.6)
            K.add((V, F), far(c, t), T(*P[-1], rz=a), ink=li(c, t), angle=20)
        for i in range(3):
            add(blob(0.13, 0.13, 0.13, 2, 10, 8), 'maroon', T(P[-1].x + 0.15 * math.cos(i * 2.1), P[-1].y + 0.15 * math.sin(i * 2.1), P[-1].z - 0.12), t, smooth=True)
    palm(3.4, -1.9, 4.6, 0.9, 0.06)
    palm(6.2, 3.6, 5.4, -1.1, 0.16)
    palm(4.6, 4.9, 4.2, 0.6, 0.12)
    # Boardwalk rail in front of the hatch, turquoise planks.
    y = -7.0
    while y < 8:
        w = r(0.26, 0.36)
        add(plank(1.7 + r(0.12), w - 0.02, 0.07, rng, 0.02, 0.3), 'turq', T(HW + 1.05, y + w / 2, -0.12, rz=r(1.0)), 0.03)
        y += w
    # Beach things: umbrella, deck chair, a lifeguard hut and an inflatable duck on the water.
    M = T(HW + 6.6, -0.6, -1.46)
    add(tube([(0, 0, 0), (0, 0.1, 2.1)], 0.035, 8), 'cream', M, 0.08, smooth=True)
    for i in range(8):
        a0, a1 = math.radians(45 * i), math.radians(45 * (i + 1))
        V = [(0, 0, 0.55), (1.15 * math.cos(a0), 1.15 * math.sin(a0), 0), (1.15 * math.cos(a1), 1.15 * math.sin(a1), 0), (0.65 * math.cos(a1), 0.65 * math.sin(a1), 0.34), (0.65 * math.cos(a0), 0.65 * math.sin(a0), 0.34)]
        add((V, [(0, 4, 3), (4, 1, 2, 3)]), 'red' if i % 2 else 'cream', M @ T(0, 0.08, 1.85, rx=-10), 0.08, angle=60)
    M = T(HW + 8.2, 2.6, -1.46, rz=-15)
    for sx in (-1, 1):
        for sy in (-1, 1):
            add(box(0.12, 0.12, 1.3, 0.01, rng), 'brick', M @ T(sx * 0.7, sy * 0.7, 0, ry=-sx * 4), 0.14)
    add(box(1.9, 1.9, 0.12, 0.02, rng), 'salmon', M @ T(0, 0, 1.25), 0.14)
    add(box(1.3, 1.3, 1.05, 0.02, rng, 0.94), 'coral', M @ T(0, 0, 1.37), 0.14)
    add(box(0.03, 0.62, 0.5, 0.01, rng), 'navy', M @ T(-0.645, 0, 1.68), 0.25)
    add(([(-0.95, -0.95, 0), (0.95, -0.95, 0), (0.95, 0.95, 0), (-0.95, 0.95, 0), (0, -0.75, 0.62), (0, 0.75, 0.62)], [(3, 2, 1, 0), (0, 1, 4), (2, 3, 5), (1, 2, 5, 4), (3, 0, 4, 5)]), 'brick', M @ T(0, 0, 2.4), 0.14)
    M = T(HW + 17, -5.0, -1.45, rz=200)
    add(blob(1.5, 1.05, 0.55, 2.6, 22, 12), 'yolk', M @ T(0, 0, 0.35), 0.18, smooth=True)
    add(blob(0.62, 0.6, 0.62, 2, 18, 12), 'yolk', M @ T(0.95, 0, 1.45), 0.18, smooth=True)
    add(blob(0.3, 0.26, 0.11, 2.2, 14, 8), 'orange', M @ T(1.6, 0, 1.36), 0.18, smooth=True)
    for sy in (-1, 1):
        add(blob(0.07, 0.07, 0.1, 2, 10, 8), 'dark', M @ T(1.42, sy * 0.3, 1.62), 0.2, smooth=True, line=None)
    # Gulls.
    for x, y, z in ((30, -8, 9), (34, -5, 11), (40, 9, 13), (26, 12, 8)):
        K.stroke([(HW + x, y - 0.7, z + 0.2), (HW + x, y - 0.35, z + 0.42), (HW + x, y, z), (HW + x, y + 0.35, z + 0.42), (HW + x, y + 0.7, z + 0.2)], li(C['navy'], 0.2), None, 2.0)
    K.group = 'room'
