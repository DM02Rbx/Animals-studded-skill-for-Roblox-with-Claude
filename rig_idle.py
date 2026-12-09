# "Living" idles for low poly pets: smooth skeleton + geodesic weights (tools/pet_rig.py), seamless idle loop,
# legs solved by IK (feet stay planted).
#   python rig_idle.py <pets_dir> <out_dir> <ID|all>
# Reads <pets_dir>/<ID>.json (written by tools/blend_to_pet_json.py, height 4.26 studs in these examples).
# Writes <pets_dir>/<ID>_RIG.json (bones + weights) and <ID>_RIG_clips.json (Idle clip, for roblox/import_anim.luau),
#        <out_dir>/<ID>/frames.npz (deformed vertices, for animation/render_idle.py) and dominant_bones.json.
#
# The three rigs below (SMILODON, MAGMA_SMILODON, MAMMOTH) are EXAMPLES: their joint positions were read on the
# grid views (tools/grid_views.py) of those specific models. For a new pet, copy the closest one, move the
# joints onto your model, adjust the masks, and add it to PETS_CFG.
import os, sys, json, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import pet_rig as PR
from pet_rig import pose, poly_dist

FPS = 30


FORCES, LOCKS = [], []


def colmask(*cols, tol=12):
    cs = np.array(cols, float)
    return lambda C: (np.abs(C[:, None, :] - cs[None]).max(2) <= tol).any(1)


def leg(names, pts, parent, r, ycut, zr, blends=(0.45, 0.4, 0.35), extra=None):
    """Leg on the +X side: zone = column (x > 0.12, z inside zr, below ycut) and (close to the leg axis, or
    below 0.75 stud: the whole foot). 4 points: hip / shoulder, knee / elbow, ankle, toe tip."""
    P = np.array(pts, float)

    def mask(V, C, P=P):
        m = (V[:, 0] > 0.12) & (V[:, 1] < ycut) & (V[:, 2] > zr[0]) & (V[:, 2] < zr[1])
        m &= (poly_dist(V, P) < r) | (V[:, 1] < 0.75)
        return m & extra(C) if extra else m
    n0, n1, n2 = names
    ank = pts[2][1]
    foot = lambda V, C, mask=mask: mask(V, C) & (V[:, 1] < ank - 0.15)
    sole = lambda V, C, mask=mask: mask(V, C) & (V[:, 1] < 0.15)
    FORCES.append((foot, n2))
    FORCES.append((lambda V, C, f=foot: f(V * np.array([-1.0, 1, 1]), C), n2[:-2] + "_L"))
    LOCKS.append((sole, n2))
    LOCKS.append((lambda V, C, f=sole: f(V * np.array([-1.0, 1, 1]), C), n2[:-2] + "_L"))
    return [{"name": n0, "parent": parent, "pos": pts[0], "tail": pts[1], "mask": mask, "blend": blends[0]},
            {"name": n1, "parent": n0, "pos": pts[1], "tail": pts[2], "mask": mask, "blend": blends[1]},
            {"name": n2, "parent": n1, "pos": pts[2], "tail": pts[3], "mask": mask, "blend": blends[2]}]


