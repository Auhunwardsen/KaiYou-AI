"""Original, seeded finishes for the Skin Studio layer stack."""
from dataclasses import dataclass
import math
from pathlib import Path
import random
from uuid import uuid4

from nova import skins


@dataclass(frozen=True)
class Material:
    label: str
    colors: tuple[str, ...]
    roughness: int
    metal: int
    surface: str


_MATERIALS = {
    "brushed-titanium": Material("Brushed Titanium", ("#252c36", "#8096a9", "#d9e2e9"), 103, 255, "brushed"),
    "blackened-steel": Material("Blackened Steel", ("#101115", "#313541", "#7c8590"), 120, 255, "brushed"),
    "satin-brass": Material("Satin Brass", ("#50341a", "#a98045", "#e1c58a"), 123, 255, "brushed"),
    "bead-blasted-aluminum": Material("Bead-blasted Aluminum", ("#535c67", "#8c989f", "#c3cdd0"), 169, 255, "pebbled"),
    "ceramic-graphite": Material("Graphite Ceramic", ("#121518", "#2c3034", "#565957"), 210, 0, "pebbled"),
    "carbon-composite": Material("Carbon Composite", ("#101418", "#222a34", "#465562"), 145, 0, "woven"),
}

MATERIALS = {key: material.label for key, material in _MATERIALS.items()}
PATTERNS = {
    "aurora-fold": "Aurora Fold",
    "copper-fault": "Copper Fault",
    "prism-shards": "Prism Shards",
    "glacier-contours": "Glacier Contours",
    "thermal-bloom": "Thermal Bloom",
    "verdigris-tide": "Verdigris Tide",
}


def _color_ramp(field, colors):
    stops = [skins.hex_rgb(color) for color in colors]
    channels = [[], [], []]
    for tone in range(256):
        position = tone * (len(stops) - 1) / 255
        left = min(int(position), len(stops) - 2)
        weight = position - left
        for i, channel in enumerate(channels):
            channel.append(round(stops[left][i] * (1 - weight) + stops[left + 1][i] * weight))
    return skins.Image.merge("RGB", tuple(field.point(channel) for channel in channels))


def _grain(image, rng, amount):
    pixels = image.width * image.height
    grit = skins.Image.frombytes("L", image.size, rng.randbytes(pixels))
    grit = grit.point([128 + round((n - 128) * amount / 128) for n in range(256)]).convert("RGB")
    return skins.ImageChops.add(image, grit, offset=-128)


def _material(material, size, seed, rng):
    if material.surface == "woven":
        return skins.render_pattern("carbon", size, size, seed, scale=0.78,
                                    colors=list(material.colors[:2])).convert("RGB")
    field = skins._noise(size, size, seed, 5, octaves=3)
    if material.surface == "brushed":
        # Long scratches with independent fine rows and slower vertical variation.
        strip = skins.Image.frombytes("L", (48, size), rng.randbytes(48 * size))
        strip = strip.resize((size * 2, size), skins.Image.BICUBIC).crop((0, 0, size, size))
        field = skins.Image.blend(field, strip, 0.63)
    return _color_ramp(field, material.colors)


def _field(size, seed, fn):
    side = min(384, size)
    texture = skins._noise(side, side, seed, 5, octaves=5).tobytes()
    values = bytearray(side * side)
    for i, noise in enumerate(texture):
        y, x = divmod(i, side)
        value = fn(x / side, y / side, noise / 255)
        values[i] = round(255 * max(0.0, min(1.0, value)))
    return skins.Image.frombytes("L", (side, side), bytes(values)).resize((size, size), skins.Image.BICUBIC)


