---
name: lowpoly-pet-from-sheet
description: Full pipeline "reference sheet -> low poly pet in Roblox" - crop the views of the sheet, Meshy multi-view image-to-3D, low poly reduction with palette recolouring in Blender, perfect symmetry, colour cleanup, eyes redrawn in GIMP on a smooth textured piece, small manual touch-ups, upload to Roblox Studio, then a skeleton + "living" idle animation (planted feet, springy secondary motion). Use it whenever the user gives a low poly reference sheet of a creature to turn into a model, or asks to touch up a pet made by this pipeline.
---

# Low poly pet: from the reference sheet to Roblox

Everything is done by script, without any UI. The kit folder is called `K` below (the folder that contains
`tools/`, `animation/`, `roblox/`, `references/`, `examples/`). Every script documents its arguments in its
header: read it before using it.

## Rules (learned the hard way)

- **Same model as the sheet, 100 %**: never "fix" the shape Meshy gives. Reduce, recolour, symmetrise, that's all.
- **Smooth model**: studs (or any surface pattern) are never modelled. In Roblox they come from a
  `MaterialVariant` put on the `Body` mesh (Roblox applies the material from world space, it ignores the UVs, and
  a pet scaled x2 keeps studs of the same size).
- **≤ 4,000 triangles** in total (body + eyes). Colours **per facet**, stored in the mesh (vertex/face colours).
  Never put a `TextureID` on the body: it hides the MaterialVariant. Only the small smooth pieces (Eyes, Mouth)
  are textured.
- **A requested touch-up = only what was requested.** Start from the last approved version, change the minimum
  (often a few faces), show before / after. Example: "fill the inside of the ear" meant turning ONE triangle
  cream; filling the whole hollow was rejected.
- **You cannot see the Roblox render.** The user judges in Studio. You check with Blender renders (`CULL=1` to see
  like Roblox, which hides back faces).
- Coloured ambient light in the game shifts light colours (a pinkish ambient turns cream / ivory pink): push
  light colours slightly the other way in the final palette.
- One version per folder (`lowpoly/`, `v2/`, `v3/`, ...): never overwrite an approved version.

## Requirements

- Blender 5.x (`B="<path to blender>"`, always `"$B" -b --factory-startup ...`).
- Python 3 with numpy, scipy, opencv-python, pillow, matplotlib.
- GIMP 2.10 (console executable on the PATH, or `GIMP_EXE=<path>`). With a non-English GIMP, gradient names are
  translated: the tools use `gimp-context-set-gradient-fg-bg-rgb`, keep it that way.
- A Meshy API key: environment variable `MESHY_API_KEY` or the file `~/.meshy/api_key.txt` (never inside the
  project, never in the chat).
- ffmpeg (preview videos), Roblox Studio with "Allow HTTP Requests" turned on (Game Settings > Security).
- Windows: `PYTHONIOENCODING=utf-8` for the Python scripts that print a lot.

## Tools

| Step | Tool |
|---|---|
| Crop the views | `K/tools/crop_views.py` (sheet with painted-on studs: `prep_studded_views.py` afterwards) |
| Meshy image -> 3D | `K/tools/meshy_img3d.py` (`balance`, `launch`, `follow`) |
| Check the Meshy result | `K/tools/render_glb_views.py` |
| Reduction + recolouring | `K/tools/lowpoly_recolor.py` |
| Symmetry + colour cleanup | `K/tools/lowpoly_finish.py` |
| Eyes | `eye_side_view.py` (optional) -> `eye_zone.py` -> `eye_shapes.py` (python + OpenCV) -> `eye_split.py` -> `eye_gimp.py` |
| Manual touch-ups | `visible_faces.py` (find the face) + `recolor_faces.py` |
| Asymmetric face fix | `head_symmetry.py` |
| Visual checks | `render_zoom.py` (views + close-ups), `render_wire.py` (wireframe, `CULL=1`) |
| Export | `blend_to_pet_json.py` -> `K/roblox/import_pet.luau` |
| Animation | `K/tools/pet_rig.py` (library), `K/animation/rig_idle.py`, `render_idle.py`, `make_video.sh`, `grid_views.py`, `K/roblox/import_anim.luau`, `K/roblox/place_idle_pet.luau` |

Complete example to copy (Smilodon): `K/references/smilodon/view_boxes.json`, `K/examples/smilodon/meshy_config.json`,
`palette_lowpoly.json` (Meshy classes), `palette_final.json` (final colours), `touchups.json`.

## Steps

