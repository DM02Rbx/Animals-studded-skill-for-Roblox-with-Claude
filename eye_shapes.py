# Eyes, step 2 (python + OpenCV): in the projection of the Meshy paint (eye_zone.npz), finds the eye almond
# (black outline + iris), the iris and the pupil, smooths their outlines, and picks the low poly faces that form
# the "Eyes" piece (faces covered by the eye). Writes <output>.json + a preview (<output>_preview.png).
# python eye_shapes.py <eye_zone.npz> <output.json> [min_coverage=0.12]
# Environment options:
#   EYE_DARK     threshold of "black" (default 95; 45 when dark stripes touch the eye)
#   EYE_MODE     white = eye with a WHITE background (black almond, white of the eye, black pupil) instead of a
#                yellow iris (e.g. a mammoth)
#   EYE_HUE      "r,g,b;tol": iris = pixels close to this colour (glowing red, green, cyan eyes...)
#   EYE_NOPUPIL  1 = solid glowing eye, no pupil (also automatic when no pupil is found)
#   EYE_BOX      "x0,y0,x1,y1" (fractions of the zone image): the eye is only searched inside this frame
#                (when the skin has the colour of the iris)
import sys, json, os
import numpy as np
import cv2

z = np.load(sys.argv[1])
out = sys.argv[2]
CMIN = float(sys.argv[3]) if len(sys.argv) > 3 else 0.12
img = (np.clip(z["meshy"], 0, 1) * 255).astype(np.uint8)
fid = z["fid"]
W = img.shape[0]
R, G, B = (img[:, :, i].astype(float) for i in range(3))
mx = img.max(2).astype(float)
dark = mx < float(os.environ.get("EYE_DARK", "95"))
if os.environ.get("EYE_MODE") == "white":
    yellow = (img.min(2) > 175) & ((mx - img.min(2)) < 50) & ~dark
elif os.environ.get("EYE_HUE"):
    _c, _t = os.environ["EYE_HUE"].split(";")
    _c = np.array([float(x) for x in _c.split(",")])
    yellow = (np.abs(img.astype(float) - _c).max(2) < float(_t)) & ~dark
else:
    yellow = (R > 150) & (G > R * 0.72) & (B < G * 0.75) & ~dark
eye = (dark | yellow).astype(np.uint8)
if os.environ.get("EYE_BOX"):
    _b = [float(x) for x in os.environ["EYE_BOX"].split(",")]
    _m = np.zeros_like(eye); _m[int(_b[1] * W):int(_b[3] * W), int(_b[0] * W):int(_b[2] * W)] = 1
    eye &= _m; yellow = yellow & (_m > 0); dark = dark & (_m > 0)
k = lambda r: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
eye = cv2.morphologyEx(eye, cv2.MORPH_OPEN, k(2))
eye = cv2.morphologyEx(eye, cv2.MORPH_CLOSE, k(4))
nl, lab, st, cen = cv2.connectedComponentsWithStats(eye)
c0 = np.array([W / 2, W / 2])
best = min(range(1, nl), key=lambda i: np.linalg.norm(cen[i] - c0) - st[i, cv2.CC_STAT_AREA] ** 0.5)
eye = (lab == best).astype(np.uint8)


def fill_holes(m):
    ff = np.pad(m, 1).astype(np.uint8) * 255          # empty border: the fill always starts from the background
    msk = np.zeros((ff.shape[0] + 2, ff.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, msk, (0, 0), 255)
    return ((m > 0) | (ff[1:-1, 1:-1] == 0)).astype(np.uint8)


def smooth(m, r):
    b = cv2.GaussianBlur(m.astype(np.float32), (0, 0), r)
    return (b > 0.5).astype(np.uint8)


# almond = convex hull of the biggest blob (thin attached strokes, brow shadow, are removed)
eye = cv2.morphologyEx(eye, cv2.MORPH_OPEN, k(5))
nl, lab, st, _ = cv2.connectedComponentsWithStats(eye)
eye = (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
ec, _ = cv2.findContours(eye, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
eye = np.zeros_like(eye)
cv2.fillPoly(eye, [cv2.convexHull(max(ec, key=cv2.contourArea))], 1)
eye = smooth(eye, 3)
iris = (yellow & (eye > 0)).astype(np.uint8)
iris = cv2.morphologyEx(iris, cv2.MORPH_CLOSE, k(3))
nl, lab, st, _ = cv2.connectedComponentsWithStats(iris)
iris = (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
iris_full = smooth(fill_holes(cv2.morphologyEx(iris, cv2.MORPH_CLOSE, k(8))), 2.5)
# pupil: black inside the convex hull of the iris (it often touches the upper eyelid)
ic, _ = cv2.findContours(iris, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
hull = np.zeros_like(iris)
cv2.fillPoly(hull, [cv2.convexHull(max(ic, key=cv2.contourArea))], 1)
pupil = ((hull > 0) & dark).astype(np.uint8)
pupil = cv2.morphologyEx(pupil, cv2.MORPH_OPEN, k(3))
nl, lab, st, _ = cv2.connectedComponentsWithStats(pupil)
NOPUP = os.environ.get("EYE_NOPUPIL") == "1" or nl < 2
pupil = np.zeros_like(pupil) if NOPUP else (lab == 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])).astype(np.uint8)
iris_full = smooth(((iris_full > 0) | (pupil > 0)).astype(np.uint8), 1.5)


def contour(m, eps):
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    c = cv2.approxPolyDP(c, eps, True)[:, 0, :]
    return (c / W).tolist()


if NOPUP:
    _m = cv2.moments(iris_full)
    px, py, pw, ph, pa = _m["m10"] / _m["m00"], _m["m01"] / _m["m00"], 0.0, 0.0, 0.0
else:
    pc, _ = cv2.findContours(pupil, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    (px, py), (pw, ph), pa = cv2.fitEllipse(max(pc, key=cv2.contourArea))
shapes = {"almond": contour(eye, 0.6), "iris": contour(iris_full, 0.6),
          "pupil": {"c": [px / W, py / W], "size": [pw / W, ph / W], "angle": pa}}
print("ALMOND", int(eye.sum()), "px ; IRIS", int(iris_full.sum()), "px ; PUPIL", int(pupil.sum()), "px",
      "ellipse", [round(px), round(py)], [round(pw), round(ph)], round(pa))
# faces of the piece: share of their visible surface covered by the almond (grown by 3 px)
eyed = cv2.dilate(eye, k(3)) > 0
sel = []
for f in np.unique(fid[fid >= 0]):
    m = fid == f
    cov = (m & eyed).sum() / m.sum()
    if cov >= CMIN:
        sel.append(int(f))
print("FACES", len(sel), sel)
json.dump({"faces": sel, "shapes": shapes, "center": z["center"].tolist(), "n": z["n"].tolist(),
           "U": z["U"].tolist(), "V": z["V"].tolist(), "S": float(z["S"])}, open(out, "w"))
# preview: Meshy paint | shapes | selected faces
pv = img.copy()
sh = np.full_like(img, 230)
sh[eye > 0] = (30, 24, 22)
sh[iris_full > 0] = (240, 180, 60)
sh[pupil > 0] = (0, 0, 0)
fv = img.copy() // 3
for f in sel:
    fv[fid == f] = img[fid == f]
edges = cv2.Canny((fid * 7 % 255).astype(np.uint8), 1, 1) > 0
fv[edges] = (0, 200, 255)
cv2.imwrite(out.replace(".json", "_preview.png"),
            cv2.cvtColor(np.concatenate([pv, sh, fv], 1), cv2.COLOR_RGB2BGR))
