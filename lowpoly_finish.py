# Finishing pass on a recoloured low poly model (output of lowpoly_recolor.py):
#  1. perfect symmetry: cut at X = 0, keep one half, mirror it, weld the seam;
#  2. colours: each "facet" (neighbouring triangles that are nearly coplanar) takes its majority colour
#     (small protected classes are kept), then isolated triangles are cleaned up;
#  3. manual touch-ups (touchups.json: list of {"p": [x, y, z], "c": "brown"} = closest face, and its
#     mirror twin);
#  4. eye piece (optional, legacy: eye_split.py does it better): the faces of the "eye" classes in the head area
#     become an "Eyes" object with projected UVs (one half only, mirrored); UV outline written for GIMP.
# blender -b --factory-startup <model.blend> -P lowpoly_finish.py -- <colors.json> <palette.json> <output_dir> <name>
#          [side=auto|+|-|none] [facet_angle=12] [touchups.json|-] [eyes=class1,class2|-]
# side=none: no cut and no mirror (deliberately asymmetric pet: shoulder pad on one side only...).
# Environment options: SNAP_X (default 0.012), TARGET_TRIS (triangle budget, 0 = none), CLEAN (1),
#   SPECK_MAX (2), SPECK2_MAX (4), SPECK2_AREA (0.0012), DEBUG_CHANGES=1 (changed faces painted magenta),
#   EYE_ZMIN (0.645), EYE_GROW.
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
cols = json.load(open(argv[0], encoding="utf-8"))
pal = json.load(open(argv[1], encoding="utf-8"))
out, name = argv[2], argv[3]
side = argv[4] if len(argv) > 4 else "auto"
FACET_DEG = float(argv[5]) if len(argv) > 5 else 12.0
touchups = json.load(open(argv[6], encoding="utf-8")) if len(argv) > 6 and argv[6] != "-" else []
eye_cls = argv[7].split(",") if len(argv) > 7 and argv[7] != "-" else []
os.makedirs(out, exist_ok=True)

PN = cols["palette"]
ENT = {k: (v if isinstance(v, dict) else {"rgb": v}) for k, v in pal.items()}
PROT = {i for i, k in enumerate(PN) if ENT[k].get("protected")}
PC = np.array([ENT[k]["rgb"] for k in PN], float)

obj = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
me = obj.data
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.transform(bm, matrix=obj.matrix_world, verts=bm.verts)
obj.matrix_world.identity()
lay = bm.faces.layers.int.new("col")
bm.faces.ensure_lookup_table()
for f, k in zip(bm.faces, cols["faces"]):
    f[lay] = k
size = max(max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts) for i in range(3))


def noise(faces):
    n = 0
    for f in faces:
        nb = [l.link_loop_radial_next.face for l in f.loops if l.link_loop_radial_next.face is not f]
        if sum(1 for g in nb if g[lay] != f[lay]) >= 2:
            n += 1
    return n


if side == "auto":
    plus = noise([f for f in bm.faces if f.calc_center_median().x > 0])
    minus = noise([f for f in bm.faces if f.calc_center_median().x < 0])
    side = "+" if plus <= minus else "-"
    print("NOISE half +X", plus, "half -X", minus, "-> keeping", side)
if side != "none":
    # vertices almost on the middle plane: snapped onto it (fewer triangles split in two by the cut)
    SNAP = float(os.environ.get("SNAP_X", "0.012"))
    for v in bm.verts:
        if abs(v.co.x) < size * SNAP:
            v.co.x = 0.0
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, dist=size * 1e-6, plane_co=(0, 0, 0), plane_no=(1, 0, 0),
                           clear_inner=(side == "+"), clear_outer=(side == "-"))
    for v in bm.verts:
        if abs(v.co.x) < size * 1e-5:
            v.co.x = 0.0
    # mirror
    dup = bmesh.ops.duplicate(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:])
    dv = [e for e in dup["geom"] if isinstance(e, bmesh.types.BMVert)]
    df = [e for e in dup["geom"] if isinstance(e, bmesh.types.BMFace)]
    for v in dv:
        v.co.x = -v.co.x
    bmesh.ops.reverse_faces(bm, faces=df)
    seam = [v for v in bm.verts if v.co.x == 0.0]
    bmesh.ops.remove_doubles(bm, verts=seam, dist=size * 1e-5)