Per pet: the sheet in `K/references/<pet>/`, the work in `M = <work>/<pet>/` (`lowpoly/`, `v2/` finished,
`v3/` with eyes, `v4/` touch-ups..., `renders/`).

### 1. Crop the views of the sheet
Find the box of each view on the sheet (front, left, back, right, 3/4 "hero"), and the title areas to erase, in a
`view_boxes.json` (`background` = a pixel of empty background, `erase` = rectangles painted with it, `views`). Then:
```
python K/tools/crop_views.py <sheet> K/references/<pet>/views <view_boxes.json>
```
Look at `views/_check.png` AND at each view full size: **the WHOLE animal in each frame** (top of the mane,
horns, tail, feet; a 3/4 view with the top of the skull cut off means a paid Meshy run to redo), and nothing else
inside (bits of the neighbouring views, title lines).

### 2. Meshy multi-view (paid: about 45 credits per task)
**Tell the user the cost and the balance (`meshy_img3d.py balance`) before launching.** Views: **front, left,
back, 3/4** (this combination beat front / left / back / right). Request body: the one of
`examples/smilodon/meshy_config.json` (`geometry_resolution 2k`, `should_texture`, `texture_resolution 2k`,
`add_low_poly`, `multi_view_thumbnails`).
```
cd M && python K/tools/meshy_img3d.py launch meshy_config.json . && python K/tools/meshy_img3d.py follow meshy_config.json .
```
Render the GLB from the angles of the sheet (`render_glb_views.py <glb> <renders> <prefix> 0 eevee`) and compare
side by side with the views.

### 3. Reduce and recolour
Palette (`lowpoly/palette.json`): one entry per colour of the sheet, `rgb` = colour of the sheet, `src` = colours
as they appear in the Meshy texture (measure them), `protected: true` for small classes (black of the eyes, iris),
`zone` / `rule` for a colour too close to another one (yellow iris vs orange fur). Class order matters (indices).
```
"$B" -b --factory-startup -P K/tools/lowpoly_recolor.py -- <meshy.glb> M/lowpoly <name> 4000 M/lowpoly/palette.json 0
```
Thin stripes or patterns (golden stripes, mane) erased by the reduction: run again with `1` as the last argument
(keeps colour boundaries) and compare.

### 4. Finishing: perfect symmetry + clean colours
Copy the palette to `v2/palette.json` and adjust the final colours there. Then:
```
SNAP_X=0.006 TARGET_TRIS=3998 "$B" -b --factory-startup M/lowpoly/<name>.blend -P K/tools/lowpoly_finish.py -- M/lowpoly/<name>_colors.json M/v2/palette.json <absolute M/v2> <pet>_v2 auto 12
```
- Cuts at X = 0, keeps the cleanest half, mirrors it, welds the seam (`SYMMETRY` line of the log: triangles and
  vertices on the seam).
- Mandatory check: run again with `DEBUG_CHANGES=1` -> changed faces in magenta. **No stripe or band may
  disappear.** Otherwise lower `SPECK_MAX` / `SPECK2_MAX` / `SPECK2_AREA`.
- Deliberately asymmetric creature (shoulder pad on one side, chain...): `none` instead of `auto` (no cut, no mirror).

### 5. Eyes redrawn in GIMP (smooth textured piece)
```
"$B" -b --factory-startup M/v2/<pet>_v2.blend -P K/tools/eye_zone.py -- <meshy.glb> M/v2/<pet>_v2_colors.json M/v2/eye_zone.npz
python K/tools/eye_shapes.py M/v2/eye_zone.npz M/v2/eye_shapes.json
"$B" -b --factory-startup M/v2/<pet>_v2.blend -P K/tools/eye_split.py -- M/v2/<pet>_v2_colors.json M/v2/eye_shapes.json <absolute M/v3> <pet>_v3
python K/tools/eye_gimp.py M/v2/eye_shapes.json M/v3/<pet>_v3_eyes_tris.json M/v2/palette.json M/v3/<pet>_v3_eyes.png
# run eye_split.py again (same command): it now links the texture <pet>_v3_eyes.png to the Eyes piece
```
- **Pick the eye by hand** when colour detection fails (iris mistaken for golden trims):
  `eye_side_view.py -- <glb> <M/eye_view.png> [YMAX ZMIN]` (side view from +X), read the eye pixel ON THE FULL
  RESOLUTION IMAGE (1024 px: crop it, never read on a thumbnail), then
  `eye_side_view.py -- <glb> --pointer <M/eye_view.json> px py <M/eye_at.json>` and `EYE_AT=<M/eye_at.json>` for
  `eye_zone.py` (`EYE_N=x,y,z` if the normal found looks too much forward).
