# Video preview of an idle: renders each frame of the deformed vertices (frames.npz from rig_idle.py, linear skinning
# identical to Roblox) in Blender, one colour per facet, textured eyes, black outline.
# blender -b --factory-startup -P render_idle.py -- <pet_RIG.json> <frames.npz> <output_dir> [az el res step]
# Use ABSOLUTE paths (Blender resolves relative paths from its own folder).
import bpy, sys, os, json, math
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
pet = json.load(open(argv[0]))
fr = np.load(argv[1])
out = argv[2]
az = float(argv[3]) if len(argv) > 3 else 35.0
el = float(argv[4]) if len(argv) > 4 else 16.0
res = int(argv[5]) if len(argv) > 5 else 640
step = int(argv[6]) if len(argv) > 6 else 1
os.makedirs(out, exist_ok=True)
petdir = os.path.dirname(os.path.abspath(argv[0]))


def lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def r2b(V):
    V = np.asarray(V, float)
    return np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1)


scene = bpy.context.scene
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)

objs = {}
for name, m in pet["meshes"].items():
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in r2b(m["verts"])], [], m["faces"])
    me.update()
    mat = bpy.data.materials.new("M_" + name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.6
    if m.get("texture"):
        uvl = me.uv_layers.new(name="UV")
        for poly in me.polygons:
            for k, li in enumerate(poly.loop_indices):
                u, v = m["uvs"][poly.index][k]
                uvl.data[li].uv = (u, 1.0 - v)
        w, h = m["texSize"]
        raw = np.fromfile(os.path.join(petdir, m["texture"]), np.uint8).reshape(h, w, 4)[::-1].astype(np.float32) / 255.0
        img = bpy.data.images.new(name + "_tex", w, h, alpha=True)
        img.pixels.foreach_set(raw.ravel())
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.3
        for p in me.polygons:
            p.use_smooth = True
    else:
        col = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
        for poly in me.polygons:
            c = m["colors"][poly.index]
            for li in poly.loop_indices:
                col.data[li].color = (lin(c[0]), lin(c[1]), lin(c[2]), 1.0)
        attr = nt.nodes.new("ShaderNodeVertexColor")
        attr.layer_name = "Col"
        nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
    me.materials.append(mat)
    black = bpy.data.materials.new("Outline_" + name)
    black.use_nodes = True
    black.use_backface_culling = True
    b2 = black.node_tree.nodes["Principled BSDF"]
    b2.inputs["Base Color"].default_value = (0, 0, 0, 1)
    b2.inputs["Roughness"].default_value = 1.0
    me.materials.append(black)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    if not m.get("texture"):
        sol = ob.modifiers.new("Outline", "SOLIDIFY")
        sol.thickness = 0.03
        sol.offset = 1.0
        sol.use_flip_normals = True
        sol.material_offset = 1
    objs[name] = ob

V0 = r2b(pet["meshes"]["Body"]["verts"])
lo, hi = V0.min(0), V0.max(0)
ctr = Vector(((lo + hi) / 2).tolist())
rad = float(np.linalg.norm(hi - lo)) / 2

bpy.ops.mesh.primitive_plane_add(size=300, location=(0, 0, float(lo[2])))
gmat = bpy.data.materials.new("Ground")
gmat.use_nodes = True
gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (lin(70), lin(120), lin(80), 1)
gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
bpy.context.object.data.materials.append(gmat)

world = bpy.data.worlds.new("Sky")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (lin(175), lin(210), lin(245), 1)
bg.inputs["Strength"].default_value = 1.0
sd = bpy.data.lights.new("Sun", "SUN")
sd.energy = 3.2
sd.angle = math.radians(6)
sun = bpy.data.objects.new("Sun", sd)
scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(45), math.radians(8), math.radians(150))
scene.render.engine = "BLENDER_EEVEE"
try:
    scene.eevee.taa_render_samples = 16
except Exception:
    pass
scene.view_settings.view_transform = "Standard"
scene.render.resolution_x = scene.render.resolution_y = res
scene.render.image_settings.file_format = "PNG"
cam_d = bpy.data.cameras.new("Cam")
cam_d.angle = math.radians(28)
cam = bpy.data.objects.new("Cam", cam_d)
scene.collection.objects.link(cam)
scene.camera = cam
d = rad / math.sin(cam_d.angle / 2) * 0.8
a, e = math.radians(az), math.radians(el)
cam.location = ctr + Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))) * d
cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()

n = fr["Body"].shape[0]
for k in range(0, n - 1, step):          # the last frame = the first one (loop)
    for name, ob in objs.items():
        if name in fr.files:
            ob.data.vertices.foreach_set("co", r2b(fr[name][k]).astype(np.float32).ravel())
            ob.data.update()
    scene.render.filepath = os.path.join(out, "f%04d.png" % (k // step))
    bpy.ops.render.render(write_still=True)
print("frames", (n - 1) // step, "->", out)
