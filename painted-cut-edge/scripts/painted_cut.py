"""Make nested tubes look cut open, with cells or another image map on the cut edge. No surface is really cut.
Nodes can't see a spline, so this also saves the center line's 3D positions as the colors of a small image.

New scene, or added to an existing one:
    Blender -b --factory-startup -P painted_cut.py -- setup.json new.blend
    Blender -b my_scene.blend    -P painted_cut.py -- setup.json new.blend
After the center line (the curve) has been edited and saved, save the center again:
    Blender -b new.blend -P painted_cut.py -- update newer.blend

An existing file is never replaced. See references/blender.md for setup.json.

What it makes:
  - a curve, "Center line", that can be edited (unless setup.json names a curve that is already there)
  - one tube per layer, facing inward, with a point attribute "along": the distance along the center line
  - "Center line image", 32 bit: each column is one step along the center line, each row answers one question about it
        row 1 position   row 2 direction   row 3 up   row 4 radius of tubes 1 to 3   row 5 radius of tubes 4 to 6
  - materials that read that image and follow the four steps
"""
import bpy, json, math, os, sys
import numpy as np

COLLECTION, CURVE, IMAGE, TEXT = "Painted cut", "Center line", "Center line image", "painted_cut_setup.json"
COLUMNS, ROWS, ROW_HEIGHT = 600, 5, 4
PASSES = 4                                      # how often the nodes improve their guess of the nearest center point


# ---------------------------------------------------------------- the center line
def curve_points(obj):
    """the curve as a dense line of points, in world space"""
    data = obj.data.copy()
    data.bevel_depth = data.extrude = 0.0
    data.bevel_object = None
    data.resolution_u = 64
    for s in data.splines:
        s.resolution_u = 64
    copy = bpy.data.objects.new("copy", data)
    copy.matrix_world = obj.matrix_world
    bpy.context.scene.collection.objects.link(copy)
    bpy.context.view_layer.update()
    ev = copy.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    p = np.array([obj.matrix_world @ v.co for v in mesh.vertices])
    pieces = len(data.splines)
    ev.to_mesh_clear()
    bpy.data.objects.remove(copy)
    bpy.data.curves.remove(data)
    if pieces != 1:
        sys.exit("the center line has to be one single spline, this curve has %d" % pieces)
    keep = np.r_[True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-7]
    return p[keep]


class CenterLine:
    """position, direction and up at any distance along a line of points"""
    def __init__(self, points):
        step = np.linalg.norm(np.diff(points, axis=0), axis=1)
        self.at_point = np.r_[0, np.cumsum(step)]
        self.length = self.at_point[-1]
        self.points = points
        # a fine, even table: 4000 steps
        self.s = np.linspace(0, self.length, 4001)
        self.p = np.stack([np.interp(self.s, self.at_point, points[:, k]) for k in range(3)], 1)
        w = 9                                   # take out the small corners between the points of the curve
        pad = np.pad(self.p, ((w, w), (0, 0)), mode="reflect", reflect_type="odd")
        kernel = np.hanning(2 * w + 3)[1:-1]
        self.p = np.stack([np.convolve(pad[:, k], kernel / kernel.sum(), "valid") for k in range(3)], 1)
        t = np.gradient(self.p, axis=0)
        self.t = t / np.linalg.norm(t, axis=1, keepdims=True)
        # up: as close to world up as possible at the start, then carried along without twisting
        start = np.array([0., 0., 1.]) if abs(self.t[0][2]) < .9 else np.array([0., 1., 0.])
        self.up = np.zeros_like(self.t)
        last = start
        for i, d in enumerate(self.t):
            last = last - d * last.dot(d)
            last = self.up[i] = last / np.linalg.norm(last)

    def __call__(self, s):
        """position, direction, up at the distances s"""
        pick = lambda a: np.stack([np.interp(s, self.s, a[:, k]) for k in range(3)], -1)
        unit = lambda a: a / np.linalg.norm(a, axis=-1, keepdims=True)
        return pick(self.p), unit(pick(self.t)), unit(pick(self.up))

    def tightest_bend(self):
        """the smallest radius of the bends"""
        turn = np.linalg.norm(np.diff(self.t, axis=0), axis=1) / np.diff(self.s)
        return 1 / max(turn.max(), 1e-9)

    def nearest(self, q):
        """distance along the line, and distance from it, for each point in q"""
        s, d = np.empty(len(q)), np.empty(len(q))
        for i in range(0, len(q), 2000):
            e = np.linalg.norm(q[i:i + 2000, None] - self.p[None], axis=2)
            k = e.argmin(1)
            s[i:i + 2000], d[i:i + 2000] = self.s[k], e[np.arange(len(k)), k]
        return s, d