# ====================================================================== skeletons
def rig_smilodon():
    ear_box = lambda V, C: ((V[:, 0] > 0.45) & (V[:, 0] < 1.1) & (V[:, 1] > 3.25) & (V[:, 2] > -2.85) & (V[:, 2] < -2.2))
    tail = lambda V, C: (V[:, 2] > 2.45) & (V[:, 1] > 1.3)
    bones = [
        {"name": "Root", "parent": None, "pos": (0, 0, 0), "infl": False},
        {"name": "Hips", "parent": "Root", "pos": (0, 2.3, 1.6), "seg": ((0, 2.3, 2.45), (0, 2.35, 0.9)), "blend": 0.75},
        {"name": "Spine", "parent": "Hips", "pos": (0, 2.45, 0.9), "seg": ((0, 2.45, 0.9), (0, 2.45, -0.4)), "blend": 0.75},
        {"name": "Chest", "parent": "Spine", "pos": (0, 2.45, -0.4), "seg": ((0, 2.45, -0.4), (0, 2.4, -1.75)), "blend": 0.6},
        {"name": "Neck", "parent": "Chest", "pos": (0, 2.6, -1.75), "seg": ((0, 2.6, -1.75), (0, 2.85, -2.35)), "blend": 0.55},
        {"name": "Head", "parent": "Neck", "pos": (0, 2.9, -2.35), "seg": ((0, 2.9, -2.35), (0, 2.6, -3.7)), "blend": 0.4},
        {"name": "Ear_R", "parent": "Head", "pos": (0.62, 3.35, -2.5), "tail": (0.88, 3.85, -2.55), "mask": ear_box, "blend": 0.3},
        {"name": "Tail1", "parent": "Hips", "pos": (0, 2.35, 2.4), "seg": ((0, 2.35, 2.45), (0, 2.1, 3.1)), "mask": tail, "blend": 0.45},
        {"name": "Tail2", "parent": "Tail1", "pos": (0, 2.1, 3.1), "seg": ((0, 2.1, 3.1), (0, 1.95, 3.95)), "mask": tail, "blend": 0.45},
    ]
    bones += leg(("UpperArm_R", "Forearm_R", "PawF_R"), [(0.75, 1.95, -1.3), (0.68, 1.2, -0.95), (0.73, 0.55, -1.22), (0.75, 0.12, -1.8)], "Chest", 0.62, 1.75, (-2.4, -0.45))
    bones += leg(("Thigh_R", "Shin_R", "PawB_R"), [(0.72, 2.15, 1.7), (0.68, 1.25, 1.95), (0.72, 0.6, 2.25), (0.78, 0.12, 1.8)], "Hips", 0.7, 1.7, (1.0, 2.9))
    return PR.with_mirrors(bones), list(LOCKS)


def rig_magma_smilodon():
    grey = colmask((168, 148, 148))
    ear_box = lambda V, C: ((V[:, 0] > 0.5) & (V[:, 1] > 3.15) & (V[:, 2] > -2.45) & (V[:, 2] < -1.75) & ~grey(C))
    tail = lambda V, C: (V[:, 2] > 2.0) & (V[:, 1] > 0.55)
    bones = [
        {"name": "Root", "parent": None, "pos": (0, 0, 0), "infl": False},
        {"name": "Hips", "parent": "Root", "pos": (0, 2.3, 1.2), "seg": ((0, 2.3, 2.0), (0, 2.4, 0.5)), "blend": 0.75},
        {"name": "Spine", "parent": "Hips", "pos": (0, 2.45, 0.5), "seg": ((0, 2.45, 0.5), (0, 2.5, -0.7)), "blend": 0.75},
        {"name": "Chest", "parent": "Spine", "pos": (0, 2.45, -0.7), "seg": ((0, 2.45, -0.7), (0, 2.4, -1.9)), "blend": 0.6},
        {"name": "Neck", "parent": "Chest", "pos": (0, 2.55, -1.9), "seg": ((0, 2.55, -1.9), (0, 2.8, -2.4)), "blend": 0.55},
        {"name": "Head", "parent": "Neck", "pos": (0, 2.85, -2.4), "seg": ((0, 2.85, -2.4), (0, 2.7, -3.6)), "blend": 0.4},
        {"name": "Ear_R", "parent": "Head", "pos": (0.7, 3.35, -2.1), "tail": (1.0, 3.9, -2.05), "mask": ear_box, "blend": 0.3},
        {"name": "Tail1", "parent": "Hips", "pos": (0, 2.4, 1.95), "seg": ((0, 2.4, 2.0), (0, 2.6, 2.75)), "mask": tail, "blend": 0.45},
        {"name": "Tail2", "parent": "Tail1", "pos": (0, 2.6, 2.75), "seg": ((0, 2.6, 2.75), (0, 2.2, 3.4)), "mask": tail, "blend": 0.45},
        {"name": "Tail3", "parent": "Tail2", "pos": (0, 2.2, 3.4), "seg": ((0, 2.2, 3.4), (0, 0.9, 3.45)), "mask": tail, "blend": 0.45},
    ]
    bones += leg(("UpperArm_R", "Forearm_R", "PawF_R"), [(0.8, 1.9, -1.55), (0.85, 1.1, -1.3), (0.83, 0.5, -1.5), (0.85, 0.1, -2.2)], "Chest", 0.62, 1.7, (-2.5, -0.6))
    bones += leg(("Thigh_R", "Shin_R", "PawB_R"), [(0.8, 2.05, 1.2), (0.85, 1.25, 1.05), (0.84, 0.6, 1.45), (0.84, 0.1, 0.9)], "Hips", 0.65, 1.7, (0.4, 2.15))
    return PR.with_mirrors(bones), []


