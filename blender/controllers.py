"""The two VR controllers in the look of the room: original cartoon models, laid out so that every stick, button and
trigger sits where it does on the Steam Frame controllers (positions only; the shapes are our own).

blender -b --factory-startup -P blender/controllers.py            writes blender/out/ctl_*.bytes and renders/ctl_*.png

Measurements are in millimetres in SteamVR's device space (x right, y up, z towards the player), or on the plate:
r right, d down towards the player, n out of the plate (towards the thumb). The left controller is the mirror image.
Each moving part is a mesh of its own, in its rest position: the mod moves it as SteamVR says the real one moves.
"""
import math
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy
from mathutils import Matrix, Quaternion, Vector
from toonkit import *
from room import C, SUN

MM = 0.001


def dev(x, y, z):
    """Device space (mm) -> Blender space (m): x right, y forward, z up."""
    return Vector((x, -z, y)) * MM


# The plate: its normal is the direction opposite to a button press.
_n = Vector((-0.1654, 0.8063, -0.5679)).normalized()
_r = (Vector((1, 0, 0)) - _n * _n.x).normalized()
_d = _r.cross(_n)
_ax = [Vector((v.x, -v.z, v.y)) for v in (_r, -_d, _n)]
PLATE = Matrix(((*[a.x for a in _ax], 0), (*[a.y for a in _ax], 0), (*[a.z for a in _ax], 0), (0, 0, 0, 1))) @ Matrix.Diagonal((MM, MM, MM, 1))


def pl(r, d, n, rx=0, ry=0, rz=0):
    """Local frame on the plate (mm): x right, y away from the player, z out."""
    return PLATE @ T(r, -d, n, rx, ry, rz)


def on_plate(x, y, z):
    v = Vector((x, y, z))
    return v.dot(_r), v.dot(_d), v.dot(_n)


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


