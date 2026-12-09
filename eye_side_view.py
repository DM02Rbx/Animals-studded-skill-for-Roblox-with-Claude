# Eye picked by hand: orthographic side view (+X) of the head of the Meshy model.
#   blender -b --factory-startup -P eye_side_view.py -- <meshy.glb> <output.png> [YMAX=0.45] [ZMIN=0.35]
#   -> <output.png> + <output>.json (camera frame). Then, with the coordinates read on the image (pixels,
#   read on the FULL resolution 1024 px image, never on a thumbnail):
#   blender -b --factory-startup -P eye_side_view.py -- <meshy.glb> --pointer <output>.json <px> <py> <eye_at.json>
#   -> ray from +X: first point hit on the model (low poly frame: X re-centred) = eye centre (EYE_AT of eye_zone.py).
import bpy, sys, json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
a = sys.argv[sys.argv.index("--") + 1:]
glb = a[0]
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
bpy.ops.import_scene.gltf(filepath=glb)
o = [o for o in bpy.data.objects if o.type == "MESH"][0]
co = np.array([o.matrix_world @ v.co for v in o.data.vertices])
cx = (co[:, 0].min() + co[:, 0].max()) / 2
co[:, 0] -= cx
mn, mx = co.min(0), co.max(0)
W = 1024
def camera(YMAX, ZMIN):
    y0f, y1f = mn[1], mn[1] + (mx[1] - mn[1]) * YMAX
    z0f, z1f = mn[2] + (mx[2] - mn[2]) * ZMIN, mx[2]
    s = max(y1f - y0f, z1f - z0f) * 1.05
    cd = bpy.data.cameras.new("c"); cd.type = "ORTHO"; cd.ortho_scale = s
    c = bpy.data.objects.new("c", cd); bpy.context.scene.collection.objects.link(c)
    c.location = (mx[0] + 2, (y0f + y1f) / 2, (z0f + z1f) / 2)
    c.rotation_euler = (np.pi / 2, 0, np.pi / 2)   # looks towards -X, up = +Z
    sc = bpy.context.scene
    sc.camera = c
    sc.render.resolution_x = sc.render.resolution_y = W
    sc.render.resolution_percentage = 100
    bpy.context.view_layer.update()
    return sc, c


if a[1] == "--pointer":
    # (Blender's own projection: model vertices falling under the pixel, the closest to the camera)
    cam = json.load(open(a[2])); px, py, out = float(a[3]), float(a[4]), a[5]
    o.location.x -= cx
    sc, c = camera(cam["YMAX"], cam["ZMIN"])
    from bpy_extras.object_utils import world_to_camera_view
    best = None
    for v in co:
        if v[0] < 0:
            continue
        q = world_to_camera_view(sc, c, Vector(v))
        dx, dy = q.x * W - px, (1 - q.y) * W - py
        if dx * dx + dy * dy < 36 and (best is None or v[0] > best[0]):
            best = v
    print("POINT", [px, py], "->", best is not None and [round(float(x), 4) for x in best])
    if best is not None:
        json.dump({"at": [float(x) for x in best]}, open(out, "w"))
    sys.exit(0)
out = a[1]
YMAX = float(a[2]) if len(a) > 2 else 0.45
ZMIN = float(a[3]) if len(a) > 3 else 0.35
o.location.x -= cx
sc, c = camera(YMAX, ZMIN)
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "FLAT"; sc.display.shading.color_type = "TEXTURE"
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
json.dump({"YMAX": YMAX, "ZMIN": ZMIN}, open(out.rsplit(".", 1)[0] + ".json", "w"))
print("VIEW", out)