def rig_mammoth():
    hair = colmask((97, 60, 46))
    ivory = colmask((250, 230, 188))
    trunk = lambda V, C: (np.abs(V[:, 0]) < 0.36) & (V[:, 2] < -1.42) & (V[:, 1] < 2.4) & ~ivory(C)
    ear_box = lambda V, C: (V[:, 0] > 0.85) & (V[:, 2] > -1.15) & (V[:, 2] < -0.3) & (V[:, 1] > 1.95) & (V[:, 1] < 3.2) & ~hair(C)
    bones = [
        {"name": "Root", "parent": None, "pos": (0, 0, 0), "infl": False},
        {"name": "Hips", "parent": "Root", "pos": (0, 2.35, 1.9), "seg": ((0, 2.4, 2.9), (0, 2.6, 1.2)), "blend": 0.8},
        {"name": "Spine", "parent": "Hips", "pos": (0, 2.6, 1.2), "seg": ((0, 2.6, 1.2), (0, 2.65, 0.0)), "blend": 0.8},
        {"name": "Chest", "parent": "Spine", "pos": (0, 2.55, 0.0), "seg": ((0, 2.55, 0.0), (0, 2.6, -0.8)), "blend": 0.6},
        {"name": "Neck", "parent": "Chest", "pos": (0, 2.7, -0.8), "seg": ((0, 2.7, -0.8), (0, 2.85, -1.25)), "blend": 0.55},
        {"name": "Head", "parent": "Neck", "pos": (0, 2.85, -1.25), "seg": ((0, 2.85, -1.25), (0, 2.7, -2.1)), "blend": 0.35},
        {"name": "Ear_R", "parent": "Head", "pos": (0.95, 2.85, -0.85), "tail": (1.35, 2.3, -0.6), "mask": ear_box, "blend": 0.3},
        {"name": "Trunk1", "parent": "Head", "pos": (0, 2.3, -1.95), "tail": (0, 1.75, -1.97), "mask": trunk, "blend": 0.5},
        {"name": "Trunk2", "parent": "Trunk1", "pos": (0, 1.75, -1.97), "tail": (0, 1.25, -1.97), "mask": trunk, "blend": 0.5},
        {"name": "Trunk3", "parent": "Trunk2", "pos": (0, 1.25, -1.97), "tail": (0, 0.8, -1.88), "mask": trunk, "blend": 0.5},
        {"name": "Trunk4", "parent": "Trunk3", "pos": (0, 0.8, -1.88), "tail": (0, 0.7, -1.45), "mask": trunk, "blend": 0.45},
    ]
    nothair = lambda C: ~hair(C)
    bones += leg(("UpperArm_R", "Forearm_R", "FootF_R"), [(0.8, 2.05, -0.4), (0.8, 1.15, -0.28), (0.78, 0.5, -0.4), (0.78, 0.1, -0.85)], "Chest", 0.65, 1.75, (-1.2, 0.55), extra=nothair)
    bones += leg(("Thigh_R", "Shin_R", "FootB_R"), [(0.8, 2.2, 2.0), (0.78, 1.15, 2.12), (0.78, 0.5, 2.05), (0.78, 0.1, 1.6)], "Hips", 0.65, 1.75, (1.3, 2.8), extra=nothair)
    locks = list(LOCKS) + [(lambda V, C: ivory(C) & (V[:, 2] < -1.4) & (V[:, 1] > 1.3), "Head")]   # tusks = 100 % head
    return PR.with_mirrors(bones), locks


LEGS_CAT = [("UpperArm_R", "Forearm_R", "PawF_R", -1), ("UpperArm_L", "Forearm_L", "PawF_L", -1),
            ("Thigh_R", "Shin_R", "PawB_R", 1), ("Thigh_L", "Shin_L", "PawB_L", 1)]
LEGS_MAM = [("UpperArm_R", "Forearm_R", "FootF_R", -1), ("UpperArm_L", "Forearm_L", "FootF_L", -1),
            ("Thigh_R", "Shin_R", "FootB_R", 1), ("Thigh_L", "Shin_L", "FootB_L", 1)]


