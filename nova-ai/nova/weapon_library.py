"""Original procedural hard-surface meshes for the Skin Studio preview."""

from math import cos, dist, hypot, pi, sin, sqrt


MODELS = {
    "rifle": "Rifle",
    "pistol": "Pistol",
    "smg": "Compact SMG",
    "sniper": "Precision Rifle",
    "shotgun": "Pump Shotgun",
}


class _Mesh:
    def __init__(self):
        self.vertices = []
        self.uvs = []
        self.triangles = []
        self.edges = set()
        self.islands = []

    def ring(self, points):
        start = len(self.vertices)
        self.vertices.extend(points)
        return list(range(start, len(self.vertices)))

    def island(self, points):
        points = tuple(points)
        left, bottom = min(x for x, _ in points), min(y for _, y in points)
        points = tuple((x - left, y - bottom) for x, y in points)
        start = len(self.uvs)
        self.uvs.extend(points)
        self.islands.append((max(x for x, _ in points), max(y for _, y in points), start, len(self.uvs)))
        return list(range(start, len(self.uvs)))

    def face(self, vertices, uvs):
        for i in range(1, len(vertices) - 1):
            self.triangles.append((vertices[0], vertices[i], vertices[i + 1], uvs[0], uvs[i], uvs[i + 1]))
        for a, b in zip(uvs, uvs[1:] + uvs[:1]):
            self.edges.add((min(a, b), max(a, b)))

    def strip(self, rings, perimeter, distances):
        width = len(rings[0]) + 1
        uv = self.island((x, y) for y in distances for x in perimeter)
        for j, (a, b) in enumerate(zip(rings, rings[1:])):
            for i in range(width - 1):
                next_i = (i + 1) % (width - 1)
                k = j * width + i
                self.face([a[i], a[next_i], b[next_i], b[i]], [uv[k], uv[k + 1], uv[k + width + 1], uv[k + width]])

    def prism(self, outline, depth, bevel=.05, z=0):
        """Extrude a convex silhouette with chamfered rims."""
        points = list(outline)
        closed = points[1:] + points[:1]
        if sum(x * v - y * u for (x, y), (u, v) in zip(points, closed)) < 0:
            points.reverse()
        cx = sum(x for x, _ in points) / len(points)
        cy = sum(y for _, y in points) / len(points)
        rx = max(abs(x - cx) for x, _ in points)
        ry = max(abs(y - cy) for _, y in points)
        bevel = min(bevel, depth * .32, rx * .24, ry * .24)
        inner = [(x - (x - cx) * bevel / rx, y - (y - cy) * bevel / ry) for x, y in points]
        sections = [(inner, z - depth / 2), (points, z - depth / 2 + bevel),
                    (points, z + depth / 2 - bevel), (inner, z + depth / 2)]
        rings = [self.ring((x, y, top) for x, y in profile) for profile, top in sections]
        bend = hypot(bevel, bevel)
        width = [0]
        for a, b in zip(points, points[1:] + points[:1]):
            width.append(width[-1] + dist(a, b))
        self.strip(rings, width, [0, bend, bend + depth - 2 * bevel, 2 * bend + depth - 2 * bevel])
        self.face(rings[0][::-1], self.island([(-x, y) for x, y in inner])[::-1])
        self.face(rings[-1], self.island(inner))

    def box(self, x0, x1, y0, y1, depth, bevel=.05, z=0):
        self.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], depth, bevel, z)

    def beam(self, a, b, width, depth):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = hypot(dx, dy)
        x, y = -dy * width / (2 * length), dx * width / (2 * length)
        self.prism([(a[0] + x, a[1] + y), (b[0] + x, b[1] + y),
                    (b[0] - x, b[1] - y), (a[0] - x, a[1] - y)], depth, .03)

    def round(self, stations, y, z=0, count=12):
        """Build a faceted housing along the model's long axis."""
        angles = [(cos(i * 2 * pi / count), sin(i * 2 * pi / count)) for i in range(count)]
        rings = [self.ring((x, y + radius * c, z + radius * s) for c, s in angles) for x, radius in stations]
        lengths = [0]
        for a, b in zip(stations, stations[1:]):
            lengths.append(lengths[-1] + dist(a, b))
        circumference = 2 * pi * max(r for _, r in stations)
        self.strip(rings, [circumference * i / count for i in range(count + 1)], lengths)
        for ring, (_, radius), direction in ((rings[0], stations[0], -1), (rings[-1], stations[-1], 1)):
            uv = self.island((direction * radius * c, radius * s) for c, s in angles)
            self.face(ring[::direction], uv[::direction])

    def finish(self, name):
        margin = .065
        islands = sorted(self.islands, key=lambda item: item[1], reverse=True)
        size = max(max(w for w, _, _, _ in islands) + 2 * margin,
                   sqrt(sum((w + margin) * (h + margin) for w, h, _, _ in islands)))
        while True:
            x = y = margin
            height = 0
            positions = []
            for w, h, _, _ in islands:
                if x + w + margin > size:
                    x, y, height = margin, y + height + margin, 0
                positions.append((x, y))
                x += w + margin
                height = max(height, h)
            if y + height + margin <= size:
                break
            size *= 1.08
        for (_, _, start, end), (x, y) in zip(islands, positions):
            for i in range(start, end):
                u, v = self.uvs[i]
                self.uvs[i] = ((u + x) / size, (v + y) / size)
        return {"v": self.vertices, "vt": self.uvs, "tris": self.triangles, "edges": sorted(self.edges), "name": name}