bmesh.ops.triangulate(bm, faces=bm.faces[:])
# flattened triangles (zero area) left by the snapping: removed by merging coincident vertices
bmesh.ops.dissolve_degenerate(bm, dist=size * 1e-6, edges=bm.edges[:])
bmesh.ops.triangulate(bm, faces=bm.faces[:])
# triangle budget: light symmetric reduction (thin triangles along the seam go first)
TARGET = int(os.environ.get("TARGET_TRIS", "0"))
if TARGET and len(bm.faces) > TARGET:
    tm = bpy.data.meshes.new("tmp")
    bm.to_mesh(tm)
    to = bpy.data.objects.new("tmp", tm)
    bpy.context.scene.collection.objects.link(to)
    dm = to.modifiers.new("dec", "DECIMATE")
    dm.decimate_type = "COLLAPSE"
    dm.ratio = (TARGET - 2) / len(bm.faces)
    dm.use_symmetry = side != "none"
    dm.symmetry_axis = "X"
    dm.use_collapse_triangulate = True
    dg = bpy.context.evaluated_depsgraph_get()
    em_ = to.evaluated_get(dg).to_mesh()
    bm.free()
    bm = bmesh.new()
    bm.from_mesh(em_)
    lay = bm.faces.layers.int["col"]
    to.to_mesh_clear()
    bpy.data.objects.remove(to, do_unlink=True)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
bm.faces.ensure_lookup_table()
bm.verts.ensure_lookup_table()
print("SYMMETRY", len(bm.faces), "triangles,", sum(1 for v in bm.verts if v.co.x == 0.0), "vertices on the seam")

# facets: region growing around the average normal
faces = list(bm.faces)
area = np.array([f.calc_area() for f in faces])
nrm = np.array([tuple(f.normal) for f in faces])
cos_t = math.cos(math.radians(FACET_DEG))
facet = [-1] * len(faces)
fid = 0
for s in np.argsort(-area):
    if facet[s] >= 0:
        continue
    facet[s] = fid
    acc = nrm[s] * area[s]
    stack = [s]
    while stack:
        i = stack.pop()
        for l in faces[i].loops:
            g = l.link_loop_radial_next.face
            j = g.index
            if facet[j] >= 0:
                continue
            m = acc / (np.linalg.norm(acc) or 1)
            if nrm[j] @ m >= cos_t:
                facet[j] = fid
                acc = acc + nrm[j] * area[j]
                stack.append(j)
    fid += 1
groups = {}
for i, g in enumerate(facet):
    groups.setdefault(g, []).append(i)
changed = 0
orig_col = [f[lay] for f in faces]
CLEAN = os.environ.get("CLEAN", "1") == "1"
# inside each facet: a "speck" (1 or 2 triangles of another colour, < 25 % of the facet, bordered
# mostly by the majority colour) takes the majority colour; stripes (more triangles) are kept
MAXT = int(os.environ.get("SPECK_MAX", "2"))
for g, idx in (groups.items() if CLEAN else []):
    if len(idx) < 2:
        continue
    inf = set(idx)
    acol = {}
    for i in idx:
        acol[faces[i][lay]] = acol.get(faces[i][lay], 0) + area[i]
    tot = sum(acol.values())
    maj = max(acol, key=acol.get)
    seen = set()
    for i in idx:
        k = faces[i][lay]
        if i in seen or k == maj or k in PROT:
            continue
        comp, st = [], [i]
        seen.add(i)
        while st:
            a = st.pop()
            comp.append(a)
            for l in faces[a].loops:
                j = l.link_loop_radial_next.face.index
                if j in inf and j not in seen and faces[j][lay] == k:
                    seen.add(j)
                    st.append(j)
        if len(comp) > MAXT or sum(area[a] for a in comp) / tot >= 0.25:
            continue
        cs = set(comp)
        lm = lo = 0.0
        for a in comp:
            for l in faces[a].loops:
                j = l.link_loop_radial_next.face.index
                if j in cs:
                    continue
                L_ = l.edge.calc_length()
                lo += L_
                if faces[j][lay] == maj:
                    lm += L_
        if lo and lm / lo >= 0.5:
            for a in comp:
                faces[a][lay] = maj
                changed += 1
print("FACETS", len(groups), "of which", sum(1 for v in groups.values() if len(v) > 1), "with several triangles;",
      changed, "triangles recoloured")
# isolated triangles
for _ in range(3 if CLEAN else 0):
    ch = 0
    new = {}
    for f in faces:
        if f[lay] in PROT:
            continue
        nb = [l.link_loop_radial_next.face[lay] for l in f.loops]
        for c in set(nb):
            if c != f[lay] and nb.count(c) >= 2:
                new[f.index] = c
                break
    for i, c in new.items():
        faces[i][lay] = c
    changed += len(new)
    if not new:
        break