# ====================================================================== idles
def idle_cat(lp, magma=False):
    """Feline: breathing, weight shift, look that sweeps (neck, then head lagging behind), curious tilts,
    ears that turn / twitch, tail that waves. Magma: tenser (head lower, shorter breath, 3-bone tail that
    lashes, ears pinned back)."""
    L = lp.L
    nbr = 5 if magma else 4
    br = lambda t: lp.osc(t, nbr) + 0.28 * lp.osc(t, 2 * nbr, 0.25)
    sway = lambda t: lp.noise(t, [(1, 1.0, 0.0), (2, 0.3, 0.37), (3, 0.12, 0.8)])
    rock = lambda t: lp.noise(t, [(1, 0.7, 0.21), (2, 0.35, 0.05), (3, 0.15, 0.5)])
    if magma:
        look_k = [(0, -5), (0.7, -5), (1.6, 17), (3.0, 17), (3.6, 7), (4.6, -19), (6.0, -19), (6.8, -5)]
        pitch_k = [(0, -2), (1.6, 0), (3.0, -5), (4.6, 2), (6.0, -4), (7.2, -2)]
        tilt_k = [(0, 0), (1.9, -3), (3.0, 0), (5.0, 5), (6.2, 0)]
    else:
        look_k = [(0, 0), (0.6, 0), (1.4, 24), (2.7, 24), (3.3, 6), (4.3, -20), (5.6, -20), (6.3, -4), (7.3, 0)]
        pitch_k = [(0, 0), (1.4, -4), (2.7, 3), (4.3, -6), (5.6, 2), (6.6, 0)]
        tilt_k = [(0, 0), (1.9, 7), (2.7, 0), (4.8, -8), (5.8, 0)]
    look_n = lp.spring(lambda t: lp.keys(t, look_k), 1.1, 0.75)          # neck: slow, damped
    look_h = lp.spring(lambda t: lp.keys(t, look_k), 1.6, 0.5)           # head: lagging, small overshoot
    pitch = lp.spring(lambda t: lp.keys(t, pitch_k), 1.4, 0.6)
    tilt = lp.spring(lambda t: lp.keys(t, tilt_k), 1.3, 0.55)
    # ears: twitches (impulse -> fast spring) + turn towards the look direction
    flick_R = lp.spring(lambda t: 26 * lp.bump(t, 1.05, 0.16, 0.6) + 20 * lp.bump(t, 6.15, 0.14, 0.6), 4.5, 0.3)
    flick_L = lp.spring(lambda t: 26 * lp.bump(t, 4.0, 0.16, 0.6) + 18 * lp.bump(t, 6.45, 0.14, 0.6), 4.5, 0.3)
    pin = (lambda t: -10 * lp.bump(t, 4.4, 1.6, 0.5)) if magma else (lambda t: 0.0)
    # tail: wave travelling towards the tip + a lash
    lash_t = 5.3 if not magma else 2.4
    lash = lp.spring(lambda t: lp.bump(t, lash_t, 0.35, 0.6), 2.2, 0.35)

    def torso(t):
        s, r, b = sway(t), rock(t), br(t)
        P = {}
        P["Hips"] = pose(rx=0.7 * r, ry=1.4 * s, rz=-1.6 * s, tx=0.05 * s, ty=-0.03 - 0.012 * r, tz=0.02 * r)
        P["Spine"] = pose(rx=0.6 * b - 0.5 * r, ry=-1.0 * lp.noise(t, [(1, 1.0, -0.08)]), rz=0.9 * s)
        P["Chest"] = pose(rx=1.4 * b + (1.0 if magma else 0.0), ry=-0.8 * s, rz=0.7 * s, ty=0.014 * b)
        base = -4.0 if magma else 0.0
        P["Neck"] = pose(rx=base + 0.4 * pitch(t) - 1.0 * b, ry=0.38 * look_n(t), rz=0.3 * tilt(t))
        P["Head"] = pose(rx=0.6 * pitch(t) - 0.6 * b + (2.0 if magma else 0.0), ry=0.62 * look_h(t), rz=0.7 * tilt(t))
        lk = look_h(t)
        for side, fl, sg in (("R", flick_R, 1), ("L", flick_L, -1)):
            P["Ear_" + side] = pose(rx=-fl(t) + pin(t) + 2.0 * b, ry=-0.35 * lk + sg * 3 * lp.osc(t, 2, 0.1 * sg), rz=sg * (0.25 * fl(t) - 4 * lp.bump(t, 2.8, 1.2)))
        w1 = lp.noise(t, [(2, 1.0, 0.0), (3, 0.35, 0.3)])
        w2 = lp.noise(t, [(2, 1.0, -0.12), (3, 0.35, 0.18)])
        w3 = lp.noise(t, [(2, 1.0, -0.24), (3, 0.35, 0.06)])
        if magma:
            P["Tail1"] = pose(rx=-3 + 3 * b, ry=7 * w1 + 10 * lash(t), rz=2 * w2)
            P["Tail2"] = pose(rx=4 * lp.osc(t, 4, 0.2), ry=11 * w2 + 16 * lash(t - 0.08))
            P["Tail3"] = pose(rx=-4 * lp.osc(t, 4, 0.05), ry=14 * w3 + 22 * lash(t - 0.16))
        else:
            P["Tail1"] = pose(rx=2 * lp.osc(t, 4, 0.1), ry=8 * w1 + 12 * lash(t), rz=2 * w2)
            P["Tail2"] = pose(rx=-3 * lp.osc(t, 4, 0.0), ry=12 * w2 + 20 * lash(t - 0.1))
        return P
    return torso


