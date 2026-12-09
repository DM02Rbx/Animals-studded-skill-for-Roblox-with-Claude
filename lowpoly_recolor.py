# Turns a Meshy model (textured GLB, very dense) into a real, "clean" recoloured low poly:
#  1. reduction (Decimate Collapse, symmetric left / right) down to ~N triangles, flat facets;
#  2. each facet gets ONE palette colour: several points of the facet are projected onto the original
#     model, the texture colour is read there, mapped to the closest palette colour (Lab space),
#     then a majority vote decides;
#  3. output: .blend, .glb (vertex colours, no texture), report.
# blender -b --factory-startup -P lowpoly_recolor.py -- <in.glb> <output_dir> <name> <triangles> <palette.json>
#          [keep_factor=1] [border_weight=0.2]
# palette.json (sRGB colours 0-255): { "orange": [227,143,55], ... } or, per entry:
#   {"rgb": [r,g,b],                       colour put on the model (the one from the sheet)
#    "src": [[r,g,b], ...],                colours as they appear in the Meshy texture (otherwise rgb)
#    "zone": {"front": 0.2, "top": 0.6},   colour allowed only inside this zone (fractions of the bounding box;
#                                          front = measured from the head, -Y; top = above this height)
#    "rule": {"gr_min": .72, "bg_max": .62, "r_min": 160},  class set by a rule (G/R, B/G, R) instead of
#                                          the closest colour (pale yellow iris, too close to orange)
#    "protected": true}                    small classes (eyes, claws) never overwritten by the cleanup
# keep_factor: weight of the "keep" group (colour borders) in the reduction; 0 = ignore it.
#   0 for big flat colour areas, 1 to keep thin stripes / patterns.
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
src, out, name, target = argv[0], argv[1], argv[2], int(argv[3])
palette = json.load(open(argv[4], encoding="utf-8"))
os.makedirs(out, exist_ok=True)
PN = list(palette.keys())
ENT = [palette[k] if isinstance(palette[k], dict) else {"rgb": palette[k]} for k in PN]
PC = np.array([e["rgb"] for e in ENT], float)
ZONES = {i: e["zone"] for i, e in enumerate(ENT) if "zone" in e}
RULES = {i: e["rule"] for i, e in enumerate(ENT) if "rule" in e}
KEEP_FACTOR = float(argv[5]) if len(argv) > 5 else 1.0   # influence of the "keep" group on the reduction
BORDER_W = float(argv[6]) if len(argv) > 6 else 0.2      # weight of the vertices on a colour border


def srgb_to_lab(c):
    c = np.asarray(c, float) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


PL = srgb_to_lab(PC)
C_OWN, C_LAB = [], []
for i, e in enumerate(ENT):
    if i in RULES:
        continue
    for c in e.get("src", [e["rgb"]]):
        C_OWN.append(i)
        C_LAB.append(srgb_to_lab(np.array(c, float)))
C_OWN, C_LAB = np.array(C_OWN), np.array(C_LAB)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for o in bpy.context.scene.objects:
    o.select_set(o in meshes)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1:
    bpy.ops.object.join()
hi = bpy.context.view_layer.objects.active
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# colour texture
img = None
for slot in hi.material_slots:
    m = slot.material
    if m and m.use_nodes:
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED" and n.inputs["Base Color"].is_linked:
                fn = n.inputs["Base Color"].links[0].from_node
                if fn.type == "TEX_IMAGE":
                    img = fn.image
assert img, "no colour texture"
W, H = img.size
pix = np.empty(W * H * 4, np.float32)
img.pixels.foreach_get(pix)
pix = pix.reshape(H, W, 4)[..., :3]
# linear pixels if the image is sRGB inside Blender: converted back to sRGB 0-255
if img.colorspace_settings.name.lower().startswith("srgb") and img.is_float:
    pix = np.where(pix <= 0.0031308, pix * 12.92, 1.055 * np.power(pix, 1 / 2.4) - 0.055)
pix = np.clip(pix * 255.0, 0, 255)

# centre X on 0 (symmetry)
me = hi.data
nv = len(me.vertices)
co = np.empty(nv * 3, np.float32)
me.vertices.foreach_get("co", co)
co = co.reshape(-1, 3)
cx = (co[:, 0].min() + co[:, 0].max()) / 2
co[:, 0] -= cx
me.vertices.foreach_set("co", co.ravel())
me.update()
size = co.max(0) - co.min(0)
BMIN, BMAX = co.min(0), co.max(0)