# specks on colour borders: small connected group of one colour (<= SPECK2_MAX triangles,
# area < SPECK2_AREA of the total surface) whose outline is >= 60 % bordered by ONE other colour -> that colour
E2N = int(os.environ.get("SPECK2_MAX", "4"))
E2A = float(os.environ.get("SPECK2_AREA", "0.0012"))
TOTA = float(area.sum())
for _ in range(2 if CLEAN else 0):
    seen = set()
    nchg = 0
    for f in faces:
        i = f.index
        k = f[lay]
        if i in seen or k in PROT:
            continue
        comp, st = [], [i]
        seen.add(i)
        while st and len(comp) <= E2N:
            a = st.pop()
            comp.append(a)
            for l in faces[a].loops:
                j = l.link_loop_radial_next.face.index
                if j not in seen and faces[j][lay] == k:
                    seen.add(j)
                    st.append(j)
        if st or len(comp) > E2N or sum(area[a] for a in comp) > E2A * TOTA:
            continue
        cs = set(comp)
        bl = {}
        tot_l = 0.0
        for a in comp:
            for l in faces[a].loops:
                j = l.link_loop_radial_next.face.index
                if j in cs:
                    continue
                L_ = l.edge.calc_length()
                tot_l += L_
                bl[faces[j][lay]] = bl.get(faces[j][lay], 0) + L_
        if not bl:
            continue
        c = max(bl, key=bl.get)
        if c != k and bl[c] / tot_l >= 0.6:
            for a in comp:
                faces[a][lay] = c
            nchg += len(comp)
    changed += nchg
    print("BORDER SPECKS", nchg, "triangles")
if os.environ.get("DEBUG_CHANGES") == "1":
    # faces changed by the cleanup: magenta (visual check)
    PC = np.vstack([PC, [255, 0, 255]])
    PN = PN + ["_changed"]
    for f, k0 in zip(faces, orig_col):
        if f[lay] != k0:
            f[lay] = len(PN) - 1
# manual touch-ups (+ mirror twin)
cen = [f.calc_center_median() for f in faces]
bvh = BVHTree.FromBMesh(bm)
nret = 0
for r in touchups:
    k = PN.index(r["c"])
    for sx in (1, -1):
        p = Vector((r["p"][0] * sx, r["p"][1], r["p"][2]))
        loc, n_, i, d = bvh.find_nearest(p)
        if i is not None:
            faces[i][lay] = k
            nret += 1
print("TOUCH-UPS", nret, "faces")
counts = {k: 0 for k in PN}
for f in faces:
    counts[PN[f[lay]]] += 1
print("FACETS PER COLOUR", counts)

# eye piece: seeds = faces of the "eye" classes in the eye area (front of the head, above the nose:
# EYE_ZMIN as relative height), then growth through the neighbours of the EYE_GROW classes nearby
eye_faces = []
if eye_cls:
    ek = {PN.index(c) for c in eye_cls}
    grow = {PN.index(c) for c in os.environ.get("EYE_GROW", ",".join(eye_cls)).split(",")}
    zmin = min(v.co.z for v in bm.verts)
    zmax = max(v.co.z for v in bm.verts)
    ymin = min(v.co.y for v in bm.verts)
    ymax = max(v.co.y for v in bm.verts)
    EZ = float(os.environ.get("EYE_ZMIN", "0.645"))
    seeds = []
    for f in faces:
        c = f.calc_center_median()
        if f[lay] in ek and (c.y - ymin) / (ymax - ymin) < 0.25 and (c.z - zmin) / (zmax - zmin) > EZ:
            seeds.append(f)
    sel = {f.index for f in seeds}
    for side_ in (1, -1):
        ss = [f for f in seeds if f.calc_center_median().x * side_ > 0]
        if not ss:
            continue
        cc = sum((f.calc_center_median() for f in ss), Vector()) / len(ss)
        rad = max((f.calc_center_median() - cc).length for f in ss) * 1.25
        st = list(ss)
        while st:
            f = st.pop()
            for l in f.loops:
                g = l.link_loop_radial_next.face
                if g.index in sel or g[lay] not in grow:
                    continue
                if (g.calc_center_median() - cc).length <= rad:
                    sel.add(g.index)
                    st.append(g)
    eye_faces = [faces[i] for i in sorted(sel)]
    print("EYES", len(eye_faces), "faces (seeds", len(seeds), ")")