def idle_mammoth(lp):
    """Mammoth: big slow breathing, rocking from one foot to the other, head nodding, ears fanning (the left one
    slightly late), trunk waving + once per loop it rises to sniff."""
    br = lambda t: lp.osc(t, 3) + 0.3 * lp.osc(t, 6, 0.25)
    sway = lambda t: lp.noise(t, [(1, 1.0, 0.0), (2, 0.25, 0.4)])
    rock = lambda t: lp.noise(t, [(2, 1.0, 0.1), (3, 0.3, 0.55)])
    pitch = lp.spring(lambda t: lp.keys(t, [(0, 0), (1.8, 4), (3.6, -3), (5.6, 3), (7.6, -4), (9.0, 0)]), 0.9, 0.6)
    yaw = lp.spring(lambda t: lp.keys(t, [(0, 0), (1.5, 0), (2.6, 9), (4.4, 9), (5.6, -8), (7.6, -8), (8.8, 0)]), 0.8, 0.65)
    flap_env = lambda t: 0.55 + 0.45 * lp.keys(t, [(0, 0), (2.0, 1), (3.5, 0.2), (6.5, 0.4), (8.0, 1), (9.2, 0)])
    flap = lambda t, d: (12 * (0.5 + 0.5 * lp.osc(t - d, 5)) + 6 * lp.bump(t - d, 3.3, 0.5)) * flap_env(t - d)
    flap_R = lp.spring(lambda t: flap(t, 0.0), 2.0, 0.45)
    flap_L = lp.spring(lambda t: flap(t, 0.09), 2.0, 0.45)
    sniff = lp.spring(lambda t: lp.bump(t, 5.6, 2.6, 0.7), 0.9, 0.7)

    def torso(t):
        s, r, b = sway(t), rock(t), br(t)
        P = {}
        P["Hips"] = pose(rx=0.5 * r, ry=1.2 * s, rz=-1.8 * s, tx=0.06 * s, ty=-0.045 - 0.01 * r)
        P["Spine"] = pose(rx=0.5 * b - 0.4 * r, ry=-0.8 * lp.noise(t, [(1, 1.0, -0.07)]), rz=0.9 * s)
        P["Chest"] = pose(rx=1.2 * b, ry=-0.6 * s, rz=0.8 * s, ty=0.02 * b)
        P["Neck"] = pose(rx=0.35 * pitch(t) - 0.8 * b, ry=0.4 * yaw(t))
        P["Head"] = pose(rx=0.65 * pitch(t) - 0.4 * b + 2.0 * sniff(t), ry=0.6 * yaw(t), rz=1.5 * lp.osc(t, 1, 0.3))
        P["Ear_R"] = pose(ry=flap_R(t), rz=-3 * lp.osc(t, 5))
        P["Ear_L"] = pose(ry=-flap_L(t), rz=3 * lp.osc(t, 5, -0.03))
        sn = sniff(t)
        sw = [lp.noise(t, [(2, 1.0, -0.1 * i), (3, 0.3, 0.2 - 0.1 * i)]) for i in range(4)]
        yw = [lp.noise(t, [(1, 1.0, -0.08 * i), (4, 0.2, 0.1 * i)]) for i in range(4)]
        amp = [3, 5, 7, 9]
        lift = [4, 10, 17, 24]
        for i in range(4):
            P["Trunk%d" % (i + 1)] = pose(rx=amp[i] * sw[i] + lift[i] * sn, ry=(3 + 1.5 * i) * yw[i], rz=1.5 * sw[i])
        return P
    return torso


