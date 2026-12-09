# Lists the faces seen from a given angle inside a small area (to find a face pointed at on a screenshot):
# rays from the camera, front-facing faces only (like Roblox), sorted from top to bottom on screen, with
# their colour. Used to fill touchups.json (recolor_faces.py).
# blender -b --factory-startup <model.blend> -P visible_faces.py -- <colors.json> az el cx,cy,cz half_width
#          [colours=brown,cream]
# Model frame: head towards -Y, Z up; az = 0 camera in front of the head, 90 = +X side; el = height (degrees).
# Output: "V face colour pixels x y" (x to the right of the screen, y up, in model units).
import bpy, json, sys, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
cols = json.load(open(a[0]))
PN = cols["palette"]
A, E = math.radians(float(a[1])), math.radians(float(a[2]))
c = Vector([float(x) for x in a[3].split(",")])
S = float(a[4])
keep = set(a[5].split(",")) if len(a) > 5 else set(PN)
ob = max((o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith(("Eyes", "Mouth"))), key=lambda o: len(o.data.polygons))
me = ob.data
bvh = BVHTree.FromPolygons([v.co for v in me.vertices], [p.vertices for p in me.polygons])
d = Vector((math.sin(A) * math.cos(E), -math.cos(A) * math.cos(E), math.sin(E)))
r = Vector((0, 0, 1)).cross(d).normalized()
u = d.cross(r).normalized()
seen = {}
N = 120
for i in range(N):
    for j in range(N):
        x, y = (i / (N - 1) * 2 - 1) * S, (j / (N - 1) * 2 - 1) * S
        hit = bvh.ray_cast(c + r * x + u * y + d * 2, -d)
        if hit[0] is not None and me.polygons[hit[2]].normal.dot(d) > 0:
            seen.setdefault(hit[2], []).append((x, y))
rows = []
for f, pts in seen.items():
    k = PN[cols["faces"][f]]
    if k in keep and len(pts) >= 3:
        rows.append((sum(p[1] for p in pts) / len(pts), f, k, len(pts), sum(p[0] for p in pts) / len(pts)))
for y, f, k, n, x in sorted(rows, reverse=True):
    print("V", f, k, n, round(x, 3), round(y, 3))