def _guard(m, back, front, top, floor):
    points = [(back, top), (back + .22, floor), (front - .18, floor), (front, top)]
    for a, b in zip(points, points[1:]):
        m.beam(a, b, .13, .33)
    trigger = back + (front - back) * .41
    m.beam((trigger, top + .04), (trigger + .15, floor + .24), .12, .17)


def _sight(m, x, y):
    m.box(x - .19, x + .19, y, y + .1, .52)
    for side in (-1, 1):
        m.box(x - .12, x + .12, y + .07, y + .22, .13, z=side * .16)


def _side_ribs(m, start, step, count, y, height, depth, width=.11):
    for i in range(count):
        x = start + i * step
        for side in (-1, 1):
            m.prism([(x, y), (x + width, y), (x + width + .10, y + height), (x + .10, y + height)],
                    .075, .025, side * depth)


def _rifle(m):
    m.prism([(-5.07, -.31), (-5.0, .66), (-3.95, .72), (-3.13, .44),
             (-3.10, .12), (-4.08, -.14)], .68, .09)
    m.box(-5.18, -4.97, -.35, .68, .72, .08)
    m.box(-3.40, -2.02, .16, .50, .49)
    m.prism([(-2.65, -.38), (-1.1, -.57), (.89, -.53), (1.14, -.14),
             (1.14, .72), (-2.60, .72)], .77, .11)
    m.prism([(.78, -.45), (3.46, -.34), (3.62, -.12), (3.62, .55),
             (.83, .59)], .68, .10)
    m.round([(3.42, .20), (3.59, .19), (4.39, .15), (4.48, .22),
             (4.91, .22), (5.04, .15)], .26)
    m.prism([(-1.92, -.38), (-1.34, -.46), (-1.57, -1.89),
             (-2.22, -1.95), (-2.30, -1.72)], .53, .10)
    m.prism([(-.38, -.41), (.50, -.40), (1.30, -1.85), (1.29, -2.10),
             (.42, -2.14), (-.01, -1.27)], .55, .12)
    for side in (-1, 1):
        m.prism([(-2.25, .01), (-.12, .01), (.19, .24), (.19, .53), (-2.25, .53)],
                .075, .035, side * .39)
        m.prism([(.04, -.72), (.43, -.71), (1.11, -1.88), (.62, -1.92), (.24, -1.30)],
                .07, .03, side * .29)
    _guard(m, -1.51, -.27, -.48, -1.13)
    _side_ribs(m, 1.26, .34, 6, -.16, .39, .34)
    _sight(m, -2.16, .71)
    _sight(m, 3.21, .55)


def _pistol(m):
    m.prism([(-3.45, .42), (2.80, .42), (3.03, .65), (3.08, 1.22),
             (2.91, 1.46), (-3.27, 1.46), (-3.48, 1.21)], .77, .12)
    m.prism([(-3.29, -.11), (-1.84, -.25), (.47, -.20), (2.77, -.04),
             (2.96, .49), (-3.29, .54)], .66, .10)
    m.prism([(-3.31, .07), (-2.30, -.14), (-1.23, -.38), (-1.70, -2.63),
             (-1.89, -2.85), (-3.35, -2.84), (-3.55, -2.60)], .76, .15)
    m.box(-3.50, -1.65, -2.93, -2.75, .81, .06)
    _guard(m, -1.59, .38, -.19, -.98)
    _side_ribs(m, -3.14, .21, 6, .61, .57, .39)
    _side_ribs(m, 1.70, .21, 4, .61, .57, .39)
    for side in (-1, 1):
        m.prism([(-3.14, -.52), (-1.71, -.61), (-2.0, -2.55), (-3.28, -2.53)],
                .088, .04, side * .39)
        m.box(-.82, .50, .83, 1.15, .06, .04, side * .39)
    _sight(m, -2.81, 1.46)
    m.box(2.29, 2.55, 1.42, 1.64, .19, .04)
    m.round([(2.91, .22), (3.10, .22), (3.19, .17)], .94)