# ====================================================================== computation
# ID: (rig function, legs solved by IK, loop length in seconds, idle function)
PETS_CFG = {
    "SMILODON": (rig_smilodon, LEGS_CAT, 8.0, lambda lp: idle_cat(lp, False)),
    "MAGMA_SMILODON": (rig_magma_smilodon, LEGS_CAT, 8.0, lambda lp: idle_cat(lp, True)),
    "MAMMOTH": (rig_mammoth, LEGS_MAM, 10.0, idle_mammoth),
}

PALETTE = [[230, 25, 75], [60, 180, 75], [255, 225, 25], [0, 130, 200], [245, 130, 48], [145, 30, 180], [70, 240, 240],
           [240, 50, 230], [210, 245, 60], [250, 190, 212], [0, 128, 128], [220, 190, 255], [170, 110, 40], [255, 250, 200],
           [128, 0, 0], [170, 255, 195], [128, 128, 0], [255, 215, 180], [0, 0, 128], [128, 128, 128], [255, 255, 255],
           [0, 0, 0], [100, 255, 100], [255, 100, 100]]


def run(pid, pets_dir, out_root):
    rig_fn, legs, L, idle_fn = PETS_CFG[pid]
    out = os.path.join(out_root, pid)
    os.makedirs(out, exist_ok=True)
    pet = json.load(open(os.path.join(pets_dir, pid + ".json")))
    FORCES.clear()
    LOCKS.clear()
    bones, locks = rig_fn()
    data, dom = PR.build(pet, bones, locks, forces=list(FORCES))
    rid = pid + "_RIG"
    data["name"] = rid
    json.dump(data, open(os.path.join(pets_dir, rid + ".json"), "w"))
    json.dump({"Body": dom["Body"], "palette": PALETTE, "names": [b["name"] for b in bones]},
              open(os.path.join(out, "dominant_bones.json"), "w"))
    rig = PR.Rig(data)

    lp = PR.Loop(L)
    torso = idle_fn(lp)
    n = int(round(L * FPS))
    frames, gaps = [], []
    for k in range(n + 1):
        t = k / FPS
        P = torso(t)
        W = rig.world(P)
        for up, lo, ft, bend in legs:
            gaps.append(PR.ik_leg(rig, P, W, up, lo, ft, rig.pos[ft], bend))
        frames.append(P)

    # ---- checks: planted feet, ground, stretching
    V0, Wm = rig.meshes["Body"]
    names = rig.bones
    feet = [rig.index[l[2]] for l in legs]
    footv = Wm[:, feet].sum(1) > 0.95
    F = np.array(data["meshes"]["Body"]["faces"])
    E = np.unique(np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0)
    l0 = np.linalg.norm(V0[E[:, 0]] - V0[E[:, 1]], axis=1) + 1e-9
    allV, allE = [], []
    drift, low, stretch = 0.0, 0.0, []
    for P in frames:
        Vd = rig.skin(P)
        allV.append(Vd.astype(np.float32))
        drift = max(drift, np.linalg.norm(Vd[footv] - V0[footv], axis=1).max())
        low = min(low, Vd[:, 1].min())
        ratio = np.linalg.norm(Vd[E[:, 0]] - Vd[E[:, 1]], axis=1) / l0
        stretch.append(np.abs(ratio - 1).max())
        if "Eyes" in rig.meshes:
            allE.append(rig.skin(P, "Eyes").astype(np.float32))
    seam = np.abs(allV[0] - allV[-1]).max()
    print("%s: %d frames, %.1f s | feet: max slide %.4f studs | lowest point %.3f | "
          "max edge stretch %.1f %% | loop seam %.5f | max IK gap %.4f"
          % (pid, len(frames), L, drift, low, 100 * max(stretch), seam, max(abs(g) for g in gaps)))
    np.savez_compressed(os.path.join(out, "frames.npz"), Body=np.stack(allV), **({"Eyes": np.stack(allE)} if allE else {}))
    clip = PR.export_clip(rig, "Idle", L, frames, FPS, priority="Idle", bones=[b for b in names])
    json.dump({"pet": rid, "clips": {"Idle": clip}}, open(os.path.join(pets_dir, rid + "_clips.json"), "w"))
    print("   ->", rid + ".json", rid + "_clips.json", "| bones:", len(names))


if __name__ == "__main__":
    pets_dir, out_root = sys.argv[1], sys.argv[2]
    which = sys.argv[3] if len(sys.argv) > 3 else "all"
    for pid in (PETS_CFG if which == "all" else [which]):
        run(pid, pets_dir, out_root)
