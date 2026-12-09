# Prepares the views of a reference sheet for Meshy (image -> 3D):
# background removed (flood fill from the borders + largest component), "de-studding"
# (the studs on the sheet are painted on: small bumps are flattened while edges are kept),
# upscaling and square framing on a transparent background.
# Usage: python prep_studded_views.py <views_dir> <name1> [name2 ...]
#   reads <dir>/raw_<name>.png, writes <dir>/smooth_<name>.png and <dir>/sharp_<name>.png (no smoothing)
import sys, os
import cv2
import numpy as np

d = sys.argv[1]
names = sys.argv[2:]
UP = 4            # upscaling before smoothing
SIDE = 1024       # side of the final image
MARGIN = 0.08


def fg_mask(img):
    h, w = img.shape[:2]
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    border = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(lab - bg, axis=2)
    near = (dist < 18).astype(np.uint8)
    # background = pixels close to the background colour AND connected to the border
    n, lbl = cv2.connectedComponents(near)
    edge = set(np.unique(np.concatenate([lbl[0], lbl[-1], lbl[:, 0], lbl[:, -1]]))) - {0}
    bgm = np.isin(lbl, list(edge))
    fg = (~bgm).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lbl, st, _ = cv2.connectedComponentsWithStats(fg)
    if n > 1:
        big = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        fg = (lbl == big).astype(np.uint8)
    # inner holes: background seen between the legs (large, background colour) = removed;
    # small holes (nostril, pupil, mouth) = kept in the subject
    ff = fg.copy()
    m = np.zeros((h + 2, w + 2), np.uint8)
    cv2.floodFill(ff, m, (0, 0), 1)
    holes = (ff == 0)
    fg[holes] = 1
    n, lbl, st, _ = cv2.connectedComponentsWithStats(near)
    lim = 0.004 * h * w
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] > lim:
            fg[lbl == i] = 0
    return fg


def destud(img):
    out = cv2.pyrMeanShiftFiltering(img, sp=10, sr=22)
    out = cv2.medianBlur(out, 9)
    out = cv2.bilateralFilter(out, 9, 30, 9)
    return out


def frame(img, mask):
    ys, xs = np.where(mask > 0)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rgba = np.dstack([img, (mask * 255).astype(np.uint8)])[y0:y1, x0:x1]
    h, w = rgba.shape[:2]
    s = (SIDE * (1 - 2 * MARGIN)) / max(h, w)
    rgba = cv2.resize(rgba, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_LANCZOS4)
    canvas = np.zeros((SIDE, SIDE, 4), np.uint8)
    h, w = rgba.shape[:2]
    oy, ox = (SIDE - h) // 2, (SIDE - w) // 2
    canvas[oy:oy + h, ox:ox + w] = rgba
    return canvas


for n in names:
    src = cv2.imread(os.path.join(d, f"raw_{n}.png"))
    big = cv2.resize(src, None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC)
    mask = fg_mask(big)
    mask = cv2.erode(mask, np.ones((3, 3), np.uint8))
    cv2.imwrite(os.path.join(d, f"sharp_{n}.png"), frame(big, mask))
    cv2.imwrite(os.path.join(d, f"smooth_{n}.png"), frame(destud(big), mask))
    print(n, "ok", int(mask.sum()))
