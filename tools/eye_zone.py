# Eyes, step 1 (Blender): projects the texture of the original Meshy model, along the eye normal (+X side),
# onto the low poly surface around the eye, and records which face is seen at each pixel.
# blender -b --factory-startup <finished.blend> -P eye_zone.py -- <meshy.glb> <colors.json> <output.npz> [size=512]
# Environment options:
#   EYE_CLASSES  palette classes of the eye (default dark,yellow)
#   EYE_YMAX     front part of the body where the eye is searched (default 0.25; 0.45 with tusks)
#   EYE_ZMIN     minimum relative height of the eye (default 0.645)
#   EYE_AT       JSON file from eye_side_view.py --pointer: eye centre picked by hand (most reliable)
#   EYE_N        "x,y,z": forced normal (head whose eye faces look too much forwards)
#   EYE_ZONE     size of the projected area, fraction of the model size (default 0.084; 0.115-0.12 for a whole eye)
import bpy, sys, json, os
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
glb, cols, out = a[0], json.load(open(a[1])), a[2]
W = int(a[3]) if len(a) > 3 else 512
PN = cols["palette"]
body = [o for o in bpy.data.objects if o.type == "MESH"][0]
bm_ = body.data
vs = [v.co.copy() for v in bm_.vertices]
L = max(max(v[i] for v in vs) - min(v[i] for v in vs) for i in range(3))
ymin, ymax = min(v.y for v in vs), max(v.y for v in vs)
zmin, zmax = min(v.z for v in vs), max(v.z for v in vs)
EZ = float(os.environ.get("EYE_ZMIN", "0.645"))
EYE_CLS = tuple(os.environ.get("EYE_CLASSES", "dark,yellow").split(","))
EYE_YMAX = float(os.environ.get("EYE_YMAX", "0.25"))
seed_area, cen, nrm = 0.0, Vector(), Vector()
for p, k in ([] if os.environ.get("EYE_AT") else zip(bm_.polygons, cols["faces"])):
    c = p.center
    if PN[k] in EYE_CLS and c.x > 0 and (c.y - ymin) / (ymax - ymin) < EYE_YMAX and (c.z - zmin) / (zmax - zmin) > EZ:
        seed_area += p.area
        cen += c * p.area
        nrm += p.normal * p.area
# EYE_AT: forced centre, normal = the one of the nearby faces
_at = os.environ.get("EYE_AT")
if _at:
    cen = Vector(json.load(open(_at))["at"])
    nrm = Vector()
    for p in bm_.polygons:
        dd = (p.center - cen).length
        if dd < L * 0.03:
            nrm += p.normal * p.area / (dd + L * 0.005)
    seed_area = 1.0
assert seed_area > 0, "no eye face found: check EYE_CLASSES / EYE_ZMIN / EYE_YMAX, or use EYE_AT"
cen /= seed_area
n = nrm.normalized()
if os.environ.get("EYE_N"):
    n = Vector([float(x) for x in os.environ["EYE_N"].split(",")]).normalized()
up = Vector((0, 0, 1))
U = up.cross(n).normalized()
if U.y > 0:
    U = -U                       # u towards the front (muzzle)
V = n.cross(U).normalized()
if V.z < 0:
    V = -V                       # v upwards
S = L * float(os.environ.get("EYE_ZONE", "0.084"))
print("EYE centre", [round(x, 4) for x in cen], "normal", [round(x, 3) for x in n], "zone", round(S, 4))
lbvh = BVHTree.FromPolygons([tuple(v) for v in vs], [tuple(p.vertices) for p in bm_.polygons])

before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=glb)
hi = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
co = np.concatenate([np.array([o.matrix_world @ v.co for v in o.data.vertices]) for o in hi])
co[:, 0] -= (co[:, 0].min() + co[:, 0].max()) / 2      # same re-centring as lowpoly_recolor.py
assert len(hi) == 1, "a single mesh is expected in the GLB"
me = hi[0].data
me.calc_loop_triangles()
nt = len(me.loop_triangles)
tv = np.empty(nt * 3, np.int32)
me.loop_triangles.foreach_get("vertices", tv)
tv = tv.reshape(-1, 3)
tl = np.empty(nt * 3, np.int32)
me.loop_triangles.foreach_get("loops", tl)
tl = tl.reshape(-1, 3)
uv = np.empty(len(me.uv_layers.active.data) * 2, np.float32)
me.uv_layers.active.data.foreach_get("uv", uv)
uv = uv.reshape(-1, 2)
img = [i for i in bpy.data.images if i.size[0] > 0][0]
TW, TH = img.size
pix = np.array(img.pixels[:], np.float32).reshape(TH, TW, 4)[:, :, :3]
bvh = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(t) for t in tv], all_triangles=True)


def sample(p):
    loc, _, idx, _ = bvh.find_nearest(p)
    A, B, C = (Vector(co[i]) for i in tv[idx])
    v0, v1, v2 = B - A, C - A, loc - A
    d00, d01, d11, d20, d21 = v0.dot(v0), v0.dot(v1), v1.dot(v1), v2.dot(v0), v2.dot(v1)
    den = d00 * d11 - d01 * d01 or 1e-12
    w1 = (d11 * d20 - d01 * d21) / den
    w2 = (d00 * d21 - d01 * d20) / den
    t = uv[tl[idx]]
    u, v = (1 - w1 - w2) * t[0] + w1 * t[1] + w2 * t[2]
    return pix[int(np.clip(v % 1 * TH, 0, TH - 1)), int(np.clip(u % 1 * TW, 0, TW - 1))]


res = np.zeros((W, W, 3), np.float32)
fid = np.full((W, W), -1, np.int32)
for y in range(W):
    for x in range(W):
        p = cen + U * ((x + 0.5) / W - 0.5) * S - V * ((y + 0.5) / W - 0.5) * S + n * L * 0.5
        loc, _, idx, _ = lbvh.ray_cast(p, -n)
        if loc is None:
            continue
        fid[y, x] = idx
        res[y, x] = sample(loc)
fcol = np.array([cols["faces"]], np.int32)[0]
np.savez(out, meshy=res, fid=fid, fcol=fcol, palette=np.array(PN), center=np.array(cen), n=np.array(n),
         U=np.array(U), V=np.array(V), S=S)
print("WRITTEN", out)