# output: body (without the eyes) + eyes
def write_obj(oname, flist, with_uv=False):
    nbm = bmesh.new()
    vmap = {}
    ul = nbm.loops.layers.uv.new("UVMap") if with_uv else None
    cl = nbm.loops.layers.float_color.new("Col")
    for f in flist:
        vs = []
        for v in f.verts:
            if v.index not in vmap:
                vmap[v.index] = nbm.verts.new(v.co)
            vs.append(vmap[v.index])
        nf = nbm.faces.new(vs)
        rgb = PC[f[lay]] / 255
        lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
        for l in nf.loops:
            l[cl] = (*lin, 1.0)
    m = bpy.data.meshes.new(oname)
    nbm.to_mesh(m)
    nbm.free()
    for p in m.polygons:
        p.use_smooth = False
    o = bpy.data.objects.new(oname, m)
    bpy.context.scene.collection.objects.link(o)
    mat = bpy.data.materials.new(oname + "_mat")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    ca = mat.node_tree.nodes.new("ShaderNodeVertexColor")
    ca.layer_name = "Col"
    mat.node_tree.links.new(ca.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.8
    m.materials.append(mat)
    m.color_attributes.active_color = m.color_attributes["Col"]
    return o


for f in faces:
    f.index  # noqa
eye_set = {f.index for f in eye_faces}
body = write_obj(name, [f for f in faces if f.index not in eye_set])
face_col = [f[lay] for f in faces if f.index not in eye_set]
info = {"faces": face_col, "palette": PN}
if eye_faces:
    eyes = write_obj("Eyes", eye_faces, with_uv=True)
    # UV: projection onto the average plane of the +X eye; the other eye gets the same UVs (mirrored texture)
    em = eyes.data
    pos = [p for p in em.polygons if p.center.x > 0]
    n = sum((p.normal * p.area for p in pos), Vector()).normalized()
    up = Vector((0, 0, 1))
    ax = up.cross(n).normalized()          # horizontal, backwards or forwards depending on the side
    ay = n.cross(ax).normalized()
    if ax.y > 0:
        ax = -ax                            # u grows towards the front (muzzle)
    vs = [v.co for v in em.vertices if v.co.x > 0]
    us = [v.dot(ax) for v in vs]
    ws = [v.dot(ay) for v in vs]
    u0, u1, w0, w1 = min(us), max(us), min(ws), max(ws)
    sp = max(u1 - u0, w1 - w0) * 1.12
    cu, cw = (u0 + u1) / 2, (w0 + w1) / 2
    uvl = em.uv_layers["UVMap"].data
    poly_uv = []
    for p in em.polygons:
        tri = []
        for li in p.loop_indices:
            co = em.vertices[em.loops[li].vertex_index].co.copy()
            co.x = abs(co.x)
            u = 0.5 + (co.dot(ax) - cu) / sp
            w = 0.5 + (co.dot(ay) - cw) / sp
            uvl[li].uv = (u, w)
            tri.append([u, 1 - w])
        if p.center.x > 0:
            poly_uv.append({"uv": tri, "c": PN[eye_faces[p.index][lay]]})
    info["eye_uv"] = poly_uv
    # outer outline (+X side): edges that belong to a single face of the piece, chained
    ecount = {}
    for p in em.polygons:
        if p.center.x <= 0:
            continue
        for ek_ in p.edge_keys:
            ecount[ek_] = ecount.get(ek_, 0) + 1
    bnd = [e for e, c_ in ecount.items() if c_ == 1]
    nxt = {}
    for a_, b_ in bnd:
        nxt.setdefault(a_, []).append(b_)
        nxt.setdefault(b_, []).append(a_)
    loops_ = []
    left = set(bnd)
    while left:
        a_, b_ = left.pop()
        loop = [a_, b_]
        while True:
            cands = [x for x in nxt[loop[-1]] if x != loop[-2]]
            if not cands or cands[0] == loop[0]:
                break
            e_ = tuple(sorted((loop[-1], cands[0])))
            left.discard(e_)
            loop.append(cands[0])
        left.discard(tuple(sorted((loop[-1], loop[0]))))
        def uvof(vi):
            co = em.vertices[vi].co.copy()
            co.x = abs(co.x)
            return [0.5 + (co.dot(ax) - cu) / sp, 0.5 - (co.dot(ay) - cw) / sp]
        loops_.append([uvof(vi) for vi in loop])
    info["eye_contour"] = sorted(loops_, key=len, reverse=True)
    info["eye_axes"] = {"n": list(n), "u": list(ax), "v": list(ay), "span": sp}
    print("EYE UV: span", round(sp, 4), "normal", [round(x, 3) for x in n])
bm.free()
bpy.data.objects.remove(obj, do_unlink=True)
json.dump(info, open(os.path.join(out, name + "_colors.json"), "w"))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, name + ".blend"))
print("WRITTEN", name, "body", len(face_col), "triangles")
