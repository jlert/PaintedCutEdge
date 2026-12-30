# Blender

Tested with Blender 5.1, in Cycles and in Eevee. Both give the same picture.

## Commands

```bash
Blender -b --factory-startup -P scripts/painted_cut.py -- setup.json new.blend
Blender -b my_scene.blend    -P scripts/painted_cut.py -- setup.json new.blend
Blender -b new.blend         -P scripts/painted_cut.py -- update newer.blend
Blender -b new.blend         -P scripts/check_cut.py -- 1 36 72
```

On a Mac, `Blender` is `/Applications/Blender.app/Contents/MacOS/Blender`. Nothing is installed, and no existing file is replaced.

Three image maps for trying things out: `cells.png`, `cells_for_the_cut.png` and `cells_nuclei.png` (needs numpy, scipy and Pillow):

```bash
python3 scripts/paint_cells.py cells.png --around 16 --along 8 --stretch 1.15
```

## setup.json

```json
{"center": [[-6,0,-1.6],[-3,0.5,0.3],[0,0,0.9],[3,-0.6,0.2],[6,0,-1.7]],
 "image": "cells.png", "image_cut": "cells_for_the_cut.png", "image_nuclei": "cells_nuclei.png",
 "layers": [
   {"name": "Lining", "radius": [[0,1.0],[0.5,0.55],[1,1.0]]},
   {"name": "Cells, cut edge", "radius": [[0,1.3],[0.5,0.85],[1,1.3]]},
   {"name": "Muscle, cut edge", "radius": 1.5, "color": [0.42,0.06,0.07]}],
 "camera": {"from": [0,-1,0], "distance": 21, "lens": 100, "turn": [-32,32], "frames": 72}}
```

- **center**: points for a smooth curve, or the name of a curve already in the scene. It must be one single spline.
- **layers**: 2 to 6, from the inside out. The first is the inside surface. Each of the others is a cut edge, and its radius is the outer limit of that layer.
- **radius**: a number, or a list of [place from 0 to 1, radius] for a tube that narrows.
- **object**, in place of radius: the name of a tube already in the scene. It must follow the center line, face inward, and have its transforms applied. A Curve modifier is fine. One that changes the number of points has to be applied first. The tube's materials are replaced in the new file.
- **image**: used by the inside surface and by the first cut edge. Any other layer can have its own `"image"`. A layer with a `"color"` stays flat. Colors are linear values, not the 0 to 255 numbers of a paint program.
- **image_cut**: the same cells for the cut edge, without nuclei and without borders that run along the tube. Left out, the cut reads `image`, and nuclei and borders smear across it.
- **image_nuclei**: how thick each nucleus is. White is thickest, black is none. Leave it out if there are none. All three have to be laid out the same way.
- A layer with its own `"image"` needs its own `"image_cut"` and `"image_nuclei"` too.
- **nucleus_size** (.33) and **nucleus_color** on a cut edge: with .33 the thickest nucleus fills two thirds of the layer. The color is linear.
- **image_around**: how many times the image goes around, 1 if left out. **image_along**: the length of tube one image covers. Left out, it follows from the shape of the picture, so nothing is stretched.
- **light** on the first layer: `"soft"` (the default, built in, no lamps needed) or `"scene"` to use the scene's lamps.
- **camera**: used only if the scene has none. `turn` swings it around the tube, in degrees from and to.

## What to know

- **Colors**: Blender's normal color setting (AgX) washes the image map out. A new scene gets View Transform: Standard. In someone's own scene the script leaves it alone, so mention it.
- **Transparent bounces**: each hidden back uses one. The script sets at least 32. With too few, black patches appear.
- **Moving the tube**: put the objects in the "Painted cut" collection under one empty and move that. The cells follow. Bending the curve needs `update`.
- **The image maps** are packed into the new scene. An update uses the packed ones, so the files don't have to be there.
- **The materials** are ordinary nodes in frames named after the four steps. "Step back to the cut" and "Center line at" are node groups.
- **Rendering**: heavy scenes with real vessels should be rendered one at a time. Several at once can fill the graphics memory, and then materials turn black with no error message. Look at the frames afterward.
