"""Is the picture on the cut edge in the right place? Works out the answer another way and compares.

    Blender -b painted.blend -P check_cut.py -- [frame ...]

For a sample of pixels it follows the line of sight with plain geometry: it searches the whole center line for the closest point,
without using the nodes or the center line image. Then it renders what the nodes found, as numbers, and compares the two.
The scene is not saved. Errors are given as a percentage of the thickness of the cut layer. It also checks that the center line
image still belongs to the curve.
"""
import bpy, json, math, os, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import painted_cut as pc

S = bpy.context.scene
frames = [int(f) for f in sys.argv[sys.argv.index("--") + 1:]] if "--" in sys.argv else []
text = bpy.data.texts.get(pc.TEXT) or sys.exit("this scene was not made by painted_cut.py")
setup = json.loads(text.as_string())
line = pc.CenterLine(pc.curve_points(bpy.data.objects[setup["center"]]))
img = bpy.data.images[pc.IMAGE]
table = np.array(img.pixels[:], "f4").reshape(pc.ROWS, pc.ROW_HEIGHT, pc.COLUMNS, 4)[:, 1, :, :3]
place = (np.arange(pc.COLUMNS) + .5) / pc.COLUMNS
radii = np.concatenate([table[3].T, table[4].T])
good = True

drift = np.linalg.norm(table[0] - line(place * line.length)[0], axis=1).max()
print("center line image against the curve: off by at most %.5f" % drift)
if drift > .02 * radii[0].min():
    good = False
    print("FAIL the center line has moved since the image was made. Run painted_cut.py with update")
size = img.size[:]
if tuple(size) != (pc.COLUMNS, pc.ROWS * pc.ROW_HEIGHT) or not img.is_float:
    good = False
    print("FAIL the center line image is not 32 bit, or has the wrong size")

tubes = sorted((o for o in bpy.data.objects if "painted_cut_layer" in o), key=lambda o: o["painted_cut_layer"])


def as_numbers(target):
    """the target tube shows what its nodes found, as numbers. The others show a flag"""
    for o in tubes:
        t = o.data.materials[0].node_tree
        e = next(n for n in t.nodes if n.type in ("EMISSION", "BSDF_PRINCIPLED"))
        if e.type != "EMISSION":
            new = t.nodes.new("ShaderNodeEmission")
            for l in list(e.outputs[0].links):
                t.links.new(new.outputs[0], l.to_socket)
            e = new
        for l in list(e.inputs[0].links):
            t.links.remove(l)
        e.inputs[0].default_value = (0, 0, 1e4, 1)
        if o is target:
            c = t.nodes.new("ShaderNodeCombineXYZ")
            for i, (k, plus) in enumerate((("check along", 10.), ("check angle", 20.), ("check from center", 0.))):
                m = t.nodes.new("ShaderNodeMath")
                m.inputs[1].default_value = plus
                t.links.new(t.nodes[k].outputs[0], m.inputs[0])
                t.links.new(m.outputs[0], c.inputs[i])
            t.links.new(c.outputs[0], e.inputs[0])


W, H = 960, round(960 * S.render.resolution_y / S.render.resolution_x)
R = S.render
R.engine = "CYCLES"
R.resolution_x, R.resolution_y, R.resolution_percentage = W, H, 100
R.film_transparent, R.use_compositing, R.use_sequencer = True, False, False
C = S.cycles
C.samples, C.use_denoising, C.use_adaptive_sampling, C.sample_clamp_direct, C.sample_clamp_indirect = 1, False, False, 0, 0
C.pixel_filter_type, C.filter_width = "BOX", .01
if hasattr(R.image_settings, "media_type"):
    R.image_settings.media_type = "IMAGE"
R.image_settings.file_format, R.image_settings.color_depth, R.image_settings.color_mode = "OPEN_EXR", "32", "RGBA"


