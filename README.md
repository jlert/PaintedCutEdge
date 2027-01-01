# Not really cut: how to texture a cut that isn't there

**[Watch the five minute video on YouTube](https://youtu.be/usEPK7rd-hQ)**

Scenes, scripts and a Claude skill for putting cells on the cut edge of a vessel in Blender and LightWave. They go with the video.

![A stent in an artery that looks cut open, with cells on the cut edge](pictures/finished_shot.jpg)

This artery looks cut open, but there is no cut surface. It's a set of nested tubes that only show their inside. The cut edge of each layer is really the inside of the next tube, farther back. That works from any angle, but an image map on that edge comes out squashed.

The nodes in these scenes put the cells where a flat cut would be, and make them look cut through.

## Downloads

Get them from the [latest release](https://github.com/jlert/PaintedCutEdge/releases/latest). Each one has a readme.

| | What it is | Size |
|---|---|---|
| [straight_tube](https://github.com/jlert/PaintedCutEdge/releases/latest/download/straight_tube.zip) | The simple node setup, for Blender and LightWave. Start here | 9 MB |
| [finished_shot_blender](https://github.com/jlert/PaintedCutEdge/releases/latest/download/finished_shot_blender.zip) | The whole stent animation for Blender | 47 MB |
| [finished_shot_lightwave](https://github.com/jlert/PaintedCutEdge/releases/latest/download/finished_shot_lightwave.zip) | The whole stent animation for LightWave | 198 MB |
| [scripts](https://github.com/jlert/PaintedCutEdge/releases/latest/download/scripts.zip) | The scripts that save the center line of a bent tube, with a bent tube example for Blender | 16 MB |
| [claude_skill_painted-cut-edge](https://github.com/jlert/PaintedCutEdge/releases/latest/download/claude_skill_painted-cut-edge.zip) | A skill that teaches Claude to build this for you | 5 MB |

Made with Blender 5.1 and LightWave 2026.

## How it works

For every point on the cut edge, the nodes do four things:

1. Follow the line of sight.
2. Step back along it to the point closest to the center line. A flat cut would be there.
3. Read the image map there. One line of the map gets stretched across the cut, so the cells look cut through.
4. Add the nucleus, but only near the middle of the layer.

![A straight tube and a bent tube with cells on the cut edge](pictures/tubes.jpg)

On a bent tube, a script saves the center line's 3D positions as the colors of a small image, because nodes can't see a spline.

## The Claude skill

With the skill you can ask Claude for things like "make this airway look cut open, with cells on the edge". In Blender its scripts build the tubes and the nodes, along any curve, and check that the cells are in the right place. For LightWave it has a working straight tube and written instructions for bent ones.

You need a Claude that can run Blender on your computer, such as Claude Code. Unzip the skill into `~/.claude/skills`. You can read everything in it first, in [painted-cut-edge](painted-cut-edge).

## What it can't do

- Tubes that fork.
- Bends tighter than the tube is wide.
- A center line that moves during the animation. The camera can move.

## Who made this

Joe Lertola, medical illustrator and animator. Claude, an AI made by Anthropic, worked out the method with him and wrote the scripts.

You can use and change these files for anything, also for paid work, if you credit Joe Lertola ([Creative Commons Attribution 4.0](LICENSE)).
