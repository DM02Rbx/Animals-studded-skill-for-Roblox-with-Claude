# Renders a GLB (Meshy or other) from the angles of a sheet: front, left, right, back, 3/4 front, top.
# blender -b --factory-startup -P render_glb_views.py -- <file.glb> <output_dir> <prefix> [yaw_correction_deg] [workbench|eevee]
# Writes <prefix>_<view>.png (transparent background) and prints the triangle count and the size.
import bpy, sys, math, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
glb, out, pre = argv[0], argv[1], argv[2]
yaw = float(argv[3]) if len(argv) > 3 else 0.0
mode = argv[4] if len(argv) > 4 else "workbench"   # "eevee" = lighting close to the sheets (sun + ambient)
os.makedirs(out, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
tris = 0
for o in objs:
    o.data.calc_loop_triangles()
    tris += len(o.data.loop_triangles)
# common root: everything is rotated / centred together
root = bpy.data.objects.new("ROOT", None)
bpy.context.scene.collection.objects.link(root)
for o in bpy.context.scene.objects:
    if o.parent is None and o is not root:
        o.parent = root
root.rotation_euler = (0, 0, math.radians(yaw))
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
size = mx - mn
center = (mn + mx) / 2
print("TRIANGLES", tris, "SIZE", tuple(round(v, 3) for v in size))

sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"
sc.display.shading.color_type = "TEXTURE" if bpy.data.images else "VERTEX"
sc.display.shading.show_cavity = False
sc.display.shading.show_object_outline = False
sc.render.film_transparent = True
sc.render.resolution_x = sc.render.resolution_y = 900
sc.view_settings.view_transform = "Standard"

cam_data = bpy.data.cameras.new("cam")
cam_data.type = "ORTHO"
cam = bpy.data.objects.new("cam", cam_data)
sc.collection.objects.link(cam)
sc.camera = cam
R = max(size) * 1.15
cam_data.ortho_scale = R
if mode == "eevee":
    sc.render.engine = "BLENDER_EEVEE"
    w = bpy.data.worlds.new("W")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    sc.world = w
    sun_d = bpy.data.lights.new("sun", "SUN")
    sun_d.energy = 3.2
    sun_d.angle = math.radians(8)
    sun = bpy.data.objects.new("sun", sun_d)
    sc.collection.objects.link(sun)
    sun.parent = cam
    sun.rotation_euler = (math.radians(-35), math.radians(-30), 0)   # top-left, relative to the camera
    # vertex colours of the GLB: plugged into the base colour
    for m in bpy.data.materials:
        if m.use_nodes:
            b = m.node_tree.nodes.get("Principled BSDF")
            if b and not b.inputs["Base Color"].is_linked and not bpy.data.images:
                ca = m.node_tree.nodes.new("ShaderNodeVertexColor")
                m.node_tree.links.new(ca.outputs["Color"], b.inputs["Base Color"])
            if b:
                b.inputs["Roughness"].default_value = 0.85
                if "Specular IOR Level" in b.inputs:
                    b.inputs["Specular IOR Level"].default_value = 0.2
# Blender: -Y = front of the GLB (glTF +Z); the head of a Meshy model points to -Y
views = {"front": (0, 0), "left": (90, 0), "right": (-90, 0), "back": (180, 0),
         "front34": (40, 12), "top": (0, 89)}
for name, (az, el) in views.items():
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    cam.location = center + d * (max(size) * 4)
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    if name == "front34":
        cam_data.type = "PERSP"
        cam_data.lens = 60
        cam.location = center + d * (max(size) * 2.6)
    else:
        cam_data.type = "ORTHO"
    sc.render.filepath = os.path.join(out, f"{pre}_{name}.png")
    bpy.ops.render.render(write_still=True)
print("DONE")