def oval(rx, ry, n=20):
    return [(rx * math.cos(2 * math.pi * i / n), ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


LETTER = dict(
    A=[[(-.55, -.8), (0, .85), (.55, -.8)], [(-.33, -.2), (.33, -.2)]],
    B=[[(-.45, -.8), (-.45, .8), (.2, .8), (.45, .55), (.4, .2), (.1, .05), (-.45, .05)], [(.1, .05), (.5, -.2), (.5, -.55), (.2, -.8), (-.45, -.8)]],
    X=[[(-.5, -.8), (.5, .8)], [(-.5, .8), (.5, -.8)]],
    Y=[[(-.5, .8), (0, 0), (.5, .8)], [(0, 0), (0, -.8)]])

STICK = on_plate(-24.7, 9.4, 46.4)
A, B, X, Y = (on_plate(*p) for p in ((3.99, 8.0, 46.13), (11.84, 3.16, 37.68), (-5.57, 2.31, 40.49), (2.19, -2.42, 31.94)))
MENU, SYSTEM = on_plate(-13.36, -6.67, 32.34), on_plate(-5.24, 11.25, 59.39)
DPAD = on_plate(3.45, 0.99, 40.3)       # mirrored from the left controller
TOP = -25.0                             # the plate's surface


def build(side):
    """One controller; the left one is modelled as a right one and mirrored."""
    K = Kit(3)
    left = side == 'left'
    F = Matrix.Diagonal((-1, 1, 1, 1)) if left else Matrix.Identity(4)
    main, dark, light, accent = (C['turq'], C['teal'], C['cream'], C['orange']) if left else (C['yolk'], C['mustard'], C['cream'], C['pink'])
    ink = C['dark']

    def part(name):
        K.group = f'ctl_{side}_{name}'

    def add(VF, col, M, **kw):
        K.add(VF, col, F @ M, **kw)

    def stroke(P, M, **kw):
        K.stroke(P, M=F @ M, **kw)

    # ---- body: a fat rounded plate, a neck under it and a grip like a rolled-up piece of griptape
    part('body')
    out = rounded([(-50, -18), (-42, -2), (-20, 1), (4, -1), (19, -15), (21, -36), (12, -55), (-6, -66), (-26, -64), (-46, -50), (-53, -34)], 3)
    add(loft(out, [(9, -45), (3, -42), (0, -37), (0, -31), (1.2, -27.5), (4, TOP)]), main, PLATE, smooth=True)
    add(loft(out, [(4.5, TOP - 0.6), (5.2, TOP + 0.5)]), light, PLATE, smooth=False, angle=60)
    add(blob(18, 20, 15, 2.6, 32, 16), main, Matrix.Translation(dev(-2, -13, 60)) @ T(rx=-32, s=MM), smooth=True)
    path, R = smooth_path([dev(-1, -14, 62), dev(0, -7, 82), dev(1, -4, 104), dev(1.5, -4, 126), dev(1.5, -5, 141)], [15.5 * MM, 15.5 * MM, 17 * MM, 17.5 * MM, 15 * MM], 4)
    add(tube(path, R, 28), main, Matrix.Identity(4), smooth=True)
    # Griptape round the grip: a dark sleeve with a torn edge, and the butt as a skate wheel.
    a, Ra = smooth_path([dev(1.2, -4, 121), dev(1.5, -4, 130), dev(1.5, -5, 140)], [18.2 * MM, 18.0 * MM, 16.2 * MM], 3)
    add(tube(a, Ra, 28), ink, Matrix.Identity(4), smooth=True)
    add(lathe([(9, -1), (15, 0), (17, 3), (17, 8), (14.5, 11), (7, 11.6)], 28), accent, Matrix.Translation(dev(1.5, -5, 140)) @ T(rx=90, s=MM), smooth=True)
    add(lathe([(6.5, 11), (6.5, 12.6), (3, 12.8)], 16), light, Matrix.Translation(dev(1.5, -5, 140)) @ T(rx=90, s=MM), smooth=True)
    # A face on the back of the grip: things have faces here.
    back = lambda x, z, h: Matrix.Translation(dev(1 + x, -4 + h, z)) @ T(s=MM)
    for s in (-1, 1):
        add(blob(4.6, 5.4, 2.2), C['white'], back(s * 5.6, 93, 15.0) @ T(ry=s * 16), smooth=True)
        add(blob(2.1, 2.8, 1.2), ink, back(s * 5.0, 92.2, 17.0) @ T(ry=s * 14), smooth=True, line=None)
    P = [(5.5 * t, -2.6 * (1 - t * t) , 0) for t in [i / 5 - 1 for i in range(11)]]
    stroke([(p[0], p[1], -0.055 * p[0] ** 2) for p in P], back(0, 103, 17.3), w=1.7, ink=INK)
    # Sockets, screws and a stripe on the plate.
    add(lathe([(14, 0), (14, 1.3), (12.6, 1.8), (11.5, 0.9)], 24), accent, pl(STICK[0], STICK[1], TOP), smooth=True)
    add(lathe([(11.6, 0), (11.6, 1.1)], 24), ink, pl(STICK[0], STICK[1], TOP), line=None)
    for q in ((-35, 15), (9, 13)):
        add(lathe([(1.7, 0), (1.7, 0.9)], 10), C['steel'], pl(*q, TOP + 0.4), angle=60)
        stroke([(-1, -0.6, 1.0), (1, 0.6, 1.0)], pl(*q, TOP + 0.4), w=0.7, taper=False)

    # ---- thumbstick: a skateboard wheel on its axle
    part('thumbstick')
    M = pl(STICK[0], STICK[1], TOP)
    add(lathe([(5, -3), (4.6, 6)], 14), ink, M, line=None)
    M = M @ T(z=2.4)      # clear of its socket, also when tilted all the way
    add(lathe([(7, 3.2), (10.2, 4.2), (11.2, 6), (11.2, 8), (10, 10), (7.6, 10.6)], 22), light, M, smooth=True)
    add(lathe([(7.4, 10.2), (6.8, 10.9), (5.4, 9.6)], 20), accent, M, smooth=True, line=None)
    add(lathe([(5.6, 9.2), (5.6, 9.8)], 16), C['steel'], M, line=None)
    K.ring(7.4, F @ M @ T(z=10.7), w=0.7, n=20)
    K.ring(5.2, F @ M @ T(z=9.9), w=0.6, n=16)
    add(lathe([(2.0, 9.5), (2.0, 10.7)], 6), ink, M, line=None)

    # ---- buttons: a cap floating on a dark stem. The gap under it is as deep as the press (MOVES, gain), so a pressed
    # button rests on the plate and stays visible as a whole.
    def button(name, at, col, rad, gap, thick, letter=None):
        part(name)
        M = pl(at[0], at[1], TOP)
        low = 0.8 + gap; high = low + thick
        add(lathe([(rad * 0.72, -2.5), (rad * 0.72, low + 0.3)], 18), ink, M, line=None)
        add(lathe([(rad * 0.9, low), (rad, low + 0.4), (rad, high - 1.2), (rad * 0.86, high - 0.2), (rad * 0.6, high)], 18), col, M, smooth=True)
        for s in LETTER.get(letter, []):
            stroke([(x * rad * 0.62, y * rad * 0.62, high + 0.15) for x, y in s], M, w=1.0 if letter == 'B' else 1.25, taper=False, ink=C['white'])

    def well(at, rad):
        part('body')
        add(lathe([(rad, 0.2), (rad, 0.7)], 20), ink, pl(at[0], at[1], TOP), line=None)

    if left:
        # The D-pad: one cross, tilting as a whole, with arrows.
        well(DPAD, 13.2)
        part('dpad')
        M = pl(DPAD[0], DPAD[1], TOP)
        w, l = 3.9, 11.5
        P = [(-w, -l), (w, -l), (w, -w), (l, -w), (l, w), (w, w), (w, l), (-w, l), (-w, w), (-l, w), (-l, -w), (-w, -w)]
        add(lathe([(6.5, -2.5), (6.5, 3.6)], 18), ink, M, line=None)
        M = M @ T(z=2.4)      # room for an arm to go down
        add(extrude(P, 3.1), C['pink'], M @ T(z=1.1), angle=30)
        for k in range(4):
            stroke([(-1.7, 7.0, 4.35), (0, 9.4, 4.35), (1.7, 7.0, 4.35)], M @ T(rz=90 * k), w=1.4, taper=False, ink=C['white'])
        add(lathe([(2.2, 4.0), (1.6, 4.7)], 12), C['cream'], M, line='edge', angle=50)
    else:
        for name, at, col in (('button_a', A, C['leaf']), ('button_b', B, C['red']), ('button_x', X, C['blue']), ('button_y', Y, C['orange'])):
            well(at, 5.9)
            button(name, at, col, 5.0, 2.1, 3.0, name[-1].upper())
    well(MENU, 4.9)
    button('button_view' if left else 'button_menu', MENU, C['white'], 4.0, 1.7, 2.0)
    for y in ((-1.2, 1.2) if left else (-1.4, 0, 1.4)):
        stroke([(-1.8, y, 4.65), (1.8, y, 4.65)], pl(MENU[0], MENU[1], TOP), w=0.8, taper=False)
    well(SYSTEM, 5.4)
    button('button_system', SYSTEM, C['violet'], 4.5, 1.7, 2.0)
    star = [((2.9 if i % 2 == 0 else 1.25) * math.sin(math.pi * i / 5), (2.9 if i % 2 == 0 else 1.25) * math.cos(math.pi * i / 5)) for i in range(10)]
    add(extrude(star, 0.7), C['butter'], pl(SYSTEM[0], SYSTEM[1], TOP + 4.3), angle=60)

    # ---- trigger: a curled finger hook; bumper: a fat bar under the plate's edge; grip button on the inner side
    def across(P, half, bevel):
        """A side outline (d, n) made solid along r, its edges rounded."""
        Vv, Ff = loft([(-d, n) for d, n in P], [(bevel, -half), (0, -half + bevel), (0, half - bevel), (bevel, half)])
        return [(z, x, y) for x, y, z in Vv], Ff
    part('trigger')
    prof = rounded([(33, -46), (16, -48), (8, -57), (4, -72), (9, -77), (15, -73), (20, -64), (34, -58)], 2)
    add(across(prof, 12.5, 2.6), accent, pl(-15, 0, 0), smooth=True)
    part('bumper')
    add(blob(18.5, 7.5, 5.6, 3.2), dark, pl(-15, 11, -47), smooth=True)
    part('button_grip')
    add(blob(4, 11, 6.5, 2.8), ink, Matrix.Translation(dev(-16, -5.5, 86)) @ T(s=MM), line=None)
    add(blob(3, 13, 8.5, 2.8), accent, Matrix.Translation(dev(-21.5, -5.5, 86)) @ T(s=MM), smooth=True)
    for z in (80, 86, 92):
        stroke([(-3.1, 0, -3.5), (-3.2, 0, 0), (-3.1, 0, 3.5)], Matrix.Translation(dev(-21.5, -5.5, z)) @ T(s=MM), w=1.0)
    return K


# ---- how far everything moves ------------------------------------------------------------------------------------
# What SteamVR reports for each part of the right controller, fully pressed: position in mm and rotation (x y z w), in
# Unity's space (z forward), read out in the game. The left one mirrors it.
MOVES = dict(
    button_a=((0.232, -1.129, -0.795), (0, 0, 0, 1)),
    button_menu=((0.141, -0.685, -0.483), (0, 0, 0, 1)),
    bumper=((1.572, 1.418, -1.555), (-0.00375, 0.01829, 0.01288, 0.99974)),
    trigger=((-0.021, -10.593, 4.614), (0.11956, 0.00922, 0.02173, 0.99255)),
    button_grip=((-8.843, -3.001, 1.685), (0.01585, -0.07728, -0.05443, 0.99540)),
    dpad=((0.600, -5.632, -0.908), (0.05989, 0.00462, 0.01089, 0.99813)),              # up
    thumbstick=((-0.596, 17.467, -4.138), (-0.17036, -0.01314, -0.03096, 0.98481)))    # down
for _p in ('button_b', 'button_x', 'button_y'):
    MOVES[_p] = MOVES['button_a']
MOVES['button_view'] = MOVES['button_system'] = MOVES['button_menu']


def gain(part):
    """How much of that movement the mod shows: the same numbers as ToonHands.Gain."""
    if part == 'button_grip':
        return 0.3
    if part[-2:] in ('_a', '_b', '_x', '_y'):
        return 1.5
    return 2.0 if part.startswith('button_') else 1.0


def moves(side, part):
    """The part's fully pressed positions as matrices in Blender space: one, or one per direction."""
    p, q = MOVES[part]
    k = gain(part)
    R = Quaternion((1, 0, 0, 0)).slerp(Quaternion((q[3], q[0], q[1], q[2])), min(k, 1.0))
    if k > 1:
        ax, an = Quaternion((q[3], q[0], q[1], q[2])).to_axis_angle()
        R = Quaternion(ax, an * k)
    M = Matrix.Translation(Vector(p) * k * MM) @ R.to_matrix().to_4x4()
    S = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))      # Unity (x, y, z) -> Blender (x, z, y)
    M = S @ M @ S
    n = {'dpad': 4, 'thumbstick': 8}.get(part, 1)
    out = []
    for i in range(n):
        at = DPAD if part == 'dpad' else STICK
        turn = pl(at[0], at[1], 0, rz=360 / n * i) @ pl(at[0], at[1], 0).inverted()
        m = turn @ M @ turn.inverted()
        if part == 'thumbstick':      # and clicked in
            m = PLATE @ T(z=-0.5) @ PLATE.inverted() @ m
        F = Matrix.Diagonal((-1, 1, 1, 1))
        out.append(F @ m @ F if side == 'left' else m)
    return out