- `eye_shapes.py` options: `EYE_DARK` (black threshold, default 95; 45 when dark stripes touch the eye),
  `EYE_HUE="r,g,b;tol"` (iris of a given colour: glowing red, green, cyan eyes), `EYE_NOPUPIL=1`,
  `EYE_BOX=x0,y0,x1,y1` (search frame, when the skin has the iris colour).
- `eye_zone.py` options: `EYE_CLASSES` (palette classes of the eye, default `dark,yellow`), `EYE_YMAX` (front part
  of the body where the eye is, default 0.25; 0.45 with tusks), `EYE_ZMIN` (minimum relative height, default 0.645),
  `EYE_ZONE` (zone size, default 0.084; 0.115-0.12 for a whole eye).
- `eye_gimp.py`: `EYE_IRIS="centre;edge"` (iris colours), `EYE_CLASSES` (same as above), `EYE_IRIS_SHAPE=shape`
  (glowing slit eye). Drawing colours at the top of the script (`LID`, `IRIS_C`, `IRIS_B`, `PUPIL`): adapt them to
  the pet. Check the texture: a texture of a single colour = failed drawing.
- WHITE eye background (mammoth): `EYE_CLASSES=dark,white` (eye_zone + eye_gimp), `EYE_MODE=white` (eye_shapes),
  `EYE_IRIS="255,255,252;232,228,220"` (eye_gimp), with `white` / `dark` classes protected and limited to the head
  (`zone`) in the palette.
- Deliberately asymmetric model: `EYE_ASYM=0.03` for `eye_split.py`.
- No visible eye (masked creature): no Eyes piece, export the `v2` version.
- `eye_shapes_preview.png`: almond, iris and pupil must fit the eye painted by Meshy.
- Check: `render_zoom.py` on `M/v3/<pet>_v3.blend` (head close-ups) next to the sheet.

### 6. Touch-ups requested by the user
1. Find the face: `visible_faces.py -- <colors.json> az el cx,cy,cz half_width [colours]` from the angle of the
   user's screenshot, + `CULL=1 render_wire.py` (wireframe). A face lying "in the same plane" as a neighbouring
   area (same normal) is often the culprit.
2. `touchups.json`: `[{"face": 3696, "c": "cream"}]` (or `{"p": [x, y, z], ...}`); the mirror twin follows by itself.
```
"$B" -b --factory-startup M/vN/<pet>_vN.blend -P K/tools/recolor_faces.py -- M/vN/<pet>_vN_colors.json M/v2/palette.json M/vN+1/touchups.json <absolute M/vN+1> <pet>_vN+1
```
3. Before / after render of the same close-up, then upload.

Mouth, fangs and other painted details are risky: show a preview at the game's camera angle and distance before
uploading. A mouth line can use the eye pipeline with `PIECE=Mouth eye_split.py` (smooth textured `Mouth` piece,
exported like `Eyes`). An asymmetric face on a model kept non-symmetric: `head_symmetry.py`.

### 7. Upload to Roblox Studio
```
"$B" -b --factory-startup M/vN/<pet>_vN.blend -P K/tools/blend_to_pet_json.py -- <served>/pets/<ID>.json 4.26 <ID>
cd <served> && python -m http.server 34891 --bind 127.0.0.1     (in the background, stopped at the end)
```
`<served>` = a folder with `import_pet.luau`, `import_anim.luau`, `place_idle_pet.luau` (copied from `K/roblox/`)
and a `pets/` subfolder. 4.26 = height in studs (pick yours). In Studio (command bar or `run_code`):
```lua
_G.PET_ID = "<ID>" ; _G.PET_MODE = "mesh"
loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:34891/import_pet.luau", true))()
```
Ids are stored as attributes of `ServerStorage.PetAssets` (`<ID>_Body`, `<ID>_Eyes`, `<ID>_Eyes_Tex`). Build it
on a test plate: `_G.PET_MODE = "bench"`, `_G.PET_SCALES = { 1 }` (optional `_G.PET_MATERIAL_VARIANT = "<name>"`
for the studs). Body = Plastic (+ MaterialVariant); Eyes = SmoothPlastic + `TextureID`, welded to the body;
black Highlight outline. To replace a pet the user has already placed, rebuild it and copy
`ScaleTo(old:GetScale())` + `PivotTo(old:GetPivot())` instead of rebuilding the bench.

