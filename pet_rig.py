# "Smooth" rigging of a low poly pet (JSON of blend_to_pet_json.py, Roblox frame, head towards -Z).
# Python + numpy + scipy, no Blender.
#
# Weights:
#  1. each body vertex goes to the closest bone (distance to the bone segment), among the bones allowed
#     by their zone (legs: cylinder around the leg; ears, tail, trunk: boxes);
#  2. blend along the SURFACE (geodesic distance, Dijkstra on the edges): a bone spills over its neighbours
#     over `blend` studs, with a smooth curve -> joints bend without creases, and never leak
#     through empty space (left leg / right leg, trunk / tusks);
#  3. locks (e.g. tusks = 100 % head), 4 influences at most (Roblox limit), weights < 3 % removed;
#  4. isolated vertices and separate pieces (Eyes): weights copied from the closest body vertices.
# The "Root" bone (on the ground) has no influence (Roblox rule).
import json, math
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra, connected_components

MAXI = 4
PRUNE = 0.03


def seg_dist(P, a, b):
    ab = b - a
    L2 = float(ab @ ab)
    if L2 < 1e-12:
        return np.linalg.norm(P - a, axis=1)
    t = np.clip(((P - a) @ ab) / L2, 0.0, 1.0)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1)


def poly_dist(P, pts):
    d = np.full(len(P), np.inf)
    for a, b in zip(pts[:-1], pts[1:]):
        d = np.minimum(d, seg_dist(P, np.array(a, float), np.array(b, float)))
    return d


def smoothfall(x):
    """1 at 0, 0 at 1, zero derivatives at both ends."""
    x = np.clip(x, 0.0, 1.0)
    return 1.0 - x * x * (3.0 - 2.0 * x)


def mirror_bone(b):
    """_R (+X side) -> _L (-X side)."""
    m = dict(b)
    m["name"] = b["name"][:-2] + "_L"
    if b["parent"] and b["parent"].endswith("_R"):
        m["parent"] = b["parent"][:-2] + "_L"
    m["pos"] = (-b["pos"][0], b["pos"][1], b["pos"][2])
    if b.get("seg") is not None:
        m["seg"] = tuple((-p[0], p[1], p[2]) for p in b["seg"])
    if b.get("tail") is not None:
        m["tail"] = (-b["tail"][0], b["tail"][1], b["tail"][2])
    if b.get("mask") is not None:
        f = b["mask"]
        m["mask"] = lambda V, C, f=f: f(V * np.array([-1.0, 1.0, 1.0]), C)
    return m


def with_mirrors(bones):
    out = []
    for b in bones:
        out.append(b)
        if b["name"].endswith("_R"):
            out.append(mirror_bone(b))
    return out


def vertex_colors(nv, faces, colors):
    """Colour of each vertex = most frequent colour of its faces."""
    votes = [dict() for _ in range(nv)]
    for f, c in zip(faces, colors):
        k = tuple(c)
        for v in f:
            votes[v][k] = votes[v].get(k, 0) + 1
    out = np.zeros((nv, 3))
    for i, d in enumerate(votes):
        if d:
            out[i] = max(d.items(), key=lambda kv: kv[1])[0]
    return out


