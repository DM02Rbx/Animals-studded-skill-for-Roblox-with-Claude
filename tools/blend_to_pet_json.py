# Exports a finished low poly model (lowpoly_finish.py + eye pieces) to the pet JSON format read by
# roblox/import_pet.luau: Roblox frame (Y up, head towards -Z), feet at Y = 0, centred on X / Z,
# scaled to the requested height; a single "Root" bone (static model, rig_idle.py adds a real skeleton).
#  - main object -> mesh "Body": one colour per facet read from the "Col" attribute;
#  - "Eyes" / "Mouth" objects (if any) -> smooth textured meshes: UVs + texture (PNG converted to raw RGBA for Studio).
# blender -b --factory-startup <file.blend> -P blend_to_pet_json.py -- <output.json> <height_studs> [name]
import bpy, sys, json, os
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
out, height = argv[0], float(argv[1])
pname = argv[2] if len(argv) > 2 else os.path.splitext(os.path.basename(out))[0]
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
eyes = [o for o in objs if o.name.startswith(("Eyes", "Mouth"))]      # smooth textured pieces
body = [o for o in objs if o not in eyes][0]


def to_r(p):
    # Blender (head towards -Y, Z up) -> Roblox (head towards -Z, Y up): (x, y, z) -> (-x, z, y), a rotation
    return Vector((-p.x, p.z, p.y))


allp = [to_r(o.matrix_world @ v.co) for o in objs for v in o.data.vertices]
mn = Vector((min(p.x for p in allp), min(p.y for p in allp), min(p.z for p in allp)))
mx = Vector((max(p.x for p in allp), max(p.y for p in allp), max(p.z for p in allp)))
s = height / (mx.y - mn.y)
c = Vector(((mn.x + mx.x) / 2, mn.y, (mn.z + mx.z) / 2))
size = (mx - mn) * s


def lin2srgb(x):
    x = max(0.0, min(1.0, x))
    return 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055


def export(o, textured):
    me = o.data
    V = [(to_r(o.matrix_world @ v.co) - c) * s for v in me.vertices]
    col = me.color_attributes.get("Col")
    uvl = me.uv_layers.active.data if (textured and me.uv_layers) else None
    faces, normals, colors, uvs = [], [], [], []
    for poly in me.polygons:
        li = list(poly.loop_indices)
        for i in range(1, len(li) - 1):
            tri = [li[0], li[i], li[i + 1]]
            vi = [me.loops[l].vertex_index for l in tri]
            a, b, cc = (V[j] for j in vi)
            n = (b - a).cross(cc - a)
            n = n.normalized() if n.length > 1e-12 else Vector((0, 1, 0))
            faces.append(vi)
            normals.append([n.x, n.y, n.z])
            if col is not None and not textured:
                cv = col.data[li[0]].color
                colors.append([round(lin2srgb(cv[k]) * 255) for k in range(3)])
            else:
                colors.append([255, 255, 255])
            if uvl is not None:
                uvs.append([[uvl[l].uv[0], 1 - uvl[l].uv[1]] for l in tri])   # Roblox: v goes down
    m = {"verts": [[v.x, v.y, v.z] for v in V], "faces": faces, "normals": normals, "colors": colors,
         "weights": [[[0, 1.0]] for _ in V], "smooth": textured}
    if uvl is not None:
        m["uvs"] = uvs
    return m


meshes = {"Body": export(body, False)}
for o in eyes:
    m = export(o, True)
    img = None
    for slot in o.material_slots:
        if slot.material and slot.material.use_nodes:
            for nd in slot.material.node_tree.nodes:
                if nd.type == "TEX_IMAGE" and nd.image:
                    img = nd.image
    if img is not None:
        w, h = img.size
        px = np.array(img.pixels[:], np.float32).reshape(h, w, 4)[::-1]          # top of the image first
        raw = (np.clip(px, 0, 1) * 255 + 0.5).astype(np.uint8)
        tname = pname + "_" + o.name.split(".")[0] + ".rgba"
        raw.tofile(os.path.join(os.path.dirname(out), tname))
        m["texture"] = tname
        m["texSize"] = [w, h]
    meshes[o.name.split(".")[0]] = m
data = {"name": pname, "scale": s, "bones": [{"name": "Root", "parent": None, "pos": [0.0, size.y / 2, 0.0]}],
        "meshes": meshes, "tris": sum(len(m["faces"]) for m in meshes.values())}
json.dump(data, open(out, "w"))
print("EXPORT", out, {k: len(m["faces"]) for k, m in meshes.items()}, "size", [round(x, 2) for x in size],
      "textures", [m.get("texture") for m in meshes.values()])
