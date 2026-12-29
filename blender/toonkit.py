"""Cartoon modelling kit for the OlliVR room: flat-coloured pieces with ink lines, in the look of OlliOlli World.

Coordinates: x right, y forward (towards the TV), z up, metres, floor at z = 0, the seated viewer at x = y = 0.
Every piece is a (verts, faces) pair added to a Kit with a colour. The Kit collects:
  * surfaces: flat or smooth faces with a per-corner colour
  * ink: line geometry stored as centre line + offset direction, so its width can be set per view
      - thin prisms along sharp edges and along drawn strokes (cracks, seams, grain ticks)
      - a flipped shell around smooth shapes (silhouette line)
"""
import math
import random
import numpy as np
import bpy
from mathutils import Matrix, Vector, Euler

INK = (0.16, 0.05, 0.10)


def srgb(h):
    """'#rrggbb' -> linear rgb."""
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def mul(c, k):
    return tuple(min(1.0, x * k) for x in c)


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def T(x=0, y=0, z=0, rx=0, ry=0, rz=0, s=1.0):
    """Translate * rotate (degrees, xyz) * scale."""
    S = Matrix.Diagonal((s, s, s, 1)) if not isinstance(s, (tuple, list)) else Matrix.Diagonal((*s, 1))
    return Matrix.Translation((x, y, z)) @ Euler([math.radians(a) for a in (rx, ry, rz)]).to_matrix().to_4x4() @ S


def line_colour(c):
    """Ink for a surface: a dark tone of its own hue, always darker than its shadow."""
    k = mix(mul(c, 0.16), INK, 0.45)
    return tuple(min(a, 0.3 * b + 0.004) for a, b in zip(k, c)) if max(c) < 0.25 else k


