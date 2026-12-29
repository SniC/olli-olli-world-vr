"""Builds the room, bakes its light masks and exports it for Unity; also saves ollivr_room.blend and seat renders.

blender -b --factory-startup -P blender/bake.py -- [--size 4096] [--views ahead,left,...] [--no-export]

The masks (one RGBA image over the room's second UV set; the mod turns them into flat, hard-edged tones):
  R  key light: the sun as if the shack had no walls or roof, so every object casts a crisp cartoon shadow
  G  sunlight that really comes in through the hatch
  B  ambient occlusion
  A  how much of the TV screen a point sees (the mod multiplies it by the screen's live colour)
"""
import json
import math
import os
import sys
import time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy
import numpy as np
from mathutils import Vector
import room
from toonkit import T, box, Kit, write_mesh

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def opt(name, default):
    return argv[argv.index(name) + 1] if name in argv else default


SIZE = int(opt('--size', 4096))
VIEWS = dict(ahead=(0, -6), left=(75, -8), right=(-75, -8), behind=(180, -10), down=(30, -48), wide=(0, -8),
             backleft=(135, -10), backright=(-135, -10), window=(-90, 0))
which = [v for v in opt('--views', ','.join(VIEWS)).split(',') if v]
OUT = os.path.join(HERE, 'out')
EYE = (0, 0, 1.42)
# Tones (multiply the flat colour); the same numbers are in unity/Assets/Shaders/ToonRoom.shader.
SHADE, BASE, LIT = (0.56, 0.40, 0.55), (0.86, 0.79, 0.84), (1.08, 1.03, 0.94)
LIT_SURFACES = ('shell', 'awning', 'room')


def log(*a):
    print('[bake]', *a, flush=True)


def setup():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    K, slots = room.build()
    obs = K.build('room', EYE)
    p = bpy.context.preferences.addons['cycles'].preferences
    p.compute_device_type = 'OPTIX'; p.get_devices()
    for d in p.devices:
        d.use = d.type == 'OPTIX'
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'GPU'
    sc.cycles.use_denoising = False
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    for n in w.node_tree.nodes:
        if n.type == 'BACKGROUND':
            n.inputs[0].default_value = (0, 0, 0, 1)
    return sc, K, slots, obs


def unwrap(objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.data.uv_layers.new(name='Light'); o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action='SELECT')
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=5.0 / SIZE, shape_method='AABB')
    bpy.ops.object.mode_set(mode='OBJECT')
    # Texels per metre, for the log.
    me = objs[-1].data; uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers['Light'].data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2); a3 = a2 = 0
    for p in me.polygons:
        q = uv[p.loop_start:p.loop_start + p.loop_total]
        a2 += abs(np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])) / 2; a3 += p.area
    log(f'lightmap: {math.sqrt(a3 / (a2 * SIZE * SIZE)) * 1000:.1f} mm per texel')


def bake(sc, objs, name, normal=None, samples=16, btype='DIFFUSE'):
    """One mask as a float array [size, size]."""
    t = time.time()
    img = bpy.data.images.new(name, SIZE, SIZE, float_buffer=True, alpha=False); img.colorspace_settings.name = 'Non-Color'
    m = bpy.data.materials.new('bake_' + name); m.use_nodes = True
    N = m.node_tree.nodes; N.clear(); L = m.node_tree.links.new
    o = N.new('ShaderNodeOutputMaterial'); d = N.new('ShaderNodeBsdfDiffuse'); d.inputs[0].default_value = (1, 1, 1, 1)
    L(d.outputs[0], o.inputs[0])
    if normal is not None:       # the cosine between the surface and a direction, as emission
        ge = N.new('ShaderNodeNewGeometry'); dt = N.new('ShaderNodeVectorMath'); dt.operation = 'DOT_PRODUCT'; e = N.new('ShaderNodeEmission')
        L(ge.outputs['Normal'], dt.inputs[0]); dt.inputs[1].default_value = normal
        L(dt.outputs['Value'], e.inputs[1]); L(e.outputs[0], o.inputs[0])
    ti = N.new('ShaderNodeTexImage'); ti.image = img; N.active = ti; ti.select = True
    old = {ob: list(ob.data.materials) for ob in objs}
    for ob in objs:
        ob.data.materials.clear(); ob.data.materials.append(m)
    sc.cycles.samples = samples
    bpy.ops.object.select_all(action='DESELECT')
    for i, ob in enumerate(objs):
        for x in objs:
            x.select_set(x is ob)
        bpy.context.view_layer.objects.active = ob
        kw = dict(pass_filter={'DIRECT'}) if btype == 'DIFFUSE' else {}
        bpy.ops.object.bake(type=btype, margin=3, margin_type='EXTEND', use_clear=i == 0, **kw)
    a = np.empty(SIZE * SIZE * 4, np.float32); img.pixels.foreach_get(a)
    for ob in objs:
        ob.data.materials.clear()
        for x in old[ob]:
            ob.data.materials.append(x)
    a = a.reshape(SIZE, SIZE, 4)[:, :, 0].copy()
    bpy.data.images.remove(img)
    log(f'{name}: {time.time() - t:.1f} s, max {a.max():.3f}, mean {a.mean():.3f}')
    return a


