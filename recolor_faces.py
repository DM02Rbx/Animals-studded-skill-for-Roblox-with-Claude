# Manual colour touch-up on a finished model (after lowpoly_finish / eyes), without redoing anything else:
# each entry recolours one face AND its mirror twin (symmetry kept). Geometry unchanged.
# blender -b --factory-startup <model.blend> -P recolor_faces.py -- <colors.json> <palette.json>
#          <touchups.json> <output_dir> <name>
# touchups.json: [ {"face": 3696, "c": "cream"}, {"p": [x, y, z], "c": "brown"}, ... ]
#   face = face index (found with visible_faces.py / render_wire.py), p = face closest to the point.
import bpy, sys, os, json
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index("--") + 1:]
cols, pal = json.load(open(a[0])), json.load(open(a[1], encoding="utf-8"))
ret = json.load(open(a[2], encoding="utf-8"))
out, name = a[3], a[4]
os.makedirs(out, exist_ok=True)
PN = cols["palette"]
faces = list(cols["faces"])
ob = max((o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith(("Eyes", "Mouth"))), key=lambda o: len(o.data.polygons))
me = ob.data
assert len(me.polygons) == len(faces), "colors.json does not match the model"
kd = KDTree(len(me.polygons))
for p in me.polygons:
    kd.insert(p.center, p.index)
kd.balance()
PC = np.array([(pal[k]["rgb"] if isinstance(pal[k], dict) else pal[k]) for k in PN], float) / 255
lin = np.where(PC <= 0.04045, PC / 12.92, ((PC + 0.055) / 1.055) ** 2.4)
col = me.color_attributes["Col"]
for r in ret:
    i = r["face"] if "face" in r else kd.find(Vector(r["p"]))[1]
    c = me.polygons[i].center
    co, j, dist = kd.find(Vector((-c.x, c.y, c.z)))
    k = PN.index(r["c"])
    for f in {i, j}:
        old = PN[faces[f]]
        faces[f] = k
        for li in me.polygons[f].loop_indices:
            col.data[li].color = (*lin[k], 1.0)
        print("TOUCH-UP face", f, old, "->", r["c"])
    if dist > 1e-5:
        print("  warning: approximate twin (distance %.5f)" % dist)
json.dump({"faces": faces, "palette": PN}, open(os.path.join(out, name + "_colors.json"), "w"))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"))
print("WRITTEN", name)