def _smg(m):
    m.prism([(-2.30, -.45), (1.85, -.42), (2.20, -.17), (2.20, .65),
             (1.95, .90), (-2.19, .90), (-2.44, .49)], .83, .12)
    m.beam((-2.39, .29), (-4.05, .57), .30, .45)
    m.beam((-4.05, -.52), (-2.42, .03), .22, .43)
    m.box(-4.23, -3.97, -.62, .70, .58, .09)
    m.prism([(-1.69, -.37), (-1.00, -.47), (-1.27, -1.87),
             (-1.47, -2.06), (-2.05, -1.98), (-2.10, -1.80)], .56, .10)
    m.prism([(-.43, -.39), (.25, -.38), (.47, -2.37), (.37, -2.48),
             (-.28, -2.50), (-.45, -2.38)], .57, .08)
    _guard(m, -1.13, -.40, -.46, -1.02)
    m.round([(2.06, .24), (2.45, .23), (2.79, .23), (2.91, .18)], .31)
    m.box(-1.93, 1.75, .86, 1.01, .58)
    _sight(m, -1.74, 1.00)
    _sight(m, 1.50, 1.00)
    _side_ribs(m, .68, .29, 5, -.17, .66, .43, .13)
    _side_ribs(m, -.32, .24, 3, -2.29, .97, .29, .08)
    for side in (-1, 1):
        m.box(-1.86, -.45, .16, .54, .08, .05, side * .42)


def _sniper(m):
    m.prism([(-5.8, -.71), (-5.77, .39), (-4.17, .60),
             (-2.67, .27), (-2.74, -.18)], .70, .13)
    m.box(-5.99, -5.75, -.78, .43, .74, .085)
    m.box(-5.30, -3.79, .45, .69, .65, .09)
    m.prism([(-3.20, -.52), (-2.59, -.55), (-2.70, -1.62),
             (-3.48, -1.67), (-3.51, -1.42)], .55, .09)
    m.prism([(-3.19, -.52), (.91, -.63), (3.18, -.35), (3.19, .51),
             (-3.10, .58)], .73, .12)
    m.box(-2.89, 1.01, .40, .80, .70, .075)
    m.round([(1.30, .24), (2.03, .23), (3.40, .18), (5.42, .17),
             (5.49, .26), (5.99, .26), (6.10, .21)], .52)
    m.prism([(-1.63, -.56), (-.56, -.55), (-.43, -1.36), (-1.60, -1.38)],
            .54, .10)
    _guard(m, -2.80, -1.58, -.52, -1.18)
    for x in (-2.02, -.54):
        m.box(x - .18, x + .18, .78, 1.39, .49, .07)
    m.round([(-3.28, .36), (-3.15, .43), (-2.54, .43), (-2.20, .26),
             (-.19, .26), (.16, .45), (.94, .45), (1.08, .39)], 1.45, count=16)
    m.box(-1.38, -1.06, 1.61, 1.88, .42, .055)
    _side_ribs(m, 1.42, .32, 5, -.24, .42, .37)
    for side in (-1, 1):
        m.box(-2.40, -.19, .46, .69, .06, .03, side * .36)


def _shotgun(m):
    m.prism([(-5.33, -.97), (-5.27, .29), (-4.54, .46), (-3.40, .31),
             (-2.23, .04), (-2.28, -.31)], .73, .13)
    m.box(-5.52, -5.28, -.99, .31, .80, .085)
    m.prism([(-2.76, -.51), (.56, -.52), (.80, -.31), (.80, .70),
             (-2.39, .73), (-2.76, .49)], .82, .12)
    m.round([(.52, .26), (1.17, .24), (4.95, .20), (5.46, .20), (5.56, .17)], .46)
    m.round([(.53, .20), (4.72, .20), (4.86, .17)], -.02)
    m.prism([(.83, -.48), (3.66, -.46), (3.92, -.24), (3.89, .11),
             (3.66, .31), (.83, .30), (.70, .08)], .76, .13)
    _side_ribs(m, .96, .28, 10, -.32, .47, .39)
    _guard(m, -2.21, -.92, -.48, -1.12)
    m.box(4.68, 5.11, .62, .73, .26, .04)
    for side in (-1, 1):
        m.box(-1.92, -.03, .09, .45, .065, .045, side * .42)


_BUILDERS = {"rifle": _rifle, "pistol": _pistol, "smg": _smg, "sniper": _sniper, "shotgun": _shotgun}


def build(slug):
    """Return a fresh preview mesh in the format produced by skins.parse_obj."""
    name = MODELS[slug]
    mesh = _Mesh()
    _BUILDERS[slug](mesh)
    return mesh.finish(name)
