# Orthographic views with a stud grid of an exported pet (JSON of blend_to_pet_json.py), Roblox frame
# (Y up, head towards -Z), to place the joints by hand.
# python grid_views.py <pet.json> <output.png> [rig.json|-] [x0 x1 y0 y1 z0 z1] [dominant_bones.json]
#   rig.json (optional): skeleton drawn on top (a <ID>_RIG.json written by rig_idle.py).
#   x0..z1 (optional): zoom box kept, in studs (fine 0.1 grid).
#   dominant_bones.json (optional, written by rig_idle.py): faces coloured by their dominant bone.
import sys, json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection

pet = json.load(open(sys.argv[1]))
out = sys.argv[2]
rig = json.load(open(sys.argv[3])) if len(sys.argv) > 3 and sys.argv[3] != "-" else None
zoom = [float(a) for a in sys.argv[4:10]] if len(sys.argv) >= 10 else None
labels = None
if len(sys.argv) > 10:
    labels = json.load(open(sys.argv[10]))   # {"Body": [bone index per vertex], "palette": [[r,g,b]...]}
light = np.array([0.4, 0.8, -0.45]); light /= np.linalg.norm(light)

views = [  # (title, horizontal axis, vertical axis, depth axis (towards the viewer), horizontal sign)
    ("side +X (abscissa = Z, head on the left)", 2, 1, 0, 1),
    ("top (seen from +Y, head up)", 0, 2, 1, 1),
    ("front (seen from -Z)", 0, 1, 2, -1),
]
fig, axes = plt.subplots(1, 3, figsize=(30, 11), gridspec_kw={"width_ratios": [1.6, 0.9, 0.9]})
for ax, (title, h, v, d, sh) in zip(axes, views):
    polys, cols, depth = [], [], []
    for mname, m in pet["meshes"].items():
        V = np.array(m["verts"])
        for fi, (f, n, c) in enumerate(zip(m["faces"], m["normals"], m["colors"])):
            P = V[f]
            if zoom is not None:
                cen = P.mean(0)
                if not (zoom[0] <= cen[0] <= zoom[1] and zoom[2] <= cen[1] <= zoom[3] and zoom[4] <= cen[2] <= zoom[5]):
                    continue
            if labels is not None and mname in labels:
                b = np.bincount(np.array(labels[mname])[f]).argmax()
                c = labels["palette"][b % len(labels["palette"])]
            n = np.array(n)
            facing = n[d] * (1 if d != 2 else -1) if title.startswith("front") else n[d]
            if title.startswith("top"):
                facing = n[1]
            if facing <= 0:
                continue
            shade = 0.55 + 0.45 * max(0.0, float(n @ light))
            polys.append(np.stack([P[:, h] * sh, P[:, v]], 1))
            cols.append(np.clip(np.array(c) / 255 * shade, 0, 1))
            dd = P[:, d].mean()
            depth.append(dd if not title.startswith("front") else -dd)
    order = np.argsort(depth)
    pc = PolyCollection([polys[i] for i in order], facecolors=[cols[i] for i in order], edgecolors="none")
    ax.add_collection(pc)
    allp = np.vstack(polys)
    lo, hi = allp.min(0) - 0.3, allp.max(0) + 0.3
    ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1])
    if title.startswith("top"):
        ax.invert_yaxis()  # head (-Z) up
    ax.set_aspect("equal")
    fine = 0.1 if zoom is not None else 0.25
    ax.set_xticks(np.arange(np.floor(lo[0] / fine) * fine, hi[0], fine), minor=True)
    ax.set_yticks(np.arange(np.floor(lo[1] / fine) * fine, hi[1], fine), minor=True)
    ax.set_xticks(np.arange(np.floor(lo[0] * 2) / 2, hi[0], 0.5))
    ax.set_yticks(np.arange(np.floor(lo[1] * 2) / 2, hi[1], 0.5))
    ax.grid(which="minor", color="#00000022", lw=0.5)
    ax.grid(which="major", color="#00000066", lw=0.8)
    ax.tick_params(labelsize=8)
    ax.set_title(title + ("   x = -X" if sh < 0 else ""), fontsize=12)
    if rig:
        pos = {b["name"]: np.array(b["pos"]) for b in rig["bones"]}
        for b in rig["bones"]:
            p = pos[b["name"]]
            if b["parent"]:
                q = pos[b["parent"]]
                ax.plot([q[h] * sh, p[h] * sh], [q[v], p[v]], "-", color="#ff00ff", lw=1.5)
            ax.plot(p[h] * sh, p[v], "o", color="#00ffff", ms=4, mec="k")
            if not b["name"].endswith("_L"):
                ax.text(p[h] * sh, p[v], " " + b["name"], fontsize=6.5, color="k")
plt.tight_layout()
plt.savefig(out, dpi=110)
print("ok", out)
