# Eyes, step 4: draws the eye texture in GIMP (Script-Fu, headless), from the shapes found in the Meshy paint
# (eye_shapes.json) and the UV triangles of the piece (<name>_eyes_tris.json).
# python eye_gimp.py <eye_shapes.json> <eyes_tris.json> <palette.json> <output.png> [size=512]
# Layers: background = colour of each face (outside the eye); black almond; iris = circle under the eyelid, radial
# gradient yellow -> orange, shrunk inside the almond; black pupil; white highlight.
# GIMP 2.10 console executable: environment variable GIMP_EXE (default "gimp-console-2.10", must be on the PATH).
# Environment options:
#   EYE_IRIS        "r,g,b;r,g,b" (centre ; edge) for another iris colour (white eye: "255,255,252;232,228,220")
#   EYE_CLASSES     palette classes drawn as eyelid black (default dark,yellow)
#   EYE_IRIS_SHAPE  shape = the iris keeps the shape found on Meshy (slit glowing eye) instead of a circle
# Drawing colours: LID, IRIS_C, IRIS_B, PUPIL below, to adapt to each pet.
import json, sys, os, subprocess
import numpy as np

fo = json.load(open(sys.argv[1]))
tris = json.load(open(sys.argv[2]))["tris"]
pal = json.load(open(sys.argv[3], encoding="utf-8"))
out = sys.argv[4].replace("\\", "/")
W = int(sys.argv[5]) if len(sys.argv) > 5 else 512
GIMP = os.environ.get("GIMP_EXE", "gimp-console-2.10")
LID = (30, 23, 21)
IRIS_C, IRIS_B = (255, 216, 84), (236, 138, 30)
if os.environ.get("EYE_IRIS"):
    IRIS_C, IRIS_B = (tuple(int(x) for x in p.split(",")) for p in os.environ["EYE_IRIS"].split(";"))
EYE_CLS = tuple(os.environ.get("EYE_CLASSES", "dark,yellow").split(","))
PUPIL = (14, 10, 10)
MARGIN = round(W * 0.022)        # black border between the iris and the edge of the almond

rgb_of = lambda k: tuple((pal[k]["rgb"] if isinstance(pal[k], dict) else pal[k]))
eye = np.array(fo["shapes"]["almond"]) * W
iris = np.array(fo["shapes"]["iris"]) * W
pc = np.array(fo["shapes"]["pupil"]["c"]) * W
ps = np.array(fo["shapes"]["pupil"]["size"]) * W
# iris: circle as wide as the Meshy iris, resting on its bottom (the top is cut by the eyelid)
x0, x1 = iris[:, 0].min(), iris[:, 0].max()
r_i = (x1 - x0) / 2
ci = np.array([(x0 + x1) / 2, iris[:, 1].max() - r_i])
circle = np.array([[ci[0] + r_i * np.cos(t), ci[1] + r_i * np.sin(t)] for t in np.linspace(0, 2 * np.pi, 72, endpoint=False)])
rp = float(ps.mean()) / 2 * 1.05
if os.environ.get("EYE_IRIS_SHAPE") == "shape":
    circle = iris
print("IRIS centre", ci.round(1), "radius", round(r_i, 1), "; PUPIL", pc.round(1), "radius", round(rp, 1))


def vec(p):
    return "(vector " + " ".join("%.2f" % v for v in np.asarray(p, float).ravel()) + ")"


def col(c):
    return "'(%d %d %d)" % tuple(c)


lines = [f'''(let* ((image (car (gimp-image-new {W} {W} RGB)))
       (layer (car (gimp-layer-new image {W} {W} RGB-IMAGE "eye" 100 LAYER-MODE-NORMAL))))
  (gimp-image-insert-layer image layer 0 0)
  (gimp-context-set-antialias TRUE)
  (gimp-context-set-feather FALSE)
  (gimp-context-set-foreground {col(LID)})
  (gimp-drawable-fill layer FILL-FOREGROUND)''']
# background: each face in its colour (grown by 2 px: no seam when the texture is filtered)
for t in tris:
    c = LID if t["c"] in EYE_CLS else rgb_of(t["c"])
    p = np.array(t["uv"]) * W
    lines.append(f'''  (gimp-image-select-polygon image CHANNEL-OP-REPLACE 6 {vec(p)})
  (gimp-selection-grow image 2)
  (gimp-context-set-foreground {col(c)})
  (gimp-drawable-edit-fill layer FILL-FOREGROUND)''')
# careful: with an EMPTY selection GIMP fills the WHOLE layer, hence the emptiness checks below
PUP_BLOCK = (f'''    (let ((ir (car (gimp-selection-save image))))
      ; pupil
      (gimp-image-select-ellipse image CHANNEL-OP-REPLACE {pc[0] - rp:.1f} {pc[1] - rp:.1f} {2 * rp:.1f} {2 * rp:.1f})
      (gimp-image-select-item image CHANNEL-OP-INTERSECT ir)
      (gimp-context-set-foreground {col(PUPIL)})
      (if (= 0 (car (gimp-selection-is-empty image))) (gimp-drawable-edit-fill layer FILL-FOREGROUND))
      ; highlight (top, back side of the eye)
      (gimp-image-select-ellipse image CHANNEL-OP-REPLACE {pc[0] - rp * 0.78:.1f} {pc[1] - rp * 0.8:.1f} {rp * 0.62:.1f} {rp * 0.62:.1f})
      (gimp-image-select-item image CHANNEL-OP-INTERSECT ir)
      (gimp-context-set-foreground '(255 255 255))
      (if (= 0 (car (gimp-selection-is-empty image))) (gimp-drawable-edit-fill layer FILL-FOREGROUND))))''' if rp > 0.5 else "    (gimp-selection-none image))")
lines.append(f'''  ; almond
  (gimp-image-select-polygon image CHANNEL-OP-REPLACE {eye.size} {vec(eye)})
  (gimp-context-set-foreground {col(LID)})
  (gimp-drawable-edit-fill layer FILL-FOREGROUND)
  ; iris: circle  AND  shrunk almond
  (gimp-selection-shrink image {MARGIN})
  (let ((am (car (gimp-selection-save image))))
    (gimp-image-select-polygon image CHANNEL-OP-REPLACE {circle.size} {vec(circle)})
    (gimp-image-select-item image CHANNEL-OP-INTERSECT am)
    (gimp-context-set-foreground {col(IRIS_C)})
    (gimp-context-set-background {col(IRIS_B)})
    (gimp-context-set-gradient-fg-bg-rgb)
    (gimp-drawable-edit-gradient-fill layer GRADIENT-RADIAL 0 FALSE 1 0 TRUE {pc[0]:.1f} {pc[1]:.1f} {pc[0] + r_i * 1.15:.1f} {pc[1]:.1f})
{PUP_BLOCK}
  (gimp-selection-none image)
  (gimp-file-save RUN-NONINTERACTIVE image layer "{out}" "{out}")
  (gimp-image-delete image))''')
scm = "\n".join(lines)
open(os.path.splitext(out)[0] + ".scm", "w", encoding="utf-8").write(scm)
r = subprocess.run([GIMP, "-i", "-b", scm, "-b", "(gimp-quit 0)"], capture_output=True, text=True, timeout=300)
err = [l for l in (r.stdout + r.stderr).splitlines() if "rror" in l or "rreur" in l]
print("\n".join(err[:6]))
print("WRITTEN", out, os.path.exists(out))
