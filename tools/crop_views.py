# Crops the views of a reference sheet (single image) into 1024 px square images for Meshy (image -> 3D).
# Low poly sheet WITHOUT studs: no background removal, the sheet's background colour is kept around each view.
# (Sheet with painted-on studs: run prep_studded_views.py afterwards.)
# python crop_views.py <sheet.(png|webp)> <views_dir> <view_boxes.json>
# view_boxes.json: { "background": [x, y],              pixel used as the background colour (empty area of the sheet)
#                    "erase": [[x0, y0, x1, y1], ...],  areas painted with the background before cropping (titles, lines)
#                    "views": { "front": [x0, y0, x1, y1], "left": [...], "back": [...], "right": [...], "hero34": [...] } }
# Writes <dir>/<view>.png (square, 10 % margin) and <dir>/_check.png (all views side by side).
import sys, os, json
from PIL import Image, ImageDraw

src, out, cfg = sys.argv[1], sys.argv[2], json.load(open(sys.argv[3], encoding="utf-8"))
os.makedirs(out, exist_ok=True)
im = Image.open(src).convert("RGB")
bg = im.getpixel(tuple(cfg.get("background", [5, 5])))
d = ImageDraw.Draw(im)
for r in cfg.get("erase", []):
    d.rectangle(tuple(r), fill=bg)
row = []
for k, b in cfg["views"].items():
    c = im.crop(tuple(b))
    w, h = c.size
    s = int(max(w, h) * 1.1)
    sq = Image.new("RGB", (s, s), bg)
    sq.paste(c, ((s - w) // 2, (s - h) // 2))
    sq = sq.resize((1024, 1024), Image.LANCZOS)
    sq.save(os.path.join(out, k + ".png"))
    row.append(sq.resize((300, 300)))
    print("VIEW", k, b, "->", os.path.join(out, k + ".png"))
sh = Image.new("RGB", (300 * len(row), 300))
for i, r in enumerate(row):
    sh.paste(r, (i * 300, 0))
sh.save(os.path.join(out, "_check.png"))
print("BACKGROUND", bg)