def classify(cols, pos):
    """sRGB colours (N,3) + positions (N,3) -> palette index (zones respected)"""
    cols = np.asarray(cols, float)
    pos = np.asarray(pos, float)
    lab = srgb_to_lab(cols)
    d = ((lab[:, None, :] - C_LAB[None, :, :]) ** 2).sum(-1)
    fy = (pos[:, 1] - BMIN[1]) / (BMAX[1] - BMIN[1])      # 0 = front (head towards -Y)
    fz = (pos[:, 2] - BMIN[2]) / (BMAX[2] - BMIN[2])

    def inzone(z):
        return (fy <= z.get("front", 1.0)) & (fz >= z.get("top", 0.0))
    for j, own in enumerate(C_OWN):
        if own in ZONES:
            d[~inzone(ZONES[own]), j] = 1e18
    cl = C_OWN[np.argmin(d, axis=1)]
    for i, r in RULES.items():
        R, G, B = cols[:, 0], cols[:, 1], np.maximum(cols[:, 2], 1)
        m = (R >= r.get("r_min", 0)) & (G >= R * r.get("gr_min", 0)) & (B <= G * r.get("bg_max", 9))
        if i in ZONES:
            m &= inzone(ZONES[i])
        cl[m] = i
    return cl

# dense model data, for sampling
me.calc_loop_triangles()
nt = len(me.loop_triangles)
tv = np.empty(nt * 3, np.int32)
me.loop_triangles.foreach_get("vertices", tv)
tv = tv.reshape(-1, 3)
tl = np.empty(nt * 3, np.int32)
me.loop_triangles.foreach_get("loops", tl)
tl = tl.reshape(-1, 3)
uvl = me.uv_layers.active.data
uv = np.empty(len(uvl) * 2, np.float32)
uvl.foreach_get("uv", uv)
uv = uv.reshape(-1, 2)
bvh = BVHTree.FromPolygons([tuple(v) for v in co], [tuple(t) for t in tv], all_triangles=True)
print("DENSE", nt, "triangles, texture", W, "x", H)


def sample(p):
    loc, nrm, idx, d = bvh.find_nearest(p)
    if idx is None:
        return None
    a, b, c = (Vector(co[i]) for i in tv[idx])
    v0, v1, v2 = b - a, c - a, loc - a
    d00, d01, d11 = v0.dot(v0), v0.dot(v1), v1.dot(v1)
    d20, d21 = v2.dot(v0), v2.dot(v1)
    den = d00 * d11 - d01 * d01 or 1e-12
    w1 = (d11 * d20 - d01 * d21) / den
    w2 = (d00 * d21 - d01 * d20) / den
    w0 = 1 - w1 - w2
    t = uv[tl[idx]]
    u, v = w0 * t[0] + w1 * t[1] + w2 * t[2]
    x = int(np.clip(u % 1.0 * W, 0, W - 1))
    y = int(np.clip(v % 1.0 * H, 0, H - 1))
    return pix[max(0, y - 1):y + 2, max(0, x - 1):x + 2].reshape(-1, 3).mean(0)


# low resolution copy
lo = hi.copy()
lo.data = hi.data.copy()
lo.name = name
bpy.context.scene.collection.objects.link(lo)
bm = bmesh.new()
bm.from_mesh(lo.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=float(max(size)) * 1e-5)
bm.to_mesh(lo.data)
bm.free()

# colour class of each vertex (texture read at its UV), then vertices on a colour border
# -> "keep" group: the reduction keeps them first (sharp borders, eyes preserved)
lm = lo.data
nlv = len(lm.vertices)
lv = np.empty(len(lm.loops), np.int32)
lm.loops.foreach_get("vertex_index", lv)
luv = np.empty(len(lm.loops) * 2, np.float32)
lm.uv_layers.active.data.foreach_get("uv", luv)
luv = luv.reshape(-1, 2)
vuv = np.zeros((nlv, 2), np.float32)
vuv[lv] = luv
px_ = np.clip((vuv[:, 0] % 1.0) * W, 0, W - 1).astype(int)
py_ = np.clip((vuv[:, 1] % 1.0) * H, 0, H - 1).astype(int)
vcol = pix[py_, px_]
vpos = np.empty(nlv * 3, np.float32)
lm.vertices.foreach_get("co", vpos)
vpos = vpos.reshape(-1, 3)
vcls = classify(vcol, vpos)
ev = np.empty(len(lm.edges) * 2, np.int32)
lm.edges.foreach_get("vertices", ev)
ev = ev.reshape(-1, 2)
diff = vcls[ev[:, 0]] != vcls[ev[:, 1]]
border = np.zeros(nlv, bool)
border[ev[diff, 0]] = True
border[ev[diff, 1]] = True
vg = lo.vertex_groups.new(name="keep")
idx_b = np.nonzero(border)[0].tolist()
# Decimate: weight 0 = locked vertex, 1 = free; colour borders get a low weight
# (reduced last) but never zero (otherwise they block the reduction)
vg.add(list(range(nlv)), 1.0, "REPLACE")
if idx_b:
    vg.add(idx_b, BORDER_W, "REPLACE")