def check(obs):
    """How much of each part's visible surface goes into the rest of the controller when it is pressed all the way."""
    from mathutils.bvhtree import BVHTree
    bad = 0
    for side in ('left', 'right'):
        part = {g[len(f'ctl_{side}_'):]: ob.data for (s, g), ob in obs.items() if s == side and not g.endswith('_ink')}
        for name, me in part.items():
            if name == 'body':
                continue
            V, P = [], []
            for other, m in part.items():
                if other != name:
                    o = len(V)
                    V += [v.co / MM for v in m.vertices]; P += [[i + o for i in f.vertices] for f in m.polygons]
            tree = BVHTree.FromPolygons(V, P)
            up = PLATE.to_3x3() @ Vector((0, 0, 1))
            if name == 'button_grip':
                up = Vector((1 if side == 'left' else -1, 0, 0))
            elif name in ('trigger', 'bumper'):
                up = dev(0, -0.5, -1)
            up = up.normalized()

            def depth(p):
                """How deep p is inside something, along 'up' (0 = in the open)."""
                n, far, q = 0, 0.0, p
                for _ in range(40):
                    hit, no, _, d = tree.ray_cast(q, up)
                    if hit is None:
                        break
                    n += 1 if no.dot(up) > 0 else -1
                    far = (hit - p).dot(up)
                    q = hit + up * 1e-3
                return far if n > 0 else 0.0
            # Not the dark stems under the caps: those are meant to go in.
            ink = {j for j, c in enumerate(me.color_attributes['Col'].data) if sum(abs(a - b) for a, b in zip(c.color[:3], C['dark'])) < 1e-3}
            pts = []
            for f in me.polygons:
                if f.loop_start in ink:
                    continue
                c = [me.vertices[i].co / MM for i in f.vertices]
                for i in range(len(c)):      # spread over the face: a side is one tall face
                    a, b, m = c[i], c[(i + 1) % len(c)], f.center / MM
                    area = (a - m).cross(b - m).length / 2
                    pts += [(m.lerp(a.lerp(b, u), t), area * t) for t in (0.3, 0.6, 0.9) for u in (0.1, 0.5, 0.9)]
            seen = [(p, a) for p, a in pts if depth(p) == 0]
            worst = (0, 0)
            for M in moves(side, name):
                D = [(depth((M @ (p * MM)) / MM), a) for p, a in seen]
                worst = max(worst, (sum(a for d, a in D if d > 0.05) / sum(a for _, a in seen), max(d for d, _ in D)))
            # The trigger and bumper hinge inside the body: a little of their back edge goes in, their front stays out.
            bad += worst[0] > (0.1 if name in ('trigger', 'bumper') else 0.005)
            print(f'[ctl] {side} {name}: {100 * worst[0]:.0f}% of what you see goes under when pressed, {worst[1]:.1f} mm deep')
    return bad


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