def build(pet, bones, locks=(), forces=(), report=True):
    """pet: loaded JSON; bones: ordered list (parents first) of dicts
    {name, parent, pos, tail?, seg?, mask?(V, C)->bool, blend, infl? (default true), scale? (distance divided)}.
    forces: [(mask, bone)] imposed BEFORE the blend (the blend starts from there); locks: [(mask, bone)] at 100 % AFTER.
    Returns a new JSON (bones + weights) and the array of dominant bones (check)."""
    names = [b["name"] for b in bones]
    idx = {n: i for i, n in enumerate(names)}
    pos = {b["name"]: np.array(b["pos"], float) for b in bones}
    children = {n: [b["name"] for b in bones if b["parent"] == n] for n in names}
    body = pet["meshes"]["Body"]
    V = np.array(body["verts"], float)
    F = np.array(body["faces"], int)
    C = vertex_colors(len(V), F, body["colors"])
    nv = len(V)

    # main component (isolated vertices will receive the weights of their neighbours)
    e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    e = np.unique(np.sort(e, 1), axis=0)
    elen = np.linalg.norm(V[e[:, 0]] - V[e[:, 1]], axis=1) + 1e-6
    G = coo_matrix((np.r_[elen, elen], (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(nv, nv)).tocsr()
    ncomp, lab = connected_components(G, directed=False)
    main = lab == np.bincount(lab).argmax()

    infl = [b for b in bones if b.get("infl", True)]
    D = np.full((nv, len(names)), np.inf)
    for b in infl:
        a = pos[b["name"]]
        if b.get("seg") is not None:                       # distance segment different from the pivot
            a, t = np.array(b["seg"][0], float), np.array(b["seg"][1], float)
        elif b.get("tail") is not None:
            t = np.array(b["tail"], float)
        elif children[b["name"]]:
            t = np.mean([pos[c] for c in children[b["name"]]], axis=0)
        else:
            t = a
        d = seg_dist(V, a, t) / b.get("scale", 1.0)
        m = b.get("mask")
        if m is not None:
            d = np.where(m(V, C), d, np.inf)
        D[:, idx[b["name"]]] = d
    rigid = np.argmin(D, axis=1)
    for mask, bname in forces:
        rigid[mask(V, C)] = idx[bname]
    none = ~np.isfinite(D.min(axis=1))
    if none.any():
        raise RuntimeError("%d vertices without an allowed bone" % none.sum())

    W = np.zeros((nv, len(names)))
    for b in infl:
        i = idx[b["name"]]
        src = np.where((rigid == i) & main)[0]
        if len(src) == 0:
            continue
        R = b.get("blend", 0.3)
        d = dijkstra(G, directed=False, indices=src, min_only=True, limit=R)
        W[:, i] = smoothfall(d / R)
    for mask, bname in locks:
        sel = mask(V, C)
        W[sel] = 0.0
        W[sel, idx[bname]] = 1.0

    def clean(w):
        order = np.argsort(-w)[:MAXI]
        out = [(int(j), float(w[j])) for j in order if w[j] > 0]
        s = sum(x for _, x in out)
        out = [(j, x / s) for j, x in out if x / s >= PRUNE]
        s = sum(x for _, x in out)
        return [[j, round(x / s, 4)] for j, x in out]

    weights = [clean(W[v]) if main[v] else None for v in range(nv)]
    # vertices outside the main component: weights of the closest main vertex
    mv = np.where(main)[0]
    for v in np.where(~main)[0]:
        j = mv[np.argmin(np.linalg.norm(V[mv] - V[v], axis=1))]
        weights[v] = weights[j]

    out = json.loads(json.dumps({k: v for k, v in pet.items() if k != "meshes"}))
    out["bones"] = [{"name": b["name"], "parent": b["parent"], "pos": [round(float(x), 5) for x in b["pos"]]} for b in bones]
    out["meshes"] = {}
    for mname, m in pet["meshes"].items():
        mm = dict(m)
        if mname == "Body":
            mm["weights"] = weights
        else:
            # separate piece (Eyes): weighted average of the 4 closest body vertices
            P = np.array(m["verts"], float)
            ws = []
            for p in P:
                dd = np.linalg.norm(V[mv] - p, axis=1)
                near = np.argsort(dd)[:4]
                acc = np.zeros(len(names))
                for k in near:
                    for j, x in weights[mv[k]]:
                        acc[j] += x / (dd[k] + 1e-3)
                ws.append(clean(acc))
            mm["weights"] = ws
        out["meshes"][mname] = mm
    dom = np.array([w[0][0] for w in weights])
    if report:
        cnt = np.bincount(dom, minlength=len(names))
        ninf = np.array([len(w) for w in weights])
        print("bones", len(names), "| vertices", nv, "| influences per vertex: mean %.2f, max %d, distribution %s"
              % (ninf.mean(), ninf.max(), np.bincount(ninf).tolist()))
        print("vertices dominated per bone:", {names[i]: int(c) for i, c in enumerate(cnt) if c})
        unused = [b["name"] for b in infl if cnt[idx[b["name"]]] == 0]
        if unused:
            print("WARNING bones without any vertex:", unused)
    return out, {"Body": dom.tolist()}


# ---------------------------------------------------------------------- pose and skinning (like Roblox)
def rot(rx=0.0, ry=0.0, rz=0.0):
    """Like CFrame.Angles(rx, ry, rz) (degrees): R = Rx * Ry * Rz."""
    a, b, c = math.radians(rx), math.radians(ry), math.radians(rz)
    Rx = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    Ry = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    Rz = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    return Rx @ Ry @ Rz


def pose(rx=0.0, ry=0.0, rz=0.0, tx=0.0, ty=0.0, tz=0.0):
    M = np.eye(4)
    M[:3, :3] = rot(rx, ry, rz)
    M[:3, 3] = (tx, ty, tz)
    return M


def T(v):
    M = np.eye(4)
    M[:3, 3] = v
    return M


class Rig:
    def __init__(self, data):
        self.data = data
        self.bones = [b["name"] for b in data["bones"]]
        self.parent = {b["name"]: b["parent"] for b in data["bones"]}
        self.pos = {b["name"]: np.array(b["pos"], float) for b in data["bones"]}
        self.index = {n: i for i, n in enumerate(self.bones)}
        self.meshes = {}
        for k, m in data["meshes"].items():
            V = np.array(m["verts"], float)
            nb = len(self.bones)
            Wm = np.zeros((len(V), nb))
            for i, ws in enumerate(m["weights"]):
                for j, x in ws:
                    Wm[i, j] = x
            self.meshes[k] = (V, Wm)

    def world(self, poses):
        W = {}
        for b in self.bones:
            p = self.parent[b]
            P = poses.get(b, np.eye(4))
            W[b] = (T(self.pos[b]) if p is None else W[p] @ T(self.pos[b] - self.pos[p])) @ P
        return W

    def skin(self, poses, mesh="Body"):
        """Deformed vertices (linear skinning, like Roblox)."""
        V, Wm = self.meshes[mesh]
        Wd = self.world(poses)
        Ms = np.stack([Wd[b] @ T(-self.pos[b]) for b in self.bones])       # (nb, 4, 4)
        Vh = np.c_[V, np.ones(len(V))]
        per = np.einsum("bij,vj->vbi", Ms[:, :3, :], Vh)                     # (nv, nb, 3)
        return np.einsum("vb,vbi->vi", Wm, per)


def ik_leg(rig, poses, W, upper, lower, foot, target, bend=1.0):
    """Poses upper / lower / foot so that the foot joint stays on `target` (world) and the foot keeps
    its rest orientation. Bones at rest have no rotation (frames aligned with the world)."""
    par = rig.parent[upper]
    Wp = W[par]
    pu, pl, pf, pp = rig.pos[upper], rig.pos[lower], rig.pos[foot], rig.pos[par]
    tgt = (np.linalg.inv(Wp) @ np.r_[target, 1.0])[:3]            # local frame of the parent
    A = pu - pp
    B = pl - pu                                                     # knee, frame of the upper bone
    v = pf - pl
    d2 = float((tgt - A) @ (tgt - A))
    P = B[1] * v[1] + B[2] * v[2]
    Q = B[2] * v[1] - B[1] * v[2]
    K = (d2 - B @ B - v @ v) / 2.0 - B[0] * v[0]
    Rr = math.hypot(P, Q)
    delta = math.atan2(Q, P)
    ac = math.acos(max(-1.0, min(1.0, K / Rr)))
    sols = [delta + ac, delta - ac]
    sols = [((s + math.pi) % (2 * math.pi)) - math.pi for s in sols]
    if abs(abs(sols[0]) - abs(sols[1])) < 1e-6:
        phi = max(sols, key=lambda s: s * bend)
    else:
        phi = min(sols, key=abs)
    Rl = rot(rx=math.degrees(phi))
    Crel = B + Rl @ v
    Trel = tgt - A
    a = Crel / np.linalg.norm(Crel)
    b = Trel / np.linalg.norm(Trel)
    ax = np.cross(a, b)
    s, c = np.linalg.norm(ax), float(a @ b)
    if s < 1e-9:
        Ru = np.eye(3)
    else:
        k = ax / s
        Kx = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
        ang = math.atan2(s, c)
        Ru = np.eye(3) + math.sin(ang) * Kx + (1 - math.cos(ang)) * Kx @ Kx
    Mu, Ml, Mf = np.eye(4), np.eye(4), np.eye(4)
    Mu[:3, :3] = Ru
    Ml[:3, :3] = Rl
    Mf[:3, :3] = (Wp[:3, :3] @ Ru @ Rl).T
    poses[upper], poses[lower], poses[foot] = Mu, Ml, Mf
    return math.sqrt(d2) - np.linalg.norm(Crel)                    # gap (> 0 = leg too short)


# ---------------------------------------------------------------------- looping signals
class Loop:
    """Periodic signals of period L (the clip loops seamlessly)."""

    def __init__(self, L, seed=1):
        self.L = L
        self.rng = np.random.default_rng(seed)

    def osc(self, t, cycles, phase=0.0):
        return math.sin(2 * math.pi * (cycles * t / self.L + phase))

    def noise(self, t, terms):
        """terms: [(cycles, amplitude, phase)] -> sum of sines (irregular but looping motion)."""
        return sum(a * math.sin(2 * math.pi * (c * t / self.L + p)) for c, a, p in terms)

    def bump(self, t, t0, dur, ease=0.5):
        """Smooth window 0 -> 1 -> 0 between t0 and t0 + dur (rise / fall over `ease` of the duration)."""
        x = ((t - t0) % self.L) / dur
        if x >= 1.0:
            return 0.0
        e = ease / 2
        if x < e:
            u = x / e
        elif x > 1 - e:
            u = (1 - x) / e
        else:
            return 1.0
        return u * u * (3 - 2 * u)

    def keys(self, t, ks):
        """Periodic curve through [(time, value)], eased between two keys (smootherstep):
        then feed it to a spring (`spring`) for the lag and the slight overshoot."""
        ks = sorted(ks)
        n, L = len(ks), self.L
        ts = [k[0] for k in ks]
        vs = [k[1] for k in ks]
        tt = t % L
        i = max([j for j in range(n) if ts[j] <= tt], default=n - 1)
        t0 = ts[i]
        t1 = ts[(i + 1) % n] + (L if i == n - 1 else 0.0)
        x = tt if tt >= t0 else tt + L
        u = min(1.0, max(0.0, (x - t0) / (t1 - t0)))
        s = u * u * u * (u * (6 * u - 15) + 10)
        return vs[i] + (vs[(i + 1) % n] - vs[i]) * s

    def spring(self, fn, freq, zeta, fps=120, loops=4):
        """Spring follower (organic lag + overshoot) of a periodic signal fn(t);
        steady state sampled over the last loop -> periodic function t -> value."""
        n = int(round(self.L * fps))
        dt = 1.0 / fps
        w = 2 * math.pi * freq
        x, v = fn(0.0), 0.0
        out = np.zeros(n + 1)
        for lp in range(loops):
            for k in range(n):
                t = k * dt
                a = w * w * (fn(t) - x) - 2 * zeta * w * v
                v += a * dt
                x += v * dt
                if lp == loops - 1:
                    out[k] = x
        out[n] = out[0]
        L = self.L

        def f(t):
            u = (t % L) * fps
            i = int(u)
            r = u - i
            return out[i] * (1 - r) + out[min(i + 1, n)] * r
        return f


def export_clip(rig, name, L, frames, fps, priority="Idle", bones=None):
    names = bones or [b for b in rig.bones]
    out = {"name": name, "length": L, "loop": True, "priority": priority, "speed": 0.0,
           "weight0": [], "bones": names, "frames": []}
    for k, poses in enumerate(frames):
        fr = {}
        for b in names:
            M = poses.get(b, np.eye(4))
            R, p = M[:3, :3], M[:3, 3]
            fr[b] = [round(float(x), 5) for x in (p[0], p[1], p[2], R[0, 0], R[0, 1], R[0, 2], R[1, 0], R[1, 1], R[1, 2], R[2, 0], R[2, 1], R[2, 2])]
        out["frames"].append({"t": round(k / fps, 4), "poses": fr})
    return out
