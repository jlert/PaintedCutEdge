# LightWave

Tested with LightWave 2026. `assets/lightwave_straight_tube/` is a complete small project. Set the Content Directory to that folder first, then load `Scenes/straight_tube.lws`. Pictures go to its `Renders` folder.

It holds four straight tubes along X with radius 1, 1.4, 1.62 and 1.76 m, single sided and facing the center:

| Object | Surface |
|---|---|
| inside_surface | the image map, cylindrical around X, normal shading |
| endothelial_layer_edge | the cut edge with cells: Luminosity 100%, Diffuse 0%, color from the nodes |
| muscle_edge, outer_wall_edge | flat colors: Luminosity 100%, Diffuse 0% |

## The nodes, straight tube

On `endothelial_layer_edge`, in four groups. `R` is Ray Direction and `P` is World Position, both from the Input node.

1. **Line of sight.** `sight, no X` = R times (0, 1, 1), with Vec Mul.
2. **Step back.** `how far back` = Dot(P, sight) / Dot(R, sight). `the step` = R scaled by that. `point on the cut` = P minus the step.
3. **Read the image map.** Connect `the step` to the **Position** input of the Image node `cells, for the cut`.
4. **Nucleus near the middle.** Connect `the step` to the Position input of the Image node `nuclei` too.
   `from the middle` = Abs(Length(point on the cut times (0, 1, 1)) minus 1.2). 1.2 is the middle of the layer.
   `half as thick` = the nuclei node's Luma times .132, a third of the layer's thickness.
   `near the middle?` = half as thick minus from the middle. Times 150 and clamped to 0 and 1, that is a yes or no with a soft edge. A Mixer uses it to put the nucleus color over the cells.

Connect the Mixer's Color to the Standard material's Color. Both Image nodes have the same cylindrical mapping, axis and scale as the inside surface.

For another layer from radius `a` to `b`: use `(a + b) / 2` in place of 1.2, and `(b - a) * .33` in place of .132.

## Things that are easy to get wrong

- LightWave looks up the surface point **minus** the Position input. The nodes slide the image, they don't move the point. That is the one real difference from Blender.
- LightWave treats a picture as a photograph and converts it. The nuclei picture in the example is saved a little brighter to make up for that, so the numbers come out right. The one from `paint_cells.py` is not. Turn the conversion off for it in the Image Editor.
- The pictures in the example are turned a quarter, to fit LightWave's cylindrical mapping around X. The ones from `paint_cells.py` are not.
- The Distance node with nothing connected to From does not measure from zero. Use Length.
- In the object file, the Image node's mapping is 0 planar, 1 spherical, 2 cylindrical.
- A node written into an object file with the wrong layout is dropped without a message. After writing nodes from a script, open the object and count them.
- LightWave works a node out again each time another node asks for it, so long chains get slow. Keep them short.

## Bent tube: a recipe, not a script

This was built once for a tube on spline-controlled bones. It has to be fitted to each rig.

1. Model the tubes straight along X. Bend them with bones under spline control. All tubes share the same spline and the same control null.
2. With a script, walk along the spline and save a 32-bit float TIFF, 600 columns wide. Rows: position, direction, up, side, distance. Use the same smooth curve LightWave draws, or the image and the tube drift apart. `scripts/center_line_image.py` did this for one animation. The spline's place in the scene file, the null's name ("vessel_control") and the vessel's length are written into it, so change those.
3. Read the image with planar Image nodes, sliding them by their Position input. With World Coordinates off, the Image node sees the model before its bones bend it. That gives the first guess of the distance along the tube.
4. Find the place where the line of sight passes closest to the center line, twice. Two passes were enough for a gentle bend.
5. Do the rest as in `how_it_works.md`: the angle around from up and side, the image map for the cut, then the nucleus. That animation used one picture for the last two, painted in advance: 40 strips, one for each depth in the layer, with the nuclei in the strips near the middle. It renders faster.
6. Run the script again after every change to the spline or to the control null, once the scene is saved.

Test first with an image of numbered squares in place of cells. Mistakes are much easier to see.
