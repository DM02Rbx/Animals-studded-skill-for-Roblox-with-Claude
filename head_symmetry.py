# Makes the face of a NON symmetrised model (lowpoly_finish "side=none", e.g. a werewolf with a shoulder pad on
# one side) symmetric, without touching the rest: inside a box around the head, each vertex of the -X side is moved
# onto the reflection of the +X surface (weight fading at the edge of the box: no crease), and each -X face takes
# the colour of the mirrored +X face. Topology and triangle count unchanged.
# blender -b --factory-startup <model.blend> -P head_symmetry.py -- <colors.json> <palette.json> <output_dir> <name>
#         <zmin,zmax_ramp> <ymax0,ymax1> <xmax0,xmax1>     (ramps: weight 1 -> 0 between the two values)
import bpy, bmesh, sys, os, json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
cols, pal = json.load(open(a[0])), json.load(open(a[1], encoding="utf-8"))
out, name = a[2], a[3]
Z0, Z1 = (float(x) for x in a[4].split(","))
Y0, Y1 = (float(x) for x in a[5].split(","))
X0, X1 = (float(x) for x in a[6].split(","))
os.makedirs(out, exist_ok=True)
PN = cols["palette"]
faces = list(cols["faces"])
ob = max((o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith(("Eyes", "Mouth"))), key=lambda o: len(o.data.polygons))
me = ob.data
assert len(me.polygons) == len(faces)


def ss(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def w(p):
    return ss(Z0, Z1, p.z) * (1 - ss(Y0, Y1, p.y)) * (1 - ss(X0, X1, abs(p.x)))


V0 = [v.co.copy() for v in me.vertices]
pos = [f.index for f in me.polygons if f.center.x > 0]
bvh = BVHTree.FromPolygons(V0, [tuple(me.polygons[i].vertices) for i in pos])
mir = lambda p: Vector((-p.x, p.y, p.z))
moved = []
for v in me.vertices:
    p = V0[v.index]
    k = w(p)
    if p.x < -0.002 and k > 0:
        q, _, _, _ = bvh.find_nearest(mir(p))
        t = mir(q)
        v.co = p + (t - p) * k
        moved.append((t - p).length * k)
print("VERTICES moved", len(moved), "mean %.4f max %.4f" % (np.mean(moved), np.max(moved)))
me.update()
# mirrored colours
PC = np.array([(pal[k]["rgb"] if isinstance(pal[k], dict) else pal[k]) for k in PN], float) / 255
lin = np.where(PC <= 0.04045, PC / 12.92, ((PC + 0.055) / 1.055) ** 2.4)
col = me.color_attributes["Col"]
n = 0
for f in me.polygons:
    c = f.center
    if c.x < -0.002 and w(c) > 0.5:
        _, _, j, _ = bvh.find_nearest(mir(c))
        src = pos[j]
        if faces[f.index] != faces[src]:
            n += 1
        faces[f.index] = faces[src]
        for li in f.loop_indices:
            col.data[li].color = (*lin[faces[src]], 1.0)
print("FACES recoloured", n)
json.dump({"faces": faces, "palette": PN}, open(os.path.join(out, name + "_colors.json"), "w"))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"))
print("WRITTEN", name)
