---
name: painted-cut-edge
description: Make a tube-shaped 3D model (artery, vein, airway, gut, nerve, pipe, cable, plant stem) look cut open, with cells or any other image map on the cut edge, although nothing is really cut and no cut surface exists. For Blender (scripts included) and LightWave (working example and recipe). Use this whenever someone wants a cutaway, cross-section or cut-open vessel or tube in Blender or LightWave, wants cells or texture on a cut edge, mentions flipped normals, nested tubes, a flat color cut edge or a "fake cut", or has an image map that looks squashed or stretched on a cutaway edge, even if they don't name the technique. Also use it when the tube is bent along a spline or the camera moves around it.
---

# Painted cut edge

Artists make a vessel look cut open by nesting tubes, turning every surface to face inward and hiding the backs. The half nearest the camera disappears. What looks like the cut edge of a layer is really the inside of the next tube, farther back, in a flat color. It works from any angle, and nothing has to be modeled.

The weak spot is texture. An image map wrapped on that farther tube comes out squashed, because the tube curves away from the camera. This skill puts the image map where a flat cut would be, and makes the cells look cut through: their borders run straight across the edge, and the nuclei sit in the middle of it.

## The idea

For every pixel on the cut edge the surface does four things:

1. Follow the line of sight to the tube.
2. Step back along it to the point closest to the center line. A flat cut would be there.
3. Read the image map there. All the points straight across the cut land on the same line of the map, so that one line gets stretched across the edge.
4. Add the nucleus, but only near the middle of the layer. A second image map says how thick each nucleus is.

The line of the image map is the place where the knife went through. The surface works it out again for every frame, so the camera can move. The cells on the cut change as it does. That is right: a different part of the tube is being cut.

This takes three image maps: the cells for the inside surface, the same cells for the cut (no nuclei, and no borders that run along the tube, because those would smear), and the nuclei. `scripts/paint_cells.py` paints a matching set.

On a straight tube the center is known. On a bent tube a script saves the center line's 3D positions as the colors of a small 32-bit image, because nodes can't see a spline but can read an image.

The math, for changing or extending the setup, is in `references/how_it_works.md`.

## Before building

Find out what you can from the scene and the request, and ask only about what is missing:

- **Program**: Blender or LightWave.
- **Shape**: straight, or bent along a curve? Does it narrow or widen? Are there tubes already, or should they be made?
- **Layers**, from the inside out, with a radius for each. Which edges get an image map, and which stay a flat color?
- **Image maps**: a picture seen from above that repeats without a seam, plus its two companions for the cut. If there are none, `scripts/paint_cells.py` paints all three for a first test. If the person has only the first, say what the other two are for and offer to make them.
- **Camera**: where from, and does it move?

Check the limits below first. If the shape is one of those, say so before building.

## Blender

Read `references/blender.md`. In short:

1. Write a `setup.json` next to the image map. `assets/example_airway.json` is a bent airway that narrows; copy it to a new folder and paint `cells.png` and its two companions there with `paint_cells.py` to try it.
2. `Blender -b --factory-startup -P scripts/painted_cut.py -- setup.json new.blend`, or open the person's scene in place of `--factory-startup` to add to it.
3. `Blender -b new.blend -P scripts/check_cut.py -- 1 36 72` with a few frames where the camera is in different places.
4. Render those frames small, look at them, and show them before rendering anything long.

If the center line changes, run `painted_cut.py` with `update`. Otherwise the cells stay where the tube used to be.

## LightWave

Read `references/lightwave.md`. `assets/lightwave_straight_tube/` is a working scene for a straight tube. For a bent tube the reference gives the recipe, which has to be built for the person's rig. There is no script that does it in one go, but `scripts/center_line_image.py` shows how the center line was saved for one finished animation.

## Check the result

`check_cut.py` works out the right place for a sample of pixels with plain geometry, without the nodes, and compares. Do it for every new shape: a cut edge can look believable and still be wrong. Then look at the picture for what numbers can't tell:

- The borders between cells cross the edge straight, and start where the borders of the inside cells meet it.
- Nuclei are whole and near the middle. One stretched from top to bottom means the cut is reading the map for the inside.
- Streaks along the edge mean the map for the cut still has borders running along the tube.
- The cells on the cut are as long as those inside.
- The cut edge has no shading, the inside does. That difference is what makes the eye see a cut.
- Something gray or blank in front is usually another object hiding the tubes, or a tube that faces outward.

## Limits

Not covered: tubes that fork, a cut made by a projected shape, a center line or radius that changes during the animation (the camera and the whole tube may move), and bends tighter than the tube's own radius. The ends of the tubes are open, so keep them out of the picture.

## Working with the artist

Leave originals alone: the scripts write a new file and never replace one. Show a small still early. Say plainly which parts were checked by measuring and which only by looking.
