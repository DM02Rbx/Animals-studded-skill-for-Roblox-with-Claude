# Low poly pet kit: from a reference sheet to an animated Roblox pet

Scripts and a Claude Code skill to turn a low poly **reference sheet** (front / side / back / 3/4 views of a
creature) into a clean low poly pet in Roblox, then give it a skeleton and a "living" idle animation.

Pipeline:

1. crop the views of the sheet;
2. Meshy multi-view image-to-3D (API);
3. low poly reduction + recolouring with a small palette (Blender);
4. perfect symmetry + colour cleanup;
5. eyes redrawn in GIMP on a smooth textured piece;
6. small manual touch-ups;
7. export + upload to Roblox Studio (EditableMesh / CreateAssetAsync, per-face colours, bones);
8. skeleton with geodesic skin weights + seamless idle loop (feet planted by IK, springy neck / head / ears / tail),
   uploaded as a KeyframeSequence.

Budget: ≤ 4,000 triangles per pet. The model stays smooth: surface patterns such as studs come from a
MaterialVariant in Roblox, never from the mesh.

## Contents

| Folder | What |
|---|---|
| `skills/lowpoly-pet-from-sheet/SKILL.md` | The step-by-step guide. Copy the folder into `.claude/skills/` of your project to use it as a Claude Code skill, or just read it. |
| `tools/` | Python and Blender scripts (each one documents its arguments in its header). |
| `animation/` | `rig_idle.py` (skeletons + idles, 3 worked examples: feline, magma feline, mammoth), `render_idle.py` (Blender preview), `make_video.sh` (ffmpeg). |
| `roblox/` | `import_pet.luau` (mesh upload + test bench), `import_anim.luau` (animation upload + bench), `place_idle_pet.luau` (places a rigged pet that plays its idle). |
| `references/` | 15 low poly reference sheets (`sheet.webp`) with their crop boxes (`view_boxes.json`). |
| `examples/smilodon/` | Meshy request, palettes (Meshy classes and final colours), touch-ups: a complete worked example. |

The rigs in `animation/rig_idle.py` were placed on the joints of the author's own Meshy results: your Meshy output
will differ, so move the joints onto your model (`tools/grid_views.py` draws the model with a studs grid).

## Requirements

- Blender 5.x
- Python 3 with `numpy`, `scipy`, `opencv-python`, `pillow`, `matplotlib`
- GIMP 2.10 (console executable on the PATH, or set `GIMP_EXE`)
- A Meshy API key (paid: about 45 credits per multi-view task) in `MESHY_API_KEY` or `~/.meshy/api_key.txt`
- ffmpeg (preview videos)
- Roblox Studio with "Allow HTTP Requests" turned on (the Luau scripts fetch the JSON from a local
  `python -m http.server`)

## Quick start (Smilodon example)

```
python tools/crop_views.py references/smilodon/sheet.webp references/smilodon/views references/smilodon/view_boxes.json
cd examples/smilodon
python ../../tools/meshy_img3d.py balance
python ../../tools/meshy_img3d.py launch meshy_config.json .
python ../../tools/meshy_img3d.py follow meshy_config.json .
```
Then follow `skills/lowpoly-pet-from-sheet/SKILL.md` from step 3.

