# Eyes, step 3 (Blender): takes the faces chosen by eye_shapes.py (+X side) and their mirror twins out of the body,
# turns them into the "Eyes" object with UVs = projection of the eye area (same texture for both eyes,
# mirrored), and writes the UV triangles + colour of each face (background of the GIMP drawing).
# blender -b --factory-startup <finished.blend> -P eye_split.py -- <colors.json> <eye_shapes.json> <output_dir> <name>
# Run it twice: the 1st run writes <name>_eyes_tris.json for eye_gimp.py, the 2nd run (same command, after
# eye_gimp.py) links the texture <name>_eyes.png to the Eyes piece.
# Environment options:
#   PIECE      name of the textured piece ("Eyes" by default, "Mouth" for a mouth / teeth)
#   EYE_ASYM   tolerance for a model that was NOT symmetrised: closest face to the reflection, if close enough;
#              EYE_ASYM=uv: -X side chosen from the texture (face whose vertex or centre falls inside the mirrored
#              almond), for an asymmetric model whose face was re-aligned with head_symmetry.py
import bpy, bmesh, sys, os, json
from mathutils import Vector
from mathutils.kdtree import KDTree

a = sys.argv[sys.argv.index("--") + 1:]
cols, fo, out, name = json.load(open(a[0])), json.load(open(a[1])), a[2], a[3]
PN = cols["palette"]
c0, U, V, S = Vector(fo["center"]), Vector(fo["U"]), Vector(fo["V"]), fo["S"]
PIECE = os.environ.get("PIECE", "Eyes")
body = max((o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith(("Eyes", "Mouth"))), key=lambda o: len(o.data.polygons))
bm = bmesh.new()
bm.from_mesh(body.data)
bm.faces.ensure_lookup_table()
lay = bm.faces.layers.int.new("col")
for f, k in zip(bm.faces, cols["faces"]):
    f[lay] = k
kd = KDTree(len(bm.faces))
for f in bm.faces:
    kd.insert(f.calc_center_median(), f.index)
kd.balance()
sel = set()
for i in fo["faces"]:
    sel.add(i)
    c = bm.faces[i].calc_center_median()
    _, j, d = kd.find(Vector((-c.x, c.y, c.z)))
    if os.environ.get("EYE_ASYM") == "uv":
        continue
    if d >= 1e-6:
        assert os.environ.get("EYE_ASYM"), "model not symmetric? (EYE_ASYM=<tolerance> if intended)"
        if d > float(os.environ["EYE_ASYM"]):
            continue
    sel.add(j)
print("EYE FACES", len(sel))


def uvof(co):
    p = Vector((abs(co.x), co.y, co.z)) - c0
    return (0.5 + p.dot(U) / S, 0.5 + p.dot(V) / S)      # v upwards (Blender); image: 1 - v


if os.environ.get("EYE_ASYM") == "uv":
    sel = {i for i in sel if bm.faces[i].calc_center_median().x > 0}
    am = [tuple(q) for q in fo["shapes"]["almond"]]

    def inside(x, y):
        r = False
        for k in range(len(am)):
            (x1, y1), (x2, y2) = am[k], am[k - 1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                r = not r
        return r
    cm = Vector((-c0.x, c0.y, c0.z))
    for f in bm.faces:
        c = f.calc_center_median()
        if c.x >= 0 or (c - cm).length > S * 0.6:
            continue
        pts = [uvof(v.co) for v in f.verts] + [uvof(c)]
        if any(inside(u, 1 - v) for u, v in pts):
            sel.add(f.index)
    print("EYE FACES (uv)", len(sel))


# Eyes object
ebm = bmesh.new()
ul = ebm.loops.layers.uv.new("UVMap")
vmap = {}
tris = []
for i in sorted(sel):
    f = bm.faces[i]
    vs = []
    for v in f.verts:
        if v.index not in vmap:
            vmap[v.index] = ebm.verts.new(v.co)
        vs.append(vmap[v.index])
    nf = ebm.faces.new(vs)
    for l in nf.loops:
        l[ul].uv = uvof(l.vert.co)
    if f.calc_center_median().x > 0:
        tris.append({"uv": [[u, 1 - v] for u, v in (uvof(v.co) for v in f.verts)], "c": PN[f[lay]]})
em = bpy.data.meshes.new(PIECE)
ebm.to_mesh(em)
ebm.free()
for p in em.polygons:
    p.use_smooth = False
eo = bpy.data.objects.new(PIECE, em)
bpy.context.scene.collection.objects.link(eo)
mat = bpy.data.materials.new(PIECE + "_mat")
mat.use_nodes = True
tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
png = os.path.join(out, name + "_" + PIECE.lower() + ".png")
if os.path.exists(png):
    tex.image = bpy.data.images.load(png)
bsdf = mat.node_tree.nodes.get("Principled BSDF")
mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.5
em.materials.append(mat)
# body without these faces
bmesh.ops.delete(bm, geom=[bm.faces[i] for i in sel], context="FACES_ONLY")
keep = [f[lay] for f in bm.faces]
bm.to_mesh(body.data)
bm.free()
body.name = name
json.dump({"faces": keep, "palette": PN}, open(os.path.join(out, name + "_colors.json"), "w"))
json.dump({"tris": tris}, open(os.path.join(out, name + "_" + PIECE.lower() + "_tris.json"), "w"))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"))
print("WRITTEN", name, "body", len(keep), PIECE.lower(), len(em.polygons))
