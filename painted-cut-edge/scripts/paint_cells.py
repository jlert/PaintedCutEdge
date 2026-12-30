"""Three image maps of cells, for trying things out. They repeat without a seam in both directions.

    python3 paint_cells.py cells.png [--around 10] [--along 4] [--stretch 2.6] [--seed 11]
                           [--light 214,112,104] [--dark 190,84,80] [--border 250,214,200] [--nucleus 112,34,46]

    cells.png               the cells seen from above, for the inside surface
    cells_for_the_cut.png   the same cells without nuclei, and without the borders that run along the tube. Those would smear across the cut
    cells_nuclei.png        how thick each nucleus is: white is thickest, black is none

around, along: how many cells the images hold up and across. stretch: how much longer than tall the cells are.
The images are as wide as they should be for a tube they wrap around once, so painted_cut.py needs no other numbers.
Needs numpy, scipy and Pillow.
"""
import argparse, os, sys
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

p = argparse.ArgumentParser()
p.add_argument("out")
p.add_argument("--around", type=int, default=10)
p.add_argument("--along", type=int, default=4)
p.add_argument("--stretch", type=float, default=2.6)
p.add_argument("--height", type=int, default=3072)
p.add_argument("--seed", type=int, default=11)
for k, v in (("light", "214,112,104"), ("dark", "190,84,80"), ("border", "250,214,200"), ("nucleus", "112,34,46")):
    p.add_argument("--" + k, default=v, type=lambda t: np.array([float(x) for x in t.split(",")]))
a = p.parse_args()
name, ending = os.path.splitext(a.out)
outs = a.out, name + "_for_the_cut" + ending, name + "_nuclei" + ending
for f in outs:
    if os.path.exists(f):
        sys.exit("already there, not replaced: " + f)
if a.along < 2:
    sys.exit("along has to be 2 or more")
if a.around % 2:
    sys.exit("around has to be an even number, or the rows of cells would not meet")
for k in ("light", "dark", "border", "nucleus"):
    if isinstance(getattr(a, k), str):
        setattr(a, k, np.array([float(x) for x in getattr(a, k).split(",")]))

# units: a cell is 1 tall and about 1 wide before stretching
rng = np.random.default_rng(a.seed)
LX, LY = float(a.along), float(a.around)
H = a.height
W = round(H * LX * a.stretch / LY)
c = np.array([((i + .5 * (j % 2) + rng.uniform(-.13, .13)) % LX, (j + .5 + rng.uniform(-.14, .14)) % LY) for j in range(a.around) for i in range(a.along)])
x, y = np.meshgrid((np.arange(W) + .5) * LX / W, (np.arange(H) + .5) * LY / H)
q = np.stack([x.ravel(), (y + .045 * np.sin(x / LX * 2 * np.pi * 2 * a.along + 2 * np.sin(y / LY * 2 * np.pi * 2))).ravel() % LY], -1)
d, i = cKDTree(c, boxsize=(LX, LY)).query(q, k=2)
e = (d[:, 1] - d[:, 0]) / 2                                       # distance from the border
v = q - c[i[:, 0]]
v = (v + np.array([LX, LY]) / 2) % np.array([LX, LY]) - np.array([LX, LY]) / 2
t = rng.uniform(-.2, .2, len(c))[i[:, 0]]
X, Y = v[:, 0] * np.cos(t) + v[:, 1] * np.sin(t), -v[:, 0] * np.sin(t) + v[:, 1] * np.cos(t)


def step(t, lo, hi):
    k = np.clip((t - lo) / (hi - lo), 0, 1)
    return (k * k * (3 - 2 * k))[:, None]


tones = rng.uniform(0, 1, len(c))
tone = tones[i[:, 0]][:, None]
col = a.light * (1 - tone) + a.dark * tone
col = col + (a.light * .6 + a.border * .4 - col) * .5 * step(e, .35, .1)
col += (a.border - col) * step(e, .042, .018)
n = np.abs(X / .21) ** 2.2 + np.abs(Y / .20) ** 2.2
col += (a.nucleus - col) * step(n, 1.12, .9)
col += (a.nucleus * .6 + a.light * .4 - col) * .4 * step(n, .55, .1)
Image.fromarray(np.clip(col.reshape(H, W, 3), 0, 255).astype("u1")).save(outs[0])
Image.fromarray((np.sqrt(np.clip(1 - n, 0, 1)).reshape(H, W) * 255).round().astype("u1")).save(outs[2])

# The cut's own copy. A border between two cells of the same row crosses the cut, so it stays.
# Between two rows there is no border: the cells of one row fade into the cells of the next.
X, Y = q[:, 0], q[:, 1]
shift = .055 * np.sin(X / LX * 2 * np.pi * (a.along - 1) + 1) + .03 * np.sin(X / LX * 2 * np.pi * (a.along + 1) + 4)
near = np.floor(Y - shift + .5)                                   # the closest line between two rows
gap = Y - shift - near                                            # and how far past it


def row(r):
    """the cells of row r, as if that row went on forever up and down: how far from a border, and the cell's tone"""
    r = r.astype(int) % a.around
    best, t = np.full(len(X), 9.), np.zeros(len(X))
    for k in range(a.along):
        A, B = c[r * a.along + k], c[r * a.along + (k + 1) % a.along]
        dx = (B[:, 0] - A[:, 0]) % LX
        dy = (B[:, 1] - A[:, 1] + LY / 2) % LY - LY / 2
        up = (Y - A[:, 1] - dy / 2 + LY / 2) % LY - LY / 2
        e = (X - A[:, 0] - dx / 2 + np.clip(up, -.16, .16) * dy / dx + LX / 2) % LX - LX / 2
        closer = np.abs(e) < best
        best = np.where(closer, np.abs(e), best)
        t = np.where(closer, np.where(e > 0, tones[r * a.along + (k + 1) % a.along], tones[r * a.along + k]), t)
    return best, t[:, None]


new = 0.
take_over = step(gap, -.08, .08)
for r, share, inside in ((near - 1, 1 - take_over, gap < 0), (near, take_over, gap >= 0)):
    e, t = row(r)
    col = a.light * (1 - t) + a.dark * t
    col = col + (a.light * .6 + a.border * .4 - col) * .5 * step(e, .35, .1)
    col += (a.border - col) * step(e, .042, .018) * step(np.where(inside, np.abs(gap), 0), 0, .07)
    new = new + col * share
Image.fromarray(np.clip(new.reshape(H, W, 3), 0, 255).astype("u1")).save(outs[1])
for f in outs:
    print("WROTE %s, %d by %d" % (f, W, H))
