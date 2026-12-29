"""Measures the controllers SteamVR knows: where each stick, button and trigger is and how it moves, how thick the grip is.
Only numbers go into blender/controllers.json; the cartoon models in controllers.py are our own shapes around them.

blender -b --factory-startup -P blender/measure_controllers.py        needs SteamVR; only to add a controller or refresh
"""
import json
import os
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
VR = os.environ.get('STEAMVR', 'C:/Program Files (x86)/Steam/steamapps/common/SteamVR')
# Our name -> SteamVR's render model, and a point inside its grip (x, y) at a few z, in mm.
MODELS = dict(
    frame=('drivers/frame_controller/resources/rendermodels/frame_controller_', {95: (1, -4), 125: (1, -4)}),
    quest3=('resources/rendermodels/oculus_quest_plus_controller_', {95: (6, -2), 110: (6, -2), 125: (7, -3)}),
    quest2=('resources/rendermodels/oculus_quest2_controller_', {95: (3, -4), 110: (3, -5), 125: (3, -5)}),
    questpro=('resources/rendermodels/oculus_quest_pro_controller_', {95: (6, -2), 110: (6, -2), 125: (7, -3)}),
    rifts=('resources/rendermodels/oculus_rifts_controller_', {95: (4, -6), 110: (3, -6), 125: (2, -5)}),
    rift=('resources/rendermodels/oculus_cv1_controller_', {95: (6, -5), 110: (6, -6), 125: (6, -7)}),
    index=('drivers/indexcontroller/resources/rendermodels/valve_controller_knu_1_0_', {80: (1, 0), 95: (1, -2), 125: (1, -10), 155: (1, -22), 185: (1, -31)}),
    vive=('resources/rendermodels/vr_controller_vive_1_5', {50: (0, -8), 80: (0, -12), 110: (0, -12), 140: (0, -13), 165: (0, -14)}),
    pico4=('drivers/vrlink/resources/rendermodels/pico_4_controller_', {95: (11, -6), 110: (10, -6), 125: (8, -7), 140: (6, -7)}),
    pico4ultra=('drivers/vrlink/resources/rendermodels/pico_4_ultra_controller_', {95: (15, -6), 110: (13, -7), 125: (10, -8), 145: (8, -8)}),
    focus3=('drivers/vrlink/resources/rendermodels/vive_focus3_controller_', {95: (1, -6), 125: (1, -7), 155: (1, -5)}))
SKIP = ('trackpad_touch', 'trackpad_scroll_wheel', 'trackpad_scroll_cut', 'scroll_wheel', 'status', 'led')


def read(folder, name):
    with open(f'{folder}/{name}.json', encoding='utf-8-sig') as f:
        return json.load(f)['components']


def obj(path):
    V, F = [], []
    for l in open(path):
        t = l.split()
        if t[:1] == ['v']:
            V.append(Vector([float(a) * 1000 for a in t[1:4]]))
        elif t[:1] == ['f']:
            F.append([int(a.split('/')[0]) - 1 for a in t[1:]])
    return V, F


out = {}
for name, (path, grip) in MODELS.items():
    both = {}
    for side in ('left', 'right'):
        folder = f'{VR}/{path}' + ('' if name == 'vive' else side)
        comps = read(folder, os.path.basename(folder))
        parts = {}
        for k, c in comps.items():
            if not c.get('filename') or k in SKIP:
                continue
            V, F = obj(f'{folder}/{c["filename"]}')
            if not V:
                continue
            if k == 'body':
                body = (V, F); continue
            lo = [min(v[i] for v in V) for i in range(3)]; hi = [max(v[i] for v in V) for i in range(3)]
            parts[k] = dict(at=[round((a + b) / 2, 2) for a, b in zip(lo, hi)], size=[round(b - a, 1) for a, b in zip(lo, hi)],
                            motion={a: b for a, b in c.get('motion', {}).items() if not a.startswith(('controller_', 'simulate'))})
        both[side] = parts
        both['model_' + side] = os.path.basename(folder)
    V, F = body
    tree = BVHTree.FromPolygons(V, F)
    slices = []
    for z, (x, y) in grip.items():
        p = Vector((x, y, z)); d = []
        for a in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            h = tree.ray_cast(p, Vector((*a, 0)))
            d.append(h[3] if h[0] else 0)
        slices.append([z] + [round(v, 1) for v in (x + (d[1] - d[0]) / 2, y + (d[3] - d[2]) / 2, (d[0] + d[1]) / 2, (d[2] + d[3]) / 2)])
    both['grip'] = slices
    both['end'] = round(max(v.z for v in V), 1)
    # The face the buttons are on: the surface around each of them.
    pts, nn = [], Vector()
    for k, c in both['right'].items():
        if c['motion'].get('type') not in ('translate', 'joystick') or k == 'squeeze' or c['size'][1] > 30:
            continue
        up = Vector((0, 0.9, -0.42)); r = max(c['size'][0], c['size'][2]) / 2 + 2.5
        u = up.orthogonal().normalized(); w = up.cross(u).normalized()
        import math
        for i in range(12):
            o = Vector(c['at']) + (u * math.cos(i * math.pi / 6) + w * math.sin(i * math.pi / 6)) * r
            h = tree.ray_cast(o + up * 12, -up)
            if h[0] and h[1].dot(up) > 0.8:
                pts.append(h[0]); nn += h[1]
    n = nn.normalized()
    both['plate'] = dict(normal=[round(a, 4) for a in n], height=round(sorted(p.dot(n) for p in pts)[len(pts) // 2], 2))
    out[name] = both
    print('[measure]', name, 'grip', slices, 'end', both['end'], 'plate', both['plate'], 'spread %.1f' % (max(p.dot(n) for p in pts) - min(p.dot(n) for p in pts)))
    P = Vector(n); R = (Vector((1, 0, 0)) - P * P.x).normalized(); D = R.cross(P)
    for k, c in both['right'].items():
        a = Vector(c['at']); print('    %-14s r %.1f d %.1f n %.1f  size %s' % (k, a.dot(R), a.dot(D), a.dot(P) - both['plate']['height'], c['size']))
with open(os.path.join(HERE, 'controllers.json'), 'w', newline='\n') as f:
    json.dump(out, f, indent=1)