def compare(obj, number):
    """one painted tube at the current frame"""
    f = tempfile.mktemp(".exr")
    R.filepath = f
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(f)
    a = np.array(im.pixels[:], "f4").reshape(H, W, 4)
    bpy.data.images.remove(im)
    os.remove(f)
    ok = (a[..., 3] > .99) & (a[..., 2] < 1e3)
    y, x = np.nonzero(ok)
    if len(y) < 50:
        print("  hardly any of this layer is in the picture")
        return None
    pick = np.random.default_rng(1).choice(len(y), min(len(y), 3000), replace=False)
    y, x = y[pick], x[pick]
    got = a[y, x, :3] - (10, 20, 0)
    cam = S.camera.evaluated_get(bpy.context.evaluated_depsgraph_get())
    tr, br, bl, tl = [np.array(v) for v in cam.data.view_frame(scene=S)]
    px = bl + (br - bl) * ((x + .5) / W)[:, None] + (tl - bl) * ((y + .5) / H)[:, None]
    m = np.array(obj.matrix_world.inverted() @ cam.matrix_world)
    if cam.data.type == "ORTHO":
        o = px * (1, 1, 0)
        d = np.repeat([[0., 0., -1.]], len(px), 0)
    else:
        o, d = np.zeros_like(px), px
    o, d = o @ m[:3, :3].T + m[:3, 3], d @ m[:3, :3].T
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    out = np.empty((len(x), 3))
    other = 0
    for i in range(len(x)):
        w = line.p - o[i]
        e = ((w - (w @ d[i])[:, None] * d[i]) ** 2).sum(1)
        low = np.flatnonzero((e[1:-1] <= e[:-2]) & (e[1:-1] <= e[2:])) + 1
        if not len(low):
            low = np.array([e.argmin()])
        j = low[np.abs(line.s[low] - got[i, 0]).argmin()]        # a winding tube can have more than one
        other += e[j] > e.min() * 1.0001
        shift = 0.
        if 0 < j < len(e) - 1 and e[j - 1] + e[j + 1] > 2 * e[j]:
            shift = .5 * (e[j - 1] - e[j + 1]) / (e[j - 1] - 2 * e[j] + e[j + 1])
        s = line.s[j] + shift * (line.s[1] - line.s[0])
        c, t, u = line(np.array([s]))
        c, t, u = c[0], t[0], u[0]
        q = o[i] + d[i] * ((c - o[i]) @ d[i]) - c
        far = np.linalg.norm(q)
        out[i] = s, math.atan2(q @ np.cross(t, u), q @ u), far
    r = np.interp(got[:, 0] / line.length, place, radii[number - 2])
    thick = np.interp(got[:, 0] / line.length, place, radii[number - 1]) - r
    err = np.abs(got - out)
    err[:, 1] = np.abs((got[:, 1] - out[:, 1] + math.pi) % (2 * math.pi) - math.pi) * r
    err = err / thick[:, None] * 100
    return err, other / len(x)


painted = [o for o in tubes if "check along" in o.data.materials[0].node_tree.nodes]
for o in painted:
    as_numbers(o)
    for f in frames or [S.frame_current]:
        S.frame_set(f)
        res = compare(o, o["painted_cut_layer"])
        if res is None:
            continue
        err, other = res
        q = [(np.median(err[:, i]), np.percentile(err[:, i], 99)) for i in range(3)]
        fine = all(a < 1 and b < 5 for a, b in q)
        good &= fine
        print("%s %s, frame %d. Error in %% of the thickness, usual and worst 1 in 100:  along %.2f, %.2f   around %.2f, %.2f   depth %.2f, %.2f%s" % (
            "ok  " if fine else "FAIL", o.name, f, *[v for p in q for v in p], "" if other < .01 else "   (%.0f%% of the lines of sight pass another part of the tube closer)" % (100 * other)))
print("RESULT", "the cut edge is right" if good else "something is wrong, see above")
