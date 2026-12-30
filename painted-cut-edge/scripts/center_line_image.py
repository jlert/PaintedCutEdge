"""Make, or update, the small image that tells a surface where the vessel's center line is.

Run it again whenever the spline or the vessel_control null has moved, after saving:
    python3 center_line_image.py <scene.lws> <image.tif>

The image is like a table. Each COLUMN is one step along the vessel, half a millimeter apart.
Each ROW answers one question about that step. Red, green and blue are simply X, Y and Z.
    row 1  position    where is the center line?
    row 2  direction   which way is the vessel heading?
    row 3  up          which way is up, across the vessel?
    row 4  side        which way is sideways, across the vessel?
    row 5  distance    how far is this from the middle of the vessel, in meters?
"""
import sys, os, re, struct
import numpy as np, tifffile
from PIL import Image

COLUMNS, STEP = 600, .0005            # 600 steps of half a millimeter = 0.3 m, a little longer than the vessel
VESSEL = .264                         # length of the vessel in meters
ROW_HEIGHT = 8                        # each row is 8 pixels tall, only so that it is easy to see and to sample

def read_scene(scene):
    """the spline's object file, and how far along the spline the vessel starts (the null's Y)"""
    text = open(scene).read(); folder = os.path.dirname(os.path.dirname(os.path.abspath(scene)))
    spline = os.path.join(folder, re.search(r"^LoadObjectLayer 2 \S+ (.+)$", text, re.M)[1])
    null = text[text.index("vessel_control"):]
    return spline, float(re.search(r"^Channel 1\n\{ Envelope\n\s*\d+\n\s*Key (\S+)", null, re.M)[1])

def read_spline(file):
    """the points of the curve in a LightWave object, in order"""
    data = open(file, "rb").read(); i = 12
    while i < len(data) - 8:
        kind, size = data[i:i + 4], struct.unpack(">I", data[i + 4:i + 8])[0]; block = data[i + 8:i + 8 + size]
        if kind == b"PNTS": points = np.frombuffer(block, ">f4").reshape(-1, 3).astype(float)
        if kind == b"POLS" and block[:4] == b"CURV": return points[list(struct.unpack(">%dH" % ((size - 6) // 2), block[6:]))]
        i += 8 + size + size % 2
    sys.exit("no spline found in " + file)

def smooth_curve(p, n=400):
    """the smooth curve LightWave draws through the points, as many short straight steps"""
    gap = np.linalg.norm(np.diff(p, axis=0), axis=1); t = np.linspace(0, 1, n, endpoint=False)[:, None]; curve = []
    def slope(j, i):
        if j == 0: return p[1] - p[0]
        if j == len(p) - 1: return p[-1] - p[-2]
        return (p[j + 1] - p[j - 1]) * gap[i] / (gap[j - 1] + gap[j])
    for i in range(len(p) - 1):
        curve.append((2*t**3 - 3*t**2 + 1) * p[i] + (t**3 - 2*t**2 + t) * slope(i, i) + (3*t**2 - 2*t**3) * p[i + 1] + (t**3 - t**2) * slope(i + 1, i))
    return np.concatenate(curve + [p[-1:]])

def walk(curve, distance):
    """the point at each distance along the curve; straight on past either end"""
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))]
    at = np.stack([np.interp(distance, along, curve[:, k]) for k in range(3)], 1)
    first, last = curve[0] - curve[1], curve[-1] - curve[-2]
    at += np.maximum(-distance, 0)[:, None] * first / np.linalg.norm(first) + np.maximum(distance - along[-1], 0)[:, None] * last / np.linalg.norm(last)
    return at

def make(scene, image):
    spline, start = read_scene(scene)
    distance = (np.arange(COLUMNS) + .5 - COLUMNS / 2) * STEP                       # from the middle of the vessel
    curve = smooth_curve(read_spline(spline)); at = lambda d: walk(curve, start + VESSEL / 2 + d)
    unit = lambda v: v / np.linalg.norm(v, axis=-1, keepdims=True)
    position = at(distance)
    direction = unit(at(distance + STEP) - at(distance - STEP))
    up = np.zeros_like(direction); last = np.array([0., 1., 0.])                    # start with "up" as up as possible, then carry it along without twisting
    for i, d in enumerate(direction): last = up[i] = unit(last - d * last.dot(d))
    side = np.cross(direction, up)
    rows = [position, direction, up, side, np.repeat(distance[:, None], 3, 1)]
    table = np.repeat(np.stack(rows), ROW_HEIGHT, 0).astype("f4")
    tifffile.imwrite(image, table, photometric="rgb")
    seen = np.stack([rows[0] * 3, rows[1] / 2, rows[2] / 2, rows[3] / 2, rows[4] * 3]) + .5      # a picture for people: gray is zero
    Image.fromarray((np.clip(np.repeat(seen, 24, 0), 0, 1) * 255).round().astype("u1")).resize((1200, 240), Image.NEAREST).save(os.path.splitext(image)[0] + "_preview.png")
    print("vessel starts %.4f m along the spline; wrote %s" % (start, image))

if __name__ == "__main__": make(*sys.argv[1:3])