def smooth_path(P, R, n=5):
    """Catmull-Rom through points and radii."""
    P = [Vector(p) for p in P]
    Q, S = [], []
    for i in range(len(P) - 1):
        a, b, c, d = P[max(0, i - 1)], P[i], P[i + 1], P[min(len(P) - 1, i + 2)]
        for k in range(n):
            t = k / n
            Q.append(0.5 * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
            S.append(R[i] + (R[i + 1] - R[i]) * t)
    return Q + [P[-1]], S + [R[-1]]


class Kit:
    def __init__(self, seed=1):
        self.rng = random.Random(seed)
        self.groups = {}
        self.group = 'room'

    def g(self):
        return self.groups.setdefault(self.group, dict(v=[], f=[], c=[], s=[], iv=[], io=[], ifc=[], ic=[]))

    def r(self, a, b=None):
        return self.rng.uniform(-a, a) if b is None else self.rng.uniform(a, b)

    # ---- adding -----------------------------------------------------------------------------------------

    def add(self, VF, col, M=None, smooth=False, line='auto', ink=None, angle=32, colf=None, back=True):
        """line: 'edge' (sharp edges), 'hull' (silhouette shell), 'both', None; auto = hull if smooth else edge."""
        V, F = VF
        skip = 0
        if not back:      # an extruded piece against a wall: drop its hidden underside (first face) and that side's lines
            skip = len(F[0]); F = F[1:]
        if M is not None:
            V = [M @ Vector(v) for v in V]
        else:
            V = [Vector(v) for v in V]
        flip = M is not None and M.determinant() < 0
        if flip:
            F = [tuple(reversed(f)) for f in F]
        g = self.g()
        o = len(g['v'])
        g['v'] += [tuple(v) for v in V]
        for i, f in enumerate(F):
            g['f'].append(tuple(j + o for j in f))
            g['c'].append(colf(i, f) if colf else col)
            g['s'].append(smooth)
        if line == 'auto':
            line = 'hull' if smooth else 'edge'
        ink = ink or line_colour(col)
        if line in ('edge', 'both'):
            self._edges(V, F, ink, angle, skip)
        if line in ('hull', 'both'):
            self._hull(V, F, ink)
        return V

    @staticmethod
    def _fn(V, f):
        n = Vector((0, 0, 0))
        for i in range(len(f)):
            a, b = V[f[i]], V[f[(i + 1) % len(f)]]
            n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
        return n.normalized() if n.length > 1e-12 else Vector((0, 0, 1))

    def _edges(self, V, F, ink, angle, skip=0):
        ed = {}
        N = [self._fn(V, f) for f in F]
        for fi, f in enumerate(F):
            for i in range(len(f)):
                a, b = f[i], f[(i + 1) % len(f)]
                ed.setdefault((min(a, b), max(a, b)), []).append(fi)
        ca = math.cos(math.radians(angle))
        for (a, b), fs in ed.items():
            if a < skip and b < skip:
                continue
            if len(fs) == 2 and N[fs[0]].dot(N[fs[1]]) > ca:
                continue
            self._prism(V[a], V[b], ink)

    def _prism(self, a, b, ink, w0=1.0, w1=1.0):
        d = b - a
        if d.length < 1e-5:
            return
        d = d.normalized()
        u = d.orthogonal().normalized()
        w = d.cross(u)
        g = self.g()
        o = len(g['iv'])
        for p, ext, ww in ((a, -0.5, w0), (b, 0.5, w1)):
            for k in range(4):
                an = k * math.pi / 2
                g['iv'].append(tuple(p))
                g['io'].append(tuple((u * math.cos(an) + w * math.sin(an)) * ww + d * ext * ww))
        for k in range(4):
            l = (k + 1) % 4
            g['ifc'].append((o + k, o + l, o + 4 + l, o + 4 + k)); g['ic'].append(ink)
        g['ifc'].append((o + 3, o + 2, o + 1, o)); g['ic'].append(ink)
        g['ifc'].append((o + 4, o + 5, o + 6, o + 7)); g['ic'].append(ink)

    def _hull(self, V, F, ink):
        n = [Vector((0, 0, 0)) for _ in V]
        for f in F:
            fn = self._fn(V, f)
            for i in f:
                n[i] += fn
        g = self.g()
        o = len(g['iv'])
        for v, k in zip(V, n):
            g['iv'].append(tuple(v))
            g['io'].append(tuple(k.normalized() * 1.5))
        for f in F:
            g['ifc'].append(tuple(i + o for i in reversed(f))); g['ic'].append(ink)

    def stroke(self, pts, ink=INK, M=None, w=0.8, taper=True):
        """An ink stroke through points (thinner towards its ends)."""
        P = [(M @ Vector(p)) if M is not None else Vector(p) for p in pts]
        n = len(P) - 1
        for i in range(n):
            def ww(t):
                return w * (0.35 + 0.65 * math.sin(math.pi * min(1, max(0, t)))) if taper else w
            self._prism(P[i], P[i + 1], ink, ww(i / n), ww((i + 1) / n))

    def ring(self, r, M, ink=INK, w=0.8, n=16, ry=None):
        ry = ry or r
        P = [(r * math.cos(a), ry * math.sin(a), 0) for a in [2 * math.pi * i / n for i in range(n + 1)]]
        self.stroke(P, ink, M, w, taper=False)

    # ---- Blender objects ----------------------------------------------------------------------------------

    def build(self, name, eye=(0, 0, 1.42), k=0.0011, wmin=0.0012, wmax=0.006):
        """One surface and one ink object per group; ink width follows the distance to 'eye' as in the mod."""
        out = {}
        for gname, g in self.groups.items():
            if g['v']:
                me = bpy.data.meshes.new(f'{name}_{gname}')
                me.from_pydata(g['v'], [], g['f'])
                ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
                cols = np.empty((len(me.loops), 4), np.float32); cols[:, 3] = 1
                li = 0
                for f, c in zip(g['f'], g['c']):
                    cols[li:li + len(f), :3] = c; li += len(f)
                ca.data.foreach_set('color', cols.ravel())
                me.polygons.foreach_set('use_smooth', np.array(g['s'], bool))
                ob = bpy.data.objects.new(me.name, me)
                bpy.context.scene.collection.objects.link(ob)
                out[gname] = ob
            if g['iv']:
                iv = np.array(g['iv'], np.float32); io = np.array(g['io'], np.float32)
                d = np.linalg.norm(iv - np.array(eye), axis=1)
                w = np.clip(d * k, wmin, wmax)[:, None]
                if gname == 'outside':
                    w = (d * k * 0.8)[:, None]
                me = bpy.data.meshes.new(f'{name}_{gname}_ink')
                me.from_pydata((iv + io * w).tolist(), [], g['ifc'])
                ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'CORNER')
                cols = np.empty((len(me.loops), 4), np.float32); cols[:, 3] = 1
                li = 0
                for f, c in zip(g['ifc'], g['ic']):
                    cols[li:li + len(f), :3] = c; li += len(f)
                ca.data.foreach_set('color', cols.ravel())
                # What the mod needs to set the width itself: centre line and offset direction.
                for nm, arr in (('centre', iv), ('offset', io)):
                    at = me.attributes.new(nm, 'FLOAT_VECTOR', 'POINT'); at.data.foreach_set('vector', arr.ravel())
                ob = bpy.data.objects.new(me.name, me)
                bpy.context.scene.collection.objects.link(ob)
                out[gname + '_ink'] = ob
        return out


