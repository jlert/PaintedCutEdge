# How it works

Use this to change the setup, or to build it in another program. All it needs is a surface that knows its position and the direction to the camera.

## Names

- `P` the point the camera sees on the tube. `I` the direction from there to the camera, length 1.
- The center line at distance `s`: position `C`, direction `T`, and `U` (up) and `S = T x U` (side), both across the tube.
- `a` the radius of the tube just inside this one, `b` its own radius. The cut of this layer runs from `a` to `b`.

## The four steps

1. The renderer has already followed the line of sight to `P`.
2. Step back. With `d = P - C` and `v = I - T (I . T)`, which is the line of sight seen down the tube:
   `t = -(d . v) / (v . v)`, and the point on the cut is `Q = P + t I`.
3. The angle around the tube is `atan2((Q-C) . S, (Q-C) . U)`. Look up the image map for the cut at (`s` along, that angle around). The distance from the center isn't used, so every point straight across the cut gets the same color. The inside surface uses the same lookup with its own point, so the borders meet where the cut begins.
4. `h = |Q - C|` is the distance from the center. Look up the nuclei map at the same place: `n`, from 0 to 1. The point is in the nucleus if `|h - (a + b) / 2| < n * (b - a) * size`. With `size` .33, the thickest nucleus fills two thirds of the layer.

The nuclei map holds numbers, not colors. Read it without color conversion. A round nucleus is `sqrt(1 - r * r)`, with `r` from 0 in its middle to 1 at its edge.

## Straight tube

`C`, `T` and `U` are constant. With the tube along X, drop X from the vectors and most of the math goes away. About 20 nodes are enough.

## Bent tube

`Q` is a little farther along the tube than `P`, so it has a different center point. Start with the `s` that `P` had before the tube was bent, find `Q`, then correct: `s = s + (Q - C) . T`. Look up the center again and repeat. Four passes are enough for ordinary bends. In a test on a bent airway, leaving the correction out put the cells off by about half the layer's thickness.

## The center line image

Nodes can't ask a spline for its nearest point. They can read an image: 600 columns, one for each step along the center line. Each row holds one answer (position, direction, up, radius), with X, Y and Z as red, green and blue. It must be 32-bit float with no color conversion. An 8-bit image, or one treated as a photograph, moves the cells.

"Up" starts out as world up and is carried along the curve without twisting. Working it out separately at each point can make it flip, and then the image map jumps.

Make the image again whenever the spline changes.

## The older version

The first version of this skill folded the image map over the edge, like paper: it measured how far `Q` was past the inside and went that far on along the map. The cells then look bent over the edge, not cut. The scripts no longer do this.
