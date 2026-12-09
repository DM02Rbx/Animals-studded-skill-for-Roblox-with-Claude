# Renders a low poly .blend (corner colours "Col"): overall views + close-ups, lighting close to the sheets.
# blender -b --factory-startup <file.blend> -P render_zoom.py -- <output_dir> <prefix> [view=az,el,cx,cy,cz,scale ...]
# Without a view given: front, left, right, back, top, 3/4 front + head close-ups (front, 3/4 left, 3/4 right, top).
# Model frame: head towards -Y, Z up. az = 0 -> camera in front of the head; 90 -> +X side (animal's left).
import bpy, sys, math, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
out, pre = argv[0], argv[1]
os.makedirs(out, exist_ok=True)
sc = bpy.context.scene
objs = [o for o in sc.objects if o.type == "MESH"]
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
size, center = mx - mn, (mn + mx) / 2
L = max(size)
head = Vector((0, mn.y + 0.17 * size.y, mn.z + 0.72 * size.z))
views = {"front": (0, 0, center, 1.15), "left": (90, 0, center, 1.15), "right": (-90, 0, center, 1.15),
         "back": (180, 0, center, 1.15), "top": (0, 89, center, 1.15), "front34": (40, 12, center, 1.15),
         "head_front": (0, 5, head, 0.5), "head_l": (50, 15, head, 0.5), "head_r": (-50, 15, head, 0.5),
         "head_top": (0, 60, head, 0.55), "mane_back": (160, 35, head, 0.6)}
if len(argv) > 2:
    views = {}
    for a in argv[2:]:
        n, v = a.split("=")
        az, el, cx, cy, cz, s = (float(x) for x in v.split(","))
        views[n] = (az, el, Vector((cx, cy, cz)), s)

sc.render.engine = "BLENDER_EEVEE"
sc.render.film_transparent = True
sc.render.resolution_x = sc.render.resolution_y = 900
sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("W")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.55
sc.world = w
cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam = bpy.data.objects.new("cam", cam_data)
sc.collection.objects.link(cam)
sc.camera = cam
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.energy = 3.2
sun_d.angle = math.radians(8)
sun = bpy.data.objects.new("sun", sun_d)
sc.collection.objects.link(sun)
sun.parent = cam
sun.rotation_euler = (math.radians(-35), math.radians(-30), 0)
for m in bpy.data.materials:
    if m.use_nodes:
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Roughness"].default_value = 0.85
            if "Specular IOR Level" in b.inputs:
                b.inputs["Specular IOR Level"].default_value = 0.2
if os.environ.get("CULL") == "1":     # like Roblox: back-facing faces are invisible
    for mt in bpy.data.materials:
        mt.use_backface_culling = True
for name, (az, el, tgt, s) in views.items():
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    cam.location = tgt + d * (L * 4)
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam_data.ortho_scale = L * s
    sc.render.filepath = os.path.join(out, f"{pre}_{name}.png")
    bpy.ops.render.render(write_still=True)
print("DONE", list(views))