def blur(a, k=1):
    for _ in range(k):
        for ax in (0, 1):
            a = (np.roll(a, 1, ax) + 2 * a + np.roll(a, -1, ax)) / 4
    return a


def masks(sc, objs, obs):
    for g, ob in obs.items():
        if g not in LIT_SURFACES and g != 'backing':
            ob.hide_render = True
    sun = bpy.data.lights.new('Sun', 'SUN'); sun.energy = math.pi; sun.angle = 0.001
    so = bpy.data.objects.new('Sun', sun); sc.collection.objects.link(so)
    so.rotation_euler = room.SUN.to_track_quat('-Z', 'Y').to_euler()
    for ob in objs:
        ob.cycles.shadow_terminator_geometry_offset = 0.1
    to_sun = -room.SUN
    obs['awning'].visible_shadow = False
    obs['shell'].visible_shadow = obs['backing'].visible_shadow = False
    ndl = bake(sc, objs, 'ndl', to_sun, 1, 'EMIT')
    key = bake(sc, objs, 'key', None, 32)
    obs['shell'].visible_shadow = obs['backing'].visible_shadow = True
    lit = bake(sc, objs, 'sun', None, 32)
    # Light divided by its angle on the surface leaves only what is cast in shadow; the angle is live in the shader.
    vis = lambda a: blur(np.clip(np.where(ndl > 0.03, a / np.maximum(ndl, 0.03), 0), 0, 1))
    so.hide_render = True
    sc.world.light_settings.distance = 0.45
    ao = bake(sc, objs, 'ao', None, 256, 'AO')
    # The TV as a white emitter: irradiance / pi is the share of the view the screen fills.
    c, hw, hh = room.TV['c'], room.TV['hw'], room.TV['hh']
    me = bpy.data.meshes.new('tvlight')
    me.from_pydata([(c[0] - hw, c[1], c[2] - hh), (c[0] + hw, c[1], c[2] - hh), (c[0] + hw, c[1], c[2] + hh), (c[0] - hw, c[1], c[2] + hh)], [], [(0, 1, 2, 3)])
    tv = bpy.data.objects.new('tvlight', me); sc.collection.objects.link(tv)
    m = bpy.data.materials.new('tvlight'); m.use_nodes = True
    N = m.node_tree.nodes; N.clear(); L = m.node_tree.links.new
    o = N.new('ShaderNodeOutputMaterial'); e = N.new('ShaderNodeEmission'); ge = N.new('ShaderNodeNewGeometry'); mx = N.new('ShaderNodeMath')
    mx.operation = 'SUBTRACT'; mx.inputs[0].default_value = 1.0      # front face only
    L(ge.outputs['Backfacing'], mx.inputs[1]); L(mx.outputs[0], e.inputs[1]); L(e.outputs[0], o.inputs[0])
    me.materials.append(m)
    tvm = bake(sc, objs, 'tv', None, 512)
    bpy.data.objects.remove(tv)
    for g, ob in obs.items():
        ob.hide_render = False
    # The TV's share is small away from it: stored as a square root.
    im = np.stack([vis(key), vis(lit), blur(np.clip(ao, 0, 1)), np.sqrt(blur(np.clip(tvm, 0, 1), 2))], axis=-1)
    return im, so


