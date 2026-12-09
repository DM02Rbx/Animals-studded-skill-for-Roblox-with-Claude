# Disclaimer

This is a working kit, not a one-click tool: it can always be improved, and contributions are welcome.

- **Eyes need GIMP.** They are redrawn in GIMP 2.10 on a small textured piece (`tools/eye_gimp.py` drives GIMP
  headless through Script-Fu; a GIMP MCP server also works if you let Claude drive GIMP).
- **Expect a few colour touch-ups.** Meshy never gives the same model twice, so a few faces may end up with the
  wrong colour after the reduction. They are easy to fix in Blender (or with `tools/recolor_faces.py`).
- Your Meshy result will differ from the author's: re-measure the palette colours on your own texture, and move
  the skeleton joints onto your own model before computing an idle.