### 8. Animate: skeleton + "living" idle
The model of step 7 has a single `Root` bone (static). To animate it, give it a real skeleton and compute the
animation in Python (numpy + scipy, no Blender), with kinematics identical to Roblox.

1. **Skeleton** (a `rig_<pet>()` function in `animation/rig_idle.py`, copy the closest example: feline, magma
   feline with a 3-bone tail, mammoth with a 4-bone trunk): ordered list, parents first. Each bone =
   `{name, parent, pos, seg | tail, mask, blend}`; `pos` = pivot (Roblox frame of the JSON, head towards -Z,
   ground at y = 0), `seg` = segment used for the distance (body), `mask(V, C)` = allowed zone (boxes, colours:
   `colmask`), `blend` = blend width (studs). `Root` on the ground, `infl = False` (no influence). Right side only
   (`_R`, +X side): `with_mirrors` creates the `_L` bones. Legs: `leg(names, 4 points, parent, radius, ycut, zr)` =
   3 bones (upper, lower, foot), foot forced and sole locked on the foot bone. Read the joint coordinates on the
   grid views of the model: `python K/tools/grid_views.py <pets>/<ID>.json <out.png>` (studs grid; add
   `<ID>_RIG.json` and `dominant_bones.json` once computed to check the bones).
   - Budget: showcase 20-30 bones; in-game pets (several on screen) 15-20 bones, and animate only those close to
     the camera.
   - Weights (`PR.build`): closest bone inside its zone, then a blend along the SURFACE (Dijkstra, never through
     empty space), 4 influences at most (Roblox limit), weights < 3 % removed, `locks` = areas at 100 % on one bone
     (tusks = head), `forces` = bone imposed before the blend. Check: the "vertices dominated per bone" list (no
     empty bone).
2. **Idle** (an `idle_<pet>(lp)` function returning `torso(t) -> poses`): seamless loop of `L` seconds (8 to 10 s).
   `lp.osc`, `lp.noise` (several sines = irregular but looping motion), `lp.bump` (event: ear twitch, tail lash,
   sniff), `lp.keys` (a gaze that settles: [(time, angle)]) fed into `lp.spring(fn, frequency, damping)` (lag +
   slight overshoot: slow neck, head lagging behind). Small angles (breathing 1-2°, hips ≤ 2°, head ≤ 25°). Legs are
   not animated: `ik_leg` solves them every frame so that the feet stay planted.
3. **Compute**: add the pet to `PETS_CFG` (`(rig_fn, legs, duration, idle_fn)`), then
   `python K/animation/rig_idle.py <served>/pets <work>/anim <ID>`. Writes `<ID>_RIG.json` (+ bones and weights) and
   `<ID>_RIG_clips.json`. Checks in the log: foot slide ≈ 0 (< 0.005 stud), lowest point ≥ -0.02, max edge
   stretch (the examples give 58-67 %, on a few tiny edges: judge on the preview), loop seam 0, IK gap ≈ 0.
4. **Preview** (show it before any upload): `"$B" -b --factory-startup -P K/animation/render_idle.py --
   <abs>/pets/<ID>_RIG.json <abs>/anim/<ID>/frames.npz <abs>/anim/<ID>/img34 35 16 640` (ABSOLUTE paths), a 2nd
   view from the back (`imgBack`, azimuth 215), then `bash K/animation/make_video.sh <abs>/anim <ID>`.
5. **Upload**: `_G.PET_ID = "<ID>_RIG"`, then `import_pet.luau` in `mesh` mode (skinned meshes + bones), then
   `import_anim.luau` in `anim` mode (KeyframeSequence: root Pose `Body` with weight 0, then the nested bones;
   id = attribute `<ID>_RIG_Anim_Idle`). **An animation only plays in places owned by the same creator**: upload it
   under the account or group that owns the experience (`_G.ANIM_CREATOR`).
6. **Place**: `place_idle_pet.luau` (`_G.PET_ID = "<ID>"`, `_G.PET_REPLACE` = an existing model to replace, or
   `_G.PET_CFRAME` / `_G.PET_SCALE`). `ScaleTo` also scales the animation's translations. A server Script
   `PlayIdle` plays the `IdleAnim` attribute in a loop with a start offset per pet. The old model goes to
   `ServerStorage.PetBackups`.
- Measure animations in Play on the CLIENT (the server does not advance animations every frame).

### 9. End
- Stop the HTTP server. Write down the ids and the version.
- Tell the user what changed, ask them to judge in Studio and to save the place.