def save_png(im, path, name):
    img = bpy.data.images.new(name, SIZE, SIZE, alpha=True, float_buffer=False); img.colorspace_settings.name = 'Non-Color'
    img.alpha_mode = 'CHANNEL_PACKED'
    img.pixels.foreach_set(im.astype(np.float32).ravel()); img.update()
    img.filepath_raw = path; img.file_format = 'PNG'; img.save()
    return img


def toon(mask):
    """The mod's toon shading, rebuilt from the baked masks (for the .blend and the renders)."""
    m = bpy.data.materials.new('Toon'); m.use_nodes = True
    N = m.node_tree.nodes; N.clear(); L = m.node_tree.links.new

    def math_(op, a, b=None):
        n = N.new('ShaderNodeMath'); n.operation = op
        for i, x in enumerate((a, b)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = x
            else:
                L(x, n.inputs[i])
        return n.outputs[0]

    def mixc(f, a, b, blend='MIX'):
        n = N.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = blend
        for s, x in ((n.inputs[0], f), (n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(x, tuple):
                s.default_value = (*x, 1)
            elif isinstance(x, (int, float)):
                s.default_value = x
            else:
                L(x, s)
        return n.outputs[2]
    uv = N.new('ShaderNodeUVMap'); uv.uv_map = 'Light'
    ti = N.new('ShaderNodeTexImage'); ti.image = mask; L(uv.outputs[0], ti.inputs[0])
    sp = N.new('ShaderNodeSeparateColor'); L(ti.outputs[0], sp.inputs[0])
    ge = N.new('ShaderNodeNewGeometry')
    dt = N.new('ShaderNodeVectorMath'); dt.operation = 'DOT_PRODUCT'; L(ge.outputs['Normal'], dt.inputs[0]); dt.inputs[1].default_value = -room.SUN
    form = math_('GREATER_THAN', dt.outputs['Value'], 0.12)
    key = math_('MULTIPLY', math_('GREATER_THAN', sp.outputs[0], 0.5), form)
    sun = math_('MULTIPLY', math_('GREATER_THAN', sp.outputs[1], 0.5), form)
    col = N.new('ShaderNodeVertexColor'); col.layer_name = 'Col'
    tone = mixc(sun, mixc(key, SHADE, BASE), LIT)
    ao = math_('ADD', math_('MULTIPLY', sp.outputs[2], 0.35), 0.65)
    c = mixc(1.0, mixc(1.0, col.outputs[0], tone, 'MULTIPLY'), ao, 'MULTIPLY')
    em = N.new('ShaderNodeEmission'); o = N.new('ShaderNodeOutputMaterial'); L(c, em.inputs[0]); L(em.outputs[0], o.inputs[0])
    return m


def flat(name, cull=False):
    m = bpy.data.materials.new(name); m.use_nodes = True; m.use_backface_culling = cull
    N = m.node_tree.nodes; N.clear(); L = m.node_tree.links.new
    c = N.new('ShaderNodeVertexColor'); c.layer_name = 'Col'
    e = N.new('ShaderNodeEmission'); o = N.new('ShaderNodeOutputMaterial'); L(c.outputs[0], e.inputs[0]); L(e.outputs[0], o.inputs[0])
    return m


def render(sc, obs, mask):
    tm, fm, im = toon(mask), flat('Flat'), flat('Ink', True)
    for g, ob in obs.items():
        ob.data.materials.clear()
        ob.data.materials.append(im if g.endswith('_ink') else tm if g in LIT_SURFACES else fm)
    # A stand-in TV with a picture (the mod draws the real one live).
    c, hw, hh = room.TV['c'], room.TV['hw'], room.TV['hh']
    k = Kit(); k.add(box(2 * hw + 0.12, 0.07, 2 * hh + 0.12), room.C['dark'], T(c[0], c[1] + 0.045, c[2] - hh - 0.06))
    k.add(box(0.5, 0.06, 0.12), room.C['dark'], T(c[0], c[1] + 0.09, 0.52))
    for g, ob in k.build('tv', EYE).items():
        ob.data.materials.append(im if g.endswith('_ink') else fm)
    me = bpy.data.meshes.new('screen')
    me.from_pydata([(c[0] - hw, c[1], c[2] - hh), (c[0] + hw, c[1], c[2] - hh), (c[0] + hw, c[1], c[2] + hh), (c[0] - hw, c[1], c[2] + hh)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, u in enumerate(((0, 0), (0.5, 0), (0.5, 1), (0, 1))):
        uv.data[i].uv = u
    ob = bpy.data.objects.new('screen', me); sc.collection.objects.link(ob)
    m = bpy.data.materials.new('screen'); m.use_nodes = True
    N = m.node_tree.nodes; N.clear(); o = N.new('ShaderNodeOutputMaterial'); e = N.new('ShaderNodeEmission'); m.node_tree.links.new(e.outputs[0], o.inputs[0])
    ti = N.new('ShaderNodeTexImage'); ti.image = bpy.data.images.load(os.path.join(os.path.dirname(HERE), 'docs', 'side-by-side.jpg')); m.node_tree.links.new(ti.outputs[0], e.inputs[0])
    me.materials.append(m)
    for e in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            sc.render.engine = e; break
        except TypeError:
            pass
    sc.eevee.taa_render_samples = 32
    sc.view_settings.view_transform = 'Standard'
    sc.render.resolution_x, sc.render.resolution_y = 1600, 1000
    cam = bpy.data.cameras.new('Seat'); cam.clip_start = 0.03; cam.clip_end = 400
    co = bpy.data.objects.new('Seat', cam); sc.collection.objects.link(co); sc.camera = co
    co.location = EYE
    for v in which:
        yaw, pitch = VIEWS[v]
        co.rotation_euler = (math.radians(90 + pitch), 0, math.radians(yaw))
        cam.angle = math.radians(115 if v == 'wide' else 90)
        sc.render.filepath = os.path.join(HERE, 'renders', v + '.png')
        bpy.ops.render.render(write_still=True)
    co.rotation_euler = (math.radians(84), 0, 0); cam.angle = math.radians(90)


def export(obs, slots):
    """Unity space: x right, y up, z forward. Binary meshes: int nv; pos3 nrm3 uv2 col3 as floats; int ni; indices.
    Ink meshes hold the centre line in pos and the offset direction in nrm."""
    os.makedirs(OUT, exist_ok=True)
    parts = []
    for g, ob in obs.items():
        ink = g.endswith('_ink')
        nv, nt = write_mesh(ob, os.path.join(OUT, g + '.bytes'), ink)
        parts.append(dict(file=g, kind='ink' if ink else 'lit' if g in LIT_SURFACES else 'flat'))
        log(f'{g}: {nv} vertices, {nt} triangles')
    s = -room.SUN
    info = dict(frontZ=room.YF, sun=[s.x, s.z, s.y], shade=SHADE, base=BASE, lit=LIT, parts=parts, slots=[])
    for x in slots:
        info['slots'].append(x)
    with open(os.path.join(OUT, 'room.json'), 'w') as f:
        json.dump(info, f, indent=1)


t0 = time.time()
sc, K, slots, obs = setup()
objs = [obs[g] for g in LIT_SURFACES]
unwrap(objs)
log(f'built and unwrapped in {time.time() - t0:.1f} s')
im, so = masks(sc, objs, obs)
os.makedirs(OUT, exist_ok=True)
mask = save_png(im, os.path.join(OUT, 'masks.png'), 'masks')
if '--no-export' not in argv:
    export(obs, room.export_slots(slots) if hasattr(room, 'export_slots') else [])
render(sc, obs, mask)
mask.pack()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'ollivr_room.blend'))
log(f'DONE in {time.time() - t0:.0f} s')