def render(obs):
    sc = bpy.context.scene
    tm = toon()
    im = bpy.data.materials.new('Ink'); im.use_nodes = True; im.use_backface_culling = True
    N = im.node_tree.nodes; N.clear()
    c = N.new('ShaderNodeVertexColor'); c.layer_name = 'Col'; e = N.new('ShaderNodeEmission'); o = N.new('ShaderNodeOutputMaterial')
    im.node_tree.links.new(c.outputs[0], e.inputs[0]); im.node_tree.links.new(e.outputs[0], o.inputs[0])
    for (side, name), ob in obs.items():
        ob.data.materials.append(im if name.endswith('_ink') else tm)
        ob.location.x = -0.05 if side == 'left' else 0.05
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    for n in w.node_tree.nodes:
        if n.type == 'BACKGROUND':
            n.inputs[0].default_value = (*C['salmon'], 1)
    for e in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            sc.render.engine = e; break
        except TypeError:
            pass
    sc.eevee.taa_render_samples = 32
    sc.view_settings.view_transform = 'Standard'
    sc.render.resolution_x, sc.render.resolution_y = 1200, 800
    cam = bpy.data.cameras.new('cam'); cam.clip_start = 0.01; cam.angle = math.radians(32)
    co = bpy.data.objects.new('cam', cam); sc.collection.objects.link(co); sc.camera = co
    aim = dev(0, -8, 75)
    os.makedirs(os.path.join(HERE, 'renders'), exist_ok=True)
    for name, at in (('player', (0, -0.22, 0.36)), ('top', (0, 0.17, 0.36)), ('front', (0.12, 0.36, 0.12)), ('side', (0.40, -0.02, 0.06)), ('inner', (-0.22, -0.18, 0.28))):
        co.location = aim + Vector(at)
        co.rotation_euler = (aim - co.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = os.path.join(HERE, 'renders', f'ctl_{name}.png')
        bpy.ops.render.render(write_still=True)
    # The same with everything held down (the D-pad and the sticks one way), close by.
    cam.angle = math.radians(28)
    for (side, g), ob in obs.items():
        ob.location.x *= 1.3
    for state in ('rest', 'pressed'):
        if state == 'pressed':
            for (side, g), ob in obs.items():
                part = g[len(f'ctl_{side}_'):].replace('_ink', '')
                if part != 'body':
                    ob.matrix_world = Matrix.Translation(ob.location) @ moves(side, part)[0]
        for name, at, to in (('plate', (0, -0.16, 0.30), dev(0, 5, 45)), ('low', (0, -0.34, 0.14), dev(0, 5, 45)), ('grip', (0.0, 0.05, 0.42), dev(0, -8, 75)), ('front', (0.12, 0.36, 0.0), dev(0, -20, 55))):
            co.location = to + Vector(at)
            co.rotation_euler = (to - co.location).to_track_quat('-Z', 'Y').to_euler()
            sc.render.filepath = os.path.join(HERE, 'renders', f'ctl_{state}_{name}.png')
            bpy.ops.render.render(write_still=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
out = os.path.join(HERE, 'out')
os.makedirs(out, exist_ok=True)
for f in os.listdir(out):
    if f.startswith('ctl_'):
        os.remove(os.path.join(out, f))
obs = {}
for side in ('left', 'right'):
    for g, ob in build(side).build('ctl', eye=(0, -0.3, 0.45), wmin=0.0003).items():
        nv, nt = write_mesh(ob, os.path.join(out, g + '.bytes'), g.endswith('_ink'))
        print(f'[ctl] {g}: {nv} vertices, {nt} triangles')
        obs[side, g] = ob
if check(obs):
    print('[ctl] WARNING: pressed parts sink into the controller')
render(obs)
print('[ctl] DONE')