def new_curve(points):
    """an editable Bezier curve through the points"""
    data = bpy.data.curves.new(CURVE, "CURVE")
    data.dimensions = "3D"
    s = data.splines.new("BEZIER")
    s.bezier_points.add(len(points) - 1)
    for b, p in zip(s.bezier_points, points):
        b.co = p
        b.handle_left_type = b.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(CURVE, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def radius_at(value, f):
    """value: a number, or a list of [place from 0 to 1, radius], joined by smooth steps"""
    if isinstance(value, (int, float)):
        return np.full(len(f), float(value))
    k = sorted(value)
    x, y = np.array([a for a, _ in k], float), np.array([b for _, b in k], float)
    i = np.clip(np.searchsorted(x, f, "right") - 1, 0, len(x) - 2)
    t = np.clip((f - x[i]) / (x[i + 1] - x[i]), 0, 1)
    return y[i] + (y[i + 1] - y[i]) * t * t * (3 - 2 * t)


def center_image(line, radii):
    """the small image that tells the nodes where the center is. radii: one array of COLUMNS values per tube"""
    s = (np.arange(COLUMNS) + .5) / COLUMNS * line.length
    p, t, u = line(s)
    r = np.zeros((6, COLUMNS))
    r[:len(radii)] = radii
    table = np.ones((ROWS, COLUMNS, 4), "f4")
    table[..., :3] = [p, t, u, r[:3].T, r[3:].T]
    pixels = np.repeat(table, ROW_HEIGHT, 0)
    old = bpy.data.images.get(IMAGE)
    if old:
        bpy.data.images.remove(old)
    img = bpy.data.images.new(IMAGE, COLUMNS, ROWS * ROW_HEIGHT, alpha=False, float_buffer=True, is_data=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(pixels.ravel())
    img.update()
    img.pack()
    return img


# ---------------------------------------------------------------- nodes
class Nodes:
    """a small helper for writing node math"""
    def __init__(self, tree):
        self.t, self.x, self.frame = tree, 0, None

    def step(self, label):
        """the nodes made after this sit in a frame with this label"""
        self.frame = self.t.nodes.new("NodeFrame")
        self.frame.label = self.frame.name = label
        self.frame.label_size = 24

    def add(self, kind, label=""):
        n = self.t.nodes.new(kind)
        n.label = label
        n.location = (self.x, 0)
        n.parent = self.frame
        self.x += 180
        return n

    def put(self, socket, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, socket)
        else:
            socket.default_value = v

    def math(self, op, *a, label=""):
        n = self.add("ShaderNodeMath", label)
        n.operation = op
        for i, v in enumerate(a):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def vec(self, op, *a, scale=None, label=""):
        n = self.add("ShaderNodeVectorMath", label)
        n.operation = op
        for i, v in enumerate(a):
            self.put(n.inputs[i], v)
        if scale is not None:
            self.put(n.inputs["Scale"], scale)
        return n.outputs["Value" if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else "Vector"]

    def xyz(self, *a):
        n = self.add("ShaderNodeCombineXYZ")
        for i, v in enumerate(a):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def group(self, tree, label="", **inputs):
        n = self.add("ShaderNodeGroup", label)
        n.node_tree = tree
        for k, v in inputs.items():
            self.put(n.inputs[k.replace("_", " ")], v)
        return n.outputs


def new_group(name, inputs, outputs):
    old = bpy.data.node_groups.get(name)
    if old:
        bpy.data.node_groups.remove(old)
    g = bpy.data.node_groups.new(name, "ShaderNodeTree")
    for direction, items in (("INPUT", inputs), ("OUTPUT", outputs)):
        for n, kind in items:
            g.interface.new_socket(name=n, in_out=direction, socket_type="NodeSocket" + kind)
    n = Nodes(g)
    return g, n, n.add("NodeGroupInput").outputs


def finish_group(n, **outputs):
    o = n.add("NodeGroupOutput")
    for k, v in outputs.items():
        n.put(o.inputs[k.replace("_", " ")], v)


def group_center(img, length):
    """what the image says at one distance along the center line"""
    names = ("Position", "Direction", "Up", "Radius 1 to 3", "Radius 4 to 6")
    g, n, i = new_group("Center line at", [("Along", "Float")], [(k, "Vector") for k in names])
    u = n.math("DIVIDE", i["Along"], length, label="column")
    out = {}
    for row, name in enumerate(names):
        t = n.add("ShaderNodeTexImage", name)
        t.image, t.interpolation, t.extension = img, "Linear", "EXTEND"
        n.put(t.inputs[0], n.xyz(u, (row + .5) / ROWS, 0.))
        out[name.replace(" ", "_")] = t.outputs[0]
    finish_group(n, **out)
    return g


def group_surface(center):
    """a point on a tube: how far along, and how far around"""
    g, n, _ = new_group("Where on the tube", [], [("Along", "Float"), ("Angle", "Float")])
    a = n.add("ShaderNodeAttribute", "along")
    a.attribute_name = "along"
    s = a.outputs["Fac"]
    c = n.group(center, Along=s)
    d = n.vec("SUBTRACT", here(n)[0], c["Position"], label="from center")
    finish_group(n, Along=s, Angle=angle(n, d, c))
    return g


def here(n):
    """this point, and the direction to the camera, in the tube's own space, so the tube can be moved and turned"""
    geo = n.add("ShaderNodeNewGeometry")
    out = []
    for name, kind in (("Position", "POINT"), ("Incoming", "VECTOR")):
        t = n.add("ShaderNodeVectorTransform", name)
        t.vector_type, t.convert_from, t.convert_to = kind, "WORLD", "OBJECT"
        n.put(t.inputs[0], geo.outputs[name])
        out.append(t.outputs[0])
    return out


def angle(n, d, c):
    side = n.vec("CROSS_PRODUCT", c["Direction"], c["Up"], label="side")
    return n.math("ARCTAN2", n.vec("DOT_PRODUCT", d, side), n.vec("DOT_PRODUCT", d, c["Up"]), label="angle around")


def group_cut(center):
    """steps 1 and 2: the point where a flat cut would be"""
    g, n, _ = new_group("Step back to the cut", [],
                        [("Along", "Float"), ("Angle", "Float"), ("From center", "Float")])
    n.step("1  Follow the line of sight to the tube")
    P, I = here(n)
    a = n.add("ShaderNodeAttribute", "along")
    a.attribute_name = "along"
    s = a.outputs["Fac"]
    n.step("2  Step back to the point closest to the center")

    def back(s):
        """the point on the line of sight closest to the center line, taken as straight near s"""
        c = n.group(center, "center line", Along=s)
        d = n.vec("SUBTRACT", P, c["Position"], label="from center")
        T = c["Direction"]
        v = n.vec("SUBTRACT", I, n.vec("SCALE", T, scale=n.vec("DOT_PRODUCT", I, T)), label="sight, across the tube")
        t = n.math("DIVIDE", n.vec("DOT_PRODUCT", d, v), n.vec("DOT_PRODUCT", v, v), label="how far back")
        return c, n.vec("SUBTRACT", d, n.vec("SCALE", I, scale=t), label="center to cut point")

    for _ in range(PASSES):                     # the stepped-back point is a little further along, so look there again
        c, d = back(s)
        s = n.math("ADD", s, n.vec("DOT_PRODUCT", d, c["Direction"]), label="better guess of along")
    c, d = back(s)
    finish_group(n, Along=s, Angle=angle(n, d, c), From_center=n.vec("LENGTH", d))
    return g


def material(name):
    old = bpy.data.materials.get(name)
    if old:
        bpy.data.materials.remove(old)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, Nodes(m.node_tree)


def one_sided(m, n, color, lit=False):
    """only the side that faces the center is seen. Everything else is clear"""
    n.step("Show only the side that faces in")
    if lit:
        e = n.add("ShaderNodeBsdfPrincipled", "lit by the scene")
        n.put(e.inputs["Base Color"], color)
        e.inputs["Roughness"].default_value = .45
    else:
        e = n.add("ShaderNodeEmission", "flat color, no lighting")
        n.put(e.inputs[0], color)
    clear = n.add("ShaderNodeBsdfTransparent")
    mix = n.add("ShaderNodeMixShader")
    n.put(mix.inputs[0], n.add("ShaderNodeNewGeometry").outputs["Backfacing"])
    n.put(mix.inputs[1], e.outputs[0])
    n.put(mix.inputs[2], clear.outputs[0])
    n.put(n.add("ShaderNodeOutputMaterial").inputs[0], mix.outputs[0])
    return m


def picture(n, layer, along, angle_):
    """the image map at this distance along and this angle around"""
    t = n.add("ShaderNodeTexImage", "image map")
    t.image = layer["_image"]
    u = n.math("DIVIDE", along, layer["_along"], label="across the image")
    v = n.math("MULTIPLY", angle_, layer["_around"] / (2 * math.pi), label="up the image")
    n.put(t.inputs[0], n.xyz(u, v, 0.))
    return t.outputs[0]


def lining_material(layer, surface):
    """the inside surface: an ordinary image map wrapped around the tube"""
    m, n = material(layer["name"])
    if "_image" not in layer:
        color = (*layer["color"], 1)
    else:
        w = n.group(surface, "Where on the tube")
        color = picture(n, layer, w["Along"], w["Angle"])
    if layer.get("light", "soft") == "scene":
        return one_sided(m, n, color, True)
    n.step("Soft light from the upper left, no lamps needed")
    k = n.add("ShaderNodeVectorTransform", "light direction")
    k.vector_type, k.convert_from, k.convert_to = "VECTOR", "CAMERA", "WORLD"
    n.put(k.inputs[0], (-.25, .76, -.60))
    d = n.vec("DOT_PRODUCT", n.add("ShaderNodeNewGeometry").outputs["Normal"], k.outputs[0])
    r = n.add("ShaderNodeMapRange", "darkest to lightest")
    n.put(r.inputs[0], d)
    r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = .336, .80
    if "_image" not in layer:
        rgb = n.add("ShaderNodeRGB")
        rgb.outputs[0].default_value = color
        color = rgb.outputs[0]
    return one_sided(m, n, n.vec("SCALE", color, scale=r.outputs[0]))


def edge_material(layer, number, cut, center):
    """a cut edge. number: which tube this is, counting from 1 at the inside"""
    m, n = material(layer["name"])
    if "_image" not in layer:
        return one_sided(m, n, (*layer["color"], 1))
    n.step("1 and 2  Line of sight, step back to the cut")
    q = n.group(cut, "Step back to the cut")
    n.step("3  Read the image map there")         # every point straight across the cut lands on the same line, so that line is stretched across
    col = picture(n, dict(layer, _image=layer["_cut"]), q["Along"], q["Angle"])
    if "_nuclei" in layer:
        n.step("4  Keep the nucleus near the middle of the layer")
        c = n.group(center, "center line", Along=q["Along"])
        r = []
        for k in (number - 2, number - 1):      # the tube inside this one, and this one
            split = n.add("ShaderNodeSeparateXYZ", "radius of tube %d" % (k + 1))
            n.put(split.inputs[0], c["Radius 1 to 3" if k < 3 else "Radius 4 to 6"])
            r.append(split.outputs[k % 3])
        middle = n.math("MULTIPLY", n.math("ADD", r[0], r[1]), .5, label="middle of the layer")
        far = n.math("ABSOLUTE", n.math("SUBTRACT", q["From center"], middle), label="how far from the middle")
        nucleus = picture(n, dict(layer, _image=layer["_nuclei"]), q["Along"], q["Angle"])
        half = n.math("MULTIPLY", n.math("SUBTRACT", r[1], r[0]), layer.get("nucleus_size", .33), label="half the thickest nucleus")
        near = n.math("LESS_THAN", far, n.math("MULTIPLY", nucleus, half), label="near the middle?")
        mix = n.add("ShaderNodeMix", "color the nucleus")
        mix.data_type = "RGBA"
        n.put(mix.inputs[0], near)
        n.put(mix.inputs[6], col)
        mix.inputs[7].default_value = (*layer.get("nucleus_color", (.162, .016, .027)), 1)
        col = mix.outputs[2]
    for k, v in (("check along", q["Along"]), ("check angle", q["Angle"]), ("check from center", q["From center"])):
        r_ = n.add("NodeReroute", k)            # what the nodes found, handy for checking
        r_.name = k
        n.put(r_.inputs[0], v)
    return one_sided(m, n, col)


# ---------------------------------------------------------------- tubes
def tube(layer, line, radius, coll, sides=256):
    """a tube swept along the center line, facing inward"""
    nx = int(np.clip(line.length / max(radius(np.linspace(0, 1, 50)).mean(), 1e-6) * 24, 200, 2000))
    s = np.linspace(0, line.length, nx + 1)
    p, t, u = line(s)
    side = np.cross(t, u)
    a = np.arange(sides) * 2 * math.pi / sides
    r = radius(s / line.length)
    v = p[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * u[:, None] + np.sin(a)[None, :, None] * side[:, None])
    i, j = np.meshgrid(np.arange(nx), np.arange(sides), indexing="ij")
    at = lambda i, j: i * sides + j % sides
    f = np.stack([at(i, j), at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)], -1).reshape(-1, 4)
    me = bpy.data.meshes.new(layer["name"])
    me.from_pydata(v.reshape(-1, 3), [], f.tolist())
    if me.polygons[0].normal.dot(me.polygons[0].center - type(me.polygons[0].center)(p[0])) > 0:
        me.flip_normals()
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    me.attributes.new("along", "FLOAT", "POINT").data.foreach_set("value", np.repeat(s, sides).astype("f4"))
    obj = bpy.data.objects.new(layer["name"], me)
    coll.objects.link(obj)
    return obj


def own_tube(layer, line):
    """a tube that is already in the scene: write its "along" attribute, measure its radius, and check it"""
    obj = bpy.data.objects.get(layer["object"])
    if obj is None or obj.type != "MESH":
        sys.exit("no mesh object called " + layer["object"])
    if any(abs(obj.matrix_world[i][j] - (i == j)) > 1e-5 for i in range(4) for j in range(4)):
        sys.exit("%s: apply its location, rotation and scale first (Ctrl A, All Transforms)" % obj.name)
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    v = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", v)
    v = v.reshape(-1, 3)
    c = np.empty(len(me.polygons) * 3)
    k = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get("center", c)
    me.polygons.foreach_get("normal", k)
    ev.to_mesh_clear()
    if len(v) != len(obj.data.vertices):
        sys.exit("%s: a modifier changes the number of points. Apply it first" % obj.name)
    s, d = line.nearest(v)
    sc, _ = line.nearest(c.reshape(-1, 3))
    outward = ((c.reshape(-1, 3) - line(sc)[0]) * k.reshape(-1, 3)).sum(1)
    if (outward > 0).mean() > .5:
        sys.exit("%s faces outward. Flip its normals, so it faces the center line" % obj.name)
    a = obj.data.attributes.get("along") or obj.data.attributes.new("along", "FLOAT", "POINT")
    a.data.foreach_set("value", s.astype("f4"))
    order = np.argsort(s)
    bins = np.linspace(0, line.length, 61)
    mid, val = [], []
    for b0, b1 in zip(bins, bins[1:]):
        w = d[(s >= b0) & (s <= b1)]
        if len(w):
            mid.append((b0 + b1) / 2 / line.length)
            val.append(np.median(w))
            if w.max() - w.min() > .25 * np.median(w):
                print("NOTE %s is not round near %.2f of its length: radius %.3f to %.3f" % (obj.name, mid[-1], w.min(), w.max()))
    obj.data.materials.clear()
    layer["name"] = layer.get("name", obj.name)
    return obj, (lambda f, x=np.array(mid), y=np.array(val): np.interp(f, x, y))


# ---------------------------------------------------------------- all of it
def find_image(setup, folder, path):
    """an image map, packed into the scene. Setup remembers the name Blender gave it, so an update finds it again without the file"""
    names = setup.setdefault("packed", {})
    if path not in names:
        img = bpy.data.images.load(os.path.join(folder, path))
        img.name = os.path.basename(path)
        img.pack()
        img.filepath = "//" + os.path.basename(path)
        names[path] = img.name
    return bpy.data.images[names[path]]


def build(setup, folder):
    S = bpy.context.scene
    old = bpy.data.collections.get(COLLECTION)
    if old:
        for o in list(old.objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(old)
    coll = bpy.data.collections.new(COLLECTION)
    S.collection.children.link(coll)
    c = setup["center"]
    if isinstance(c, str):
        curve = bpy.data.objects.get(c)
        if curve is None or curve.type != "CURVE":
            sys.exit("no curve called " + c)
    else:
        curve = bpy.data.objects.get(CURVE) or new_curve(c)
    curve.hide_render = True
    line = CenterLine(curve_points(curve))
    layers = [dict(q) for q in setup["layers"]]
    if not 2 <= len(layers) <= 6:
        sys.exit("give 2 to 6 layers, from the inside out")

    tubes, radii = [], []
    f = (np.arange(COLUMNS) + .5) / COLUMNS
    for q in layers:
        if "object" in q:
            obj, r = own_tube(q, line)
        else:
            r = lambda x, v=q["radius"]: radius_at(v, x)
            obj = tube(q, line, r, coll)
        tubes.append(obj)
        radii.append(r(f))
    for a, b, q in zip(radii, radii[1:], layers[1:]):
        if (b <= a).any():
            sys.exit("%s has to be bigger than the tube inside it everywhere" % q["name"])
    bend = line.tightest_bend()
    print("center line %.3f long, tightest bend radius %.3f, largest tube radius %.3f" % (line.length, bend, radii[-1].max()))
    if bend < radii[-1].max():
        sys.exit("STOP the center line bends tighter than the largest tube is wide, so the tubes would run through themselves. Bend it less, or make the tubes thinner")
    if bend < 1.3 * radii[-1].max():
        print("NOTE the bend is tight for tubes this wide. Look closely at the inside of the bend")

    r0 = float(np.median(radii[0]))
    for q in layers:
        if "image" in q or ("image" in setup and q is layers[1]) or ("image" in setup and q is layers[0] and "color" not in q):
            path = q.get("image", setup.get("image"))
            img = find_image(setup, folder, path)
            q["_image"], q["_around"] = img, int(q.get("image_around", setup.get("image_around", 1)))
            q["_along"] = float(q.get("image_along", setup.get("image_along", 0)) or img.size[0] / img.size[1] * 2 * math.pi * r0 / q["_around"])
            for k, key, what in (("image_cut", "_cut", False), ("image_nuclei", "_nuclei", True)):
                more = q.get(k, setup.get(k) if "image" not in q else None)
                if more:
                    q[key] = find_image(setup, folder, more)
                    if what:
                        q[key].colorspace_settings.name = "Non-Color"      # numbers, not a color: how thick the nucleus is
            q.setdefault("_cut", img)
        elif "color" not in q:
            sys.exit("%s needs an image or a color" % q["name"])

    center = group_center(center_image(line, np.array(radii)), line.length)
    surface, cut = group_surface(center), group_cut(center)
    for i, (q, o) in enumerate(zip(layers, tubes)):
        o.data.materials.append(lining_material(q, surface) if i == 0 else edge_material(q, i + 1, cut, center))
        o["painted_cut_layer"] = i + 1
    t = bpy.data.texts.get(TEXT) or bpy.data.texts.new(TEXT)
    t.clear()
    keep = dict(setup, center=curve.name)
    t.write(json.dumps(keep, indent=1))
    return line, radii


def camera(setup, line, radii):
    """a camera on a rig at the middle of the tube. Turn the rig to look around it"""
    from mathutils import Vector
    S, k = bpy.context.scene, setup.get("camera", {})
    axis = Vector(line.p[-1] - line.p[0]).normalized()
    look = Vector(k.get("look_at", line.p[len(line.p) // 2]))
    way = Vector(k.get("from", (0, -1, 0)))
    way = (way - axis * way.dot(axis)).normalized()
    rig = bpy.data.objects.new("Camera rig (turn this)", None)
    S.collection.objects.link(rig)
    data = bpy.data.cameras.new("Camera")
    data.lens = k.get("lens", 100)
    cam = bpy.data.objects.new("Camera", data)
    S.collection.objects.link(cam)
    up = way.cross(axis)
    if up.z < 0 or (abs(up.z) < 1e-6 and up.y < 0):
        axis, up = -axis, -up
    m = rig.matrix_world.copy()
    for i in range(3):                          # rig: X along the tube, Z up, camera on its -Y side
        m[i][0], m[i][1], m[i][2], m[i][3] = axis[i], -way[i], up[i], look[i]
    rig.matrix_world = m
    cam.parent = rig
    cam.location = (0, -k.get("distance", 11 * float(radii[-1].max())), 0)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    S.camera = cam
    if "turn" in k:                             # degrees around the tube, from and to
        spin = bpy.data.objects.new("Camera turn", None)
        S.collection.objects.link(spin)
        spin.parent, cam.parent = rig, spin
        S.frame_start, S.frame_end = 1, int(k.get("frames", 72))
        for frame, deg in zip((S.frame_start, S.frame_end), k["turn"]):
            spin.rotation_euler = (math.radians(deg), 0, 0)
            spin.keyframe_insert("rotation_euler", frame=frame)


def main():
    a = sys.argv[sys.argv.index("--") + 1:]
    if len(a) != 2:
        sys.exit(__doc__)
    out = os.path.abspath(a[1])
    if os.path.exists(out):
        sys.exit("already there, not replaced: " + out)
    S = bpy.context.scene
    if a[0] == "update":
        t = bpy.data.texts.get(TEXT)
        if t is None:
            sys.exit("this scene was not made by painted_cut.py")
        setup, folder, fresh = json.loads(t.as_string()), "", False
    else:
        setup, folder = json.load(open(a[0])), os.path.dirname(os.path.abspath(a[0]))
        fresh = not bpy.data.filepath
        if fresh:
            for o in list(bpy.data.objects):
                bpy.data.objects.remove(o)
    line, radii = build(setup, folder)
    if S.camera is None:
        camera(setup, line, radii)
    S.cycles.transparent_max_bounces = max(S.cycles.transparent_max_bounces, 32)
    if fresh:
        S.render.engine = "CYCLES"
        S.cycles.samples, S.cycles.use_denoising = 64, False
        S.view_settings.view_transform, S.view_settings.look = "Standard", "None"      # the image map keeps its own colors
        S.render.film_transparent = True
        S.render.resolution_x, S.render.resolution_y = setup.get("size", (1920, 1080))
    S.render.filepath = "//render/" if fresh else S.render.filepath
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print("SAVED", out)


if __name__ == "__main__":
    main()