def _shards(size, rng):
    side = min(1536, size)
    colors = ["#131a31", "#233557", "#374c82", "#3a8090", "#57b0a1", "#af765d", "#e3bc79", "#ddd9bf"]
    field = skins.Image.new("RGB", (side, side), colors[0])
    draw = skins.ImageDraw.Draw(field)
    cells = 13
    step = side / cells
    nodes = [[(round((x + rng.uniform(-.35, .35)) * step), round((y + rng.uniform(-.35, .35)) * step))
              for x in range(-1, cells + 2)] for y in range(-1, cells + 2)]
    for y, row in enumerate(nodes[:-1]):
        for x, (a, b) in enumerate(zip(row, row[1:])):
            c, d = nodes[y + 1][x:x + 2]
            triangles = ((a, b, c), (b, d, c)) if rng.randrange(2) else ((a, b, d), (a, d, c))
            first = rng.choices(colors, weights=(5, 9, 8, 7, 5, 4, 2, 1))[0]
            second = rng.choice(colors[:6]) if rng.random() < 0.35 else first
            for triangle, color in zip(triangles, (first, second)):
                draw.polygon(triangle, fill=color, outline="#232e3c", width=max(1, side // 700))
    return field.resize((size, size), skins.Image.LANCZOS)


def _pattern(preset, size, seed, rng):
    phase = rng.random() * math.tau
    if preset == "aurora-fold":
        field = _field(size, seed, lambda x, y, n: .51 + .42 * math.sin(36*x + 8*y + 3*math.sin(7*y + phase) + 6*n))
        colors = ("#10122c", "#292a69", "#4788a0", "#7ee3b2", "#edcae6")
    elif preset == "copper-fault":
        field = _field(size, seed, lambda x, y, n: n*.26 + .74 * math.exp(-16*abs(math.sin(12*n + 3*x - 3*y + phase))))
        colors = ("#111418", "#272c31", "#533523", "#c2764c", "#f4d8a5")
    elif preset == "glacier-contours":
        field = _field(size, seed, lambda x, y, n: n*.71 + .29 * math.exp(-17*abs(math.sin(29*n + 3*x + phase))))
        colors = ("#122937", "#235568", "#4a8d9a", "#87c7cc", "#edf7e4")
    elif preset == "thermal-bloom":
        field = _field(size, seed, lambda x, y, n: .52 + .46 * math.cos(13*math.hypot(x-.37, y-.58) + 5*n + phase))
        colors = ("#151b38", "#46224b", "#962e59", "#d65f42", "#ffc681")
    elif preset == "verdigris-tide":
        field = _field(size, seed, lambda x, y, n: .5 + .48 * math.tanh(5*(n-.48) + .9*math.sin(16*y - 7*x + phase)))
        colors = ("#211d1c", "#735244", "#bf885f", "#356e72", "#91bca6")
    else:
        return _shards(size, rng)
    return _color_ramp(field, colors)


def render_finish(preset, size, *, seed=1):
    """Generate only the preset's base-color artwork, at the requested size."""
    if preset not in MATERIALS and preset not in PATTERNS:
        raise ValueError(f"Unknown finish preset: {preset}")
    if not 1 <= size <= max(skins.SIZES):
        raise ValueError("Finish size is outside the supported range")
    skins._need_pil()
    seed = int(seed)
    rng = random.Random(seed)
    if preset in _MATERIALS:
        material = _MATERIALS[preset]
        return _grain(_material(material, size, seed, rng), rng, 5)
    return _grain(_pattern(preset, size, seed, rng), rng, 4)


def apply_preset(doc, folder, preset, *, seed=1):
    """Insert the selected finish above the current stack and return the new layers."""
    pixels = render_finish(preset, int(doc.get("size", 2048)), seed=seed)
    label = MATERIALS.get(preset) or PATTERNS[preset]
    layer_id = "L" + uuid4().hex
    relative = f"layers/{layer_id}.png"
    layers = [skins.new_layer("image", name=label, id=layer_id, params={"path": relative})]
    if preset in _MATERIALS:
        material = _MATERIALS[preset]
        for target, tone in (("roughness", material.roughness), ("material", material.metal)):
            layers.append(skins.new_layer("solid", name=f"{label} · {target.capitalize()}", target=target,
                                          params={"color": skins.rgb_hex((tone, tone, tone))}))
    path = Path(folder) / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    output = path.open("xb")
    try:
        with output:
            pixels.save(output, format="PNG", compress_level=4)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    doc.setdefault("layers", [])[0:0] = layers
    return layers