# ---- shapes (verts, faces) -----------------------------------------------------------------------------------

def box(sx, sy, sz, jit=0.0, rng=None, taper=1.0):
    """Box centred in x and y, standing on z = 0; taper scales the top; jit moves the corners a little."""
    V = []
    for z, k in ((0, 1), (sz, taper)):
        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            j = (lambda: rng.uniform(-jit, jit)) if jit and rng else (lambda: 0)
            V.append((x * sx / 2 * k + j(), y * sy / 2 * k + j(), z + j()))
    return V, [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def extrude(poly, h):
    """A flat outline (counter-clockwise xy points) raised from z = 0 to z = h."""
    a = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1]))
    if a < 0:
        poly = poly[::-1]
    n = len(poly)
    V = [(x, y, 0) for x, y in poly] + [(x, y, h) for x, y in poly]
    F = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    F += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return V, F


def plank(L, W, H, rng, wonk=0.012, split=0.12):
    """Hand-cut plank: length along x, centred, on z = 0, with skewed ends and now and then a split end."""
    j = lambda a=wonk: rng.uniform(-a, a)
    sk0, sk1 = j(W * 0.18), j(W * 0.18)
    P = [(-L / 2 + sk0, -W / 2 + j()), (L / 2 + sk1, -W / 2 + j())]
    if rng.random() < split:
        t = rng.uniform(-0.2, 0.2) * W
        P += [(L / 2 + 0.004, t - 0.012), (L / 2 - rng.uniform(0.08, 0.22), t), (L / 2 + 0.004, t + 0.016)]
    P += [(L / 2 - sk1, W / 2 + j()), (-L / 2 - sk0, W / 2 + j())]
    if rng.random() < split:
        t = rng.uniform(-0.2, 0.2) * W
        P += [(-L / 2, t + 0.014), (-L / 2 + rng.uniform(0.08, 0.2), t), (-L / 2, t - 0.012)]
    return extrude(P, H)


def rounded(P, k=2):
    """Corner cutting: turns an outline into a smooth one."""
    for _ in range(k):
        Q = []
        for a, b in zip(P, P[1:] + P[:1]):
            Q += [(a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25), (a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75)]
        P = Q
    return P


def lathe(prof, n=24, caps=True):
    """Profile [(r, z)...] turned about z."""
    V, F = [], []
    for r, z in prof:
        V += [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for i in range(n)]
    for k in range(len(prof) - 1):
        for i in range(n):
            a, b = k * n + i, k * n + (i + 1) % n
            F.append((a, b, b + n, a + n))
    if caps:
        F.append(tuple(range(n - 1, -1, -1)))
        F.append(tuple(range((len(prof) - 1) * n, len(prof) * n)))
    return V, F


