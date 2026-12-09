# Close-up of an area with the mesh drawn as a wireframe (to locate faces):
# blender -b --factory-startup <model.blend> -P render_wire.py -- <output.png> cx cy cz nx ny nz scale [px]
# CULL=1: back-facing faces invisible, like in Roblox (use it to judge a hollow, an ear...).
import bpy, sys, math, os
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
out = a[0]
c = Vector([float(x) for x in a[1:4]])
n = Vector([float(x) for x in a[4:7]]).normalized()
s = float(a[7])
px = int(a[8]) if len(a) > 8 else 1000
sc = bpy.context.scene
src = [o for o in sc.objects if o.type == "MESH"]
for o in src:
    w = o.copy()
    w.data = o.data.copy()
    sc.collection.objects.link(w)
    m = w.modifiers.new("w", "WIREFRAME")
    m.thickness = s * 0.004
    m.use_replace = True
    m.use_even_offset = True
    mat = bpy.data.materials.new("black")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
    w.data.materials.clear()
    w.data.materials.append(mat)
if os.environ.get("CULL") == "1":     # like Roblox: back-facing faces invisible
    for mt in bpy.data.materials:
        mt.use_backface_culling = True
sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x = sc.render.resolution_y = px
sc.view_settings.view_transform = "Standard"
wd = bpy.data.worlds.new("W")
wd.use_nodes = True
wd.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
wd.node_tree.nodes["Background"].inputs[1].default_value = 0.8
sc.world = wd
cd = bpy.data.cameras.new("c")
cd.type = "ORTHO"
cd.ortho_scale = s
cam = bpy.data.objects.new("c", cd)
sc.collection.objects.link(cam)
sc.camera = cam
cam.location = c + n * 2
cam.rotation_euler = (-n).to_track_quat("-Z", "Y").to_euler()
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.energy = 2.0
sun = bpy.data.objects.new("sun", sun_d)
sc.collection.objects.link(sun)
sun.parent = cam
sun.rotation_euler = (math.radians(-25), math.radians(-20), 0)
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print("DONE", out)