print("VERTICES ON A COLOUR BORDER", len(idx_b), "of", nlv,
      {PN[i]: int((vcls == i).sum()) for i in range(len(PN))})
for o in bpy.context.scene.objects:
    o.select_set(False)
lo.select_set(True)
bpy.context.view_layer.objects.active = lo
lo.data.calc_loop_triangles()
cur = len(lo.data.loop_triangles)
dec = lo.modifiers.new("dec", "DECIMATE")
dec.decimate_type = "COLLAPSE"
dec.ratio = min(1.0, target / cur)
dec.use_symmetry = True
dec.symmetry_axis = "X"
dec.use_collapse_triangulate = True
if KEEP_FACTOR > 0:
    dec.vertex_group = "keep"
    dec.vertex_group_factor = KEEP_FACTOR
bpy.ops.object.modifier_apply(modifier="dec")
lo.data.calc_loop_triangles()
print("LOW", len(lo.data.loop_triangles), "triangles")

# one colour per facet
lme = lo.data
for p in lme.polygons:
    p.use_smooth = False
lco = [v.co.copy() for v in lme.vertices]
votes = []
W8 = [(1 / 3, 1 / 3, 1 / 3), (0.6, 0.2, 0.2), (0.2, 0.6, 0.2), (0.2, 0.2, 0.6),
      (0.45, 0.45, 0.1), (0.1, 0.45, 0.45), (0.45, 0.1, 0.45)]
face_col = []
counts = {k: 0 for k in PN}
for p in lme.polygons:
    vs = [lco[i] for i in p.vertices]
    if len(vs) != 3:
        cen = sum(vs, Vector()) / len(vs)
        pts = [cen] + [cen.lerp(v, 0.6) for v in vs]
    else:
        pts = [vs[0] * a + vs[1] * b + vs[2] * c for a, b, c in W8]
    sp = [(q, s) for q, s in ((q, sample(q)) for q in pts) if s is not None]
    if not sp:
        k = 0
    else:
        idx = classify([s for _, s in sp], [tuple(q) for q, _ in sp])
        k = int(np.bincount(idx, minlength=len(PN)).argmax())
    face_col.append(k)
    counts[PN[k]] += 1
# cleanup: an isolated triangle (2 of its 3 neighbours share another colour) takes their colour;
# "protected" classes (small details: claws, eyes) are never overwritten
PROT = {i for i, e in enumerate(ENT) if e.get("protected")}
edge_faces = {}
for p in lme.polygons:
    for ek in p.edge_keys:
        edge_faces.setdefault(ek, []).append(p.index)
nbrs = [[] for _ in lme.polygons]
for fl in edge_faces.values():
    for a in fl:
        nbrs[a].extend(b for b in fl if b != a)
changed_total = 0
for _ in range(3):
    changed = 0
    new = list(face_col)
    for f, k in enumerate(face_col):
        if k in PROT:
            continue
        nc = [face_col[n] for n in nbrs[f]]
        for c in set(nc):
            if c != k and nc.count(c) >= 2:
                new[f] = c
                changed += 1
                break
    face_col = new
    changed_total += changed
    if not changed:
        break
counts = {k: 0 for k in PN}
for k in face_col:
    counts[PN[k]] += 1
print("CLEANUP", changed_total, "triangles recoloured")
print("FACETS PER COLOUR", counts)

# colour attribute (corners), linear for Blender
lin = np.where(PC / 255 <= 0.04045, PC / 255 / 12.92, ((PC / 255 + 0.055) / 1.055) ** 2.4)
attr = lme.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
cdat = np.zeros((len(lme.loops), 4), np.float32)
for p, k in zip(lme.polygons, face_col):
    for li in p.loop_indices:
        cdat[li, :3] = lin[k]
        cdat[li, 3] = 1
attr.data.foreach_set("color", cdat.ravel())
lme.color_attributes.active_color = attr
while lme.uv_layers:
    lme.uv_layers.remove(lme.uv_layers[0])
lme.materials.clear()
mat = bpy.data.materials.new("PetVC")
mat.use_nodes = True
nt_ = mat.node_tree
bsdf = nt_.nodes.get("Principled BSDF")
ca = nt_.nodes.new("ShaderNodeVertexColor")
ca.layer_name = "Col"
nt_.links.new(ca.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.8
lme.materials.append(mat)
json.dump({"faces": face_col, "palette": PN}, open(os.path.join(out, name + "_colors.json"), "w"))

bpy.data.objects.remove(hi, do_unlink=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(out, name + ".glb"), use_selection=False,
                          export_vertex_color="ACTIVE", export_all_vertex_colors=False)
print("WRITTEN", name)