def tube(path, r, n=8, closed=False):
    """A tube along points; r is a number or one radius per point."""
    P = [Vector(p) for p in path]
    m = len(P)
    R = r if isinstance(r, (list, tuple)) else [r] * m
    V, F = [], []
    up = None
    for i, p in enumerate(P):
        a = P[(i - 1) % m] if closed else P[max(0, i - 1)]
        b = P[(i + 1) % m] if closed else P[min(m - 1, i + 1)]
        d = (b - a).normalized()
        if up is None:
            up = d.orthogonal().normalized()
        up = (up - d * up.dot(d)).normalized()
        w = d.cross(up)
        V += [tuple(p + (up * math.cos(2 * math.pi * k / n) + w * math.sin(2 * math.pi * k / n)) * R[i]) for k in range(n)]
    for i in range(m if closed else m - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            c = ((i + 1) % m) * n
            F.append((a, b, c + (k + 1) % n, c + k))
    if not closed:
        F.append(tuple(range(n - 1, -1, -1))); F.append(tuple(range((m - 1) * n, m * n)))
    return V, F


def blob(rx, ry, rz, e=2.0, nu=24, nv=14, bump=0.0, seed=0, freq=2.0):
    """Super-ellipsoid (e = 2 round, larger = boxier: cushions), optionally lumpy."""
    from mathutils import noise
    V, F = [], []

    def sp(c, p):
        return math.copysign(abs(c) ** p, c)
    p = 2.0 / e
    for j in range(1, nv):
        ph = -math.pi / 2 + math.pi * j / nv
        for i in range(nu):
            th = 2 * math.pi * i / nu
            d = Vector((sp(math.cos(ph), p) * sp(math.cos(th), p), sp(math.cos(ph), p) * sp(math.sin(th), p), sp(math.sin(ph), p)))
            k = 1 + (bump * noise.noise(d * freq + Vector((seed * 7.1, seed * 3.3, 0))) if bump else 0)
            V.append((d.x * rx * k, d.y * ry * k, d.z * rz * k))
    V += [(0, 0, -rz), (0, 0, rz)]
    s, t = len(V) - 2, len(V) - 1
    for j in range(nv - 2):
        for i in range(nu):
            a, b = j * nu + i, j * nu + (i + 1) % nu
            F.append((a, b, b + nu, a + nu))
    for i in range(nu):
        F.append((s, (i + 1) % nu, i)); o = (nv - 2) * nu
        F.append((t, o + i, o + (i + 1) % nu))
    return V, F


def wobble(rx, ry, n, amp, rng, k=5):
    """A closed wavy outline (splats, clouds seen flat)."""
    ph = [rng.uniform(0, 6.28) for _ in range(k)]
    am = [rng.uniform(0.4, 1) for _ in range(k)]
    P = []
    for i in range(n):
        a = 2 * math.pi * i / n
        s = 1 + amp * sum(am[j] * math.sin((j + 2) * a + ph[j]) for j in range(k)) / k
        P.append((rx * s * math.cos(a), ry * s * math.sin(a)))
    return P


def letters(text_outlines, h):
    """Filled 2D outlines with holes ([[outer, hole, ...], ...]) extruded to depth h, through a Blender curve."""
    cu = bpy.data.curves.new('tmp', 'CURVE'); cu.dimensions = '2D'; cu.fill_mode = 'BOTH'; cu.extrude = h / 2
    for loops in text_outlines:
        for P in loops:
            s = cu.splines.new('POLY'); s.points.add(len(P) - 1)
            for q, p in zip(s.points, P):
                q.co = (p[0], p[1], 0, 1)
            s.use_cyclic_u = True
    ob = bpy.data.objects.new('tmp', cu)
    bpy.context.scene.collection.objects.link(ob)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    V = [tuple(v.co) for v in bm.verts]; F = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free(); bpy.data.objects.remove(ob); bpy.data.curves.remove(cu); bpy.data.meshes.remove(me)
    return V, F


def write_mesh(ob, path, ink):
    """Unity space: x right, y up, z forward. Binary: int nv; pos3 nrm3 uv2 col3 as floats; int ni; indices.
    Ink meshes hold the centre line in pos and the offset direction in nrm. Returns (vertices, triangles)."""
    me = ob.data; me.calc_loop_triangles()
    nl = len(me.loops)
    li = np.empty(nl, np.int32); me.loops.foreach_get('vertex_index', li)
    if ink:
        P = np.empty(len(me.vertices) * 3, np.float32); me.attributes['centre'].data.foreach_get('vector', P)
        Q = np.empty(len(me.vertices) * 3, np.float32); me.attributes['offset'].data.foreach_get('vector', Q)
        P = P.reshape(-1, 3)[li]; Nn = Q.reshape(-1, 3)[li]
    else:
        P = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', P); P = P.reshape(-1, 3)[li]
        Nn = np.empty(nl * 3, np.float32); me.corner_normals.foreach_get('vector', Nn); Nn = Nn.reshape(-1, 3)
    U = np.zeros((nl, 2), np.float32)
    if 'Light' in me.uv_layers:
        u = np.empty(nl * 2, np.float32); me.uv_layers['Light'].data.foreach_get('uv', u); U = u.reshape(-1, 2)
    Cc = np.empty(nl * 4, np.float32); me.color_attributes['Col'].data.foreach_get('color', Cc); Cc = Cc.reshape(-1, 4)[:, :3]
    A = np.concatenate([P[:, [0, 2, 1]], Nn[:, [0, 2, 1]], U, Cc], axis=1).astype(np.float32)
    tri = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get('loops', tri)
    tri = tri.reshape(-1, 3)[:, ::-1].ravel()      # the axis swap mirrors: turn the triangles round
    # Weld identical corners.
    key = np.round(A, 5) + 0.0
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    A = A[first]; tri = inv.ravel()[tri].astype(np.int32)
    with open(path, 'wb') as f:
        f.write(np.int32(len(A)).tobytes()); f.write(A.tobytes()); f.write(np.int32(len(tri)).tobytes()); f.write(tri.tobytes())
    return len(A), len(tri) // 3
