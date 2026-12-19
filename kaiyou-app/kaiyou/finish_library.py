"""Original, seeded finishes for the Skin Studio layer stack."""
from dataclasses import dataclass
import math
from pathlib import Path
import random
from uuid import uuid4

from kaiyou import skins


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
    """Scalar field resized to `size`. `fn(x, y, noise, m)` gets numbers (m is math) or whole arrays (m is numpy):
    write it with m.sin / m.exp / ... so the same formula runs once over the grid when numpy is there."""
    side = min(384, size)
    texture = skins._noise(side, side, seed, 5, octaves=5).tobytes()
    np = skins.np
    if np is not None:
        try:
            coord = np.arange(side, dtype=np.float64) / side
            noise = np.frombuffer(texture, dtype=np.uint8).reshape(side, side) / 255
            value = np.broadcast_to(fn(coord[None, :], coord[:, None], noise, np), (side, side))
            values = np.rint(255 * np.clip(value, 0.0, 1.0)).astype(np.uint8)
            return skins.Image.frombytes("L", (side, side), values.tobytes()).resize((size, size), skins.Image.BICUBIC)
        except (ValueError, TypeError, FloatingPointError):
            pass  # a formula numpy cannot take as arrays: the per-pixel loop below gives the same picture
    values = bytearray(side * side)
    for i, noise in enumerate(texture):
        y, x = divmod(i, side)
        value = fn(x / side, y / side, noise / 255, math)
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
        field = _field(size, seed, lambda x, y, n, m: .51 + .42 * m.sin(36*x + 8*y + 3*m.sin(7*y + phase) + 6*n))
        colors = ("#10122c", "#292a69", "#4788a0", "#7ee3b2", "#edcae6")
    elif preset == "copper-fault":
        field = _field(size, seed, lambda x, y, n, m: n*.26 + .74 * m.exp(-16*abs(m.sin(12*n + 3*x - 3*y + phase))))
        colors = ("#111418", "#272c31", "#533523", "#c2764c", "#f4d8a5")
    elif preset == "glacier-contours":
        field = _field(size, seed, lambda x, y, n, m: n*.71 + .29 * m.exp(-17*abs(m.sin(29*n + 3*x + phase))))
        colors = ("#122937", "#235568", "#4a8d9a", "#87c7cc", "#edf7e4")
    elif preset == "thermal-bloom":
        field = _field(size, seed, lambda x, y, n, m: .52 + .46 * m.cos(13*m.hypot(x-.37, y-.58) + 5*n + phase))
        colors = ("#151b38", "#46224b", "#962e59", "#d65f42", "#ffc681")
    elif preset == "verdigris-tide":
        field = _field(size, seed, lambda x, y, n, m: .5 + .48 * m.tanh(5*(n-.48) + .9*m.sin(16*y - 7*x + phase)))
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


# ------------------------------------------------------------------ material generator
# Each kind: label, default base/accent color, roughness (0 glossy..255 rough), metal mask (0..255),
# pearlescent mask (0..255), suggested CS2 pearlescent scale, and the surface it draws.
GENERATOR = {
    "chrome":        ("Chrome",              "#c9ced6", "#6f7c8c", 12, 255, 0, 0.0, "chrome"),
    "polished-gold": ("Polished Gold",       "#d4a63c", "#7a5414", 38, 255, 0, 0.0, "chrome"),
    "brushed-metal": ("Brushed Metal",       "#8d96a0", "#3e454e", 95, 255, 0, 0.0, "brushed"),
    "candy":         ("Candy Metallic",      "#b3122e", "#ff5a6e", 34, 255, 70, 0.6, "flake"),
    "metal-flake":   ("Metal Flake",         "#1f4fb4", "#9cc4ff", 58, 200, 90, 0.8, "flake"),
    "pearlescent":   ("Pearlescent Paint",   "#e9e4ea", "#7fd6ff", 52, 0, 255, 2.5, "smooth"),
    "iridescent":    ("Iridescent / Oil Slick", "#3a2a7a", "#25c7a8", 38, 255, 255, 4.0, "oil"),
    "anodized":      ("Anodized",            "#1fa3c9", "#0c4a66", 76, 255, 40, 0.5, "mottle"),
    "gloss-paint":   ("Gloss Paint",         "#d9661c", "#ffffff", 28, 0, 0, 0.0, "smooth"),
    "matte-paint":   ("Matte Paint",         "#3d4a35", "#20271b", 215, 0, 0, 0.0, "smooth"),
    "worn-rust":     ("Worn Rust",           "#7a3f1d", "#c27a3a", 205, 90, 0, 0.0, "rust"),
    "carbon-fiber":  ("Carbon Fiber",        "#1a1e24", "#3a4554", 70, 0, 0, 0.0, "carbon"),
}
GENERATOR_LABELS = {key: v[0] for key, v in GENERATOR.items()}


def generator_defaults(kind):
    label, base, accent, rough, metal, pearl, pscale, _surface = GENERATOR[kind]
    return {"base": base, "accent": accent, "roughness": rough, "metal": metal, "pearl": pearl,
            "pearl_scale": pscale, "flake": 0.35, "scale": 1.0, "seed": 1}


def _shade(rgb, k):
    return tuple(max(0, min(255, round(c * k))) for c in rgb)


def _hex(rgb):
    return skins.rgb_hex(rgb)


def _hue_cycle(base, accent, n=6):
    """Colors from base to accent and around the hue wheel (oil-slick bands)."""
    import colorsys
    h1, l1, s1 = colorsys.rgb_to_hls(*(c / 255 for c in skins.hex_rgb(base)))
    h2, _l2, _s2 = colorsys.rgb_to_hls(*(c / 255 for c in skins.hex_rgb(accent)))
    span = ((h2 - h1) % 1.0) or 0.5
    out = []
    for i in range(n):
        h = (h1 + span * 1.6 * i / (n - 1)) % 1.0
        r, g, b = colorsys.hls_to_rgb(h, max(.25, min(.62, l1 + .1)), max(.55, s1))
        out.append(_hex((round(r * 255), round(g * 255), round(b * 255))))
    return out


def generate_material(kind, size, base=None, accent=None, roughness=None, metal=None, pearl=None,
                      pearl_scale=None, flake=0.35, scale=1.0, seed=1):
    """Original procedural material: {"color": RGB, "roughness": L, "material": L, "pearl": L, "height": L|None,
    "pearl_scale": float}. Everything is generated here; nothing is copied from a game."""
    if kind not in GENERATOR:
        raise ValueError(f"Unknown material: {kind}")
    if not 16 <= int(size) <= max(skins.SIZES):
        raise ValueError("Material size is outside the supported range")
    skins._need_pil()
    d = generator_defaults(kind)
    surface = GENERATOR[kind][7]
    base = base or d["base"]
    accent = accent or d["accent"]
    rough = int(d["roughness"] if roughness is None else roughness)
    met = int(d["metal"] if metal is None else metal)
    prl = int(d["pearl"] if pearl is None else pearl)
    pscale = float(d["pearl_scale"] if pearl_scale is None else pearl_scale)
    size, seed = int(size), int(seed)
    scale = max(0.25, min(4.0, float(scale)))
    rng = random.Random(seed * 1009 + len(kind))
    b, a = skins.hex_rgb(base), skins.hex_rgb(accent)
    Image, Chops = skins.Image, skins.ImageChops
    cells = max(2, round(4 * scale))
    field = skins._noise(size, size, seed, cells, octaves=4)
    height = None
    rough_img = Image.new("L", (size, size), rough)
    if surface == "chrome":  # fake environment: sky/ground bands with soft noise, base-tinted
        grad = Image.linear_gradient("L").resize((size, size)).point(
            lambda v: round(255 * (0.5 + 0.5 * math.sin(v / 255 * math.pi * 3.0))))
        mix = Image.blend(grad, field, 0.3)
        color = _color_ramp(mix, (_hex(_shade(a, .45)), _hex(_shade(b, .8)), _hex(b), _hex(_shade(b, 1.18)),
                                  "#ffffff"))
    elif surface == "brushed":
        strip = Image.frombytes("L", (48, size), rng.randbytes(48 * size))
        strip = strip.resize((size * 2, size), Image.BICUBIC).crop((0, 0, size, size))
        mix = Image.blend(field, strip, 0.65)
        color = _color_ramp(mix, (_hex(a), _hex(b), _hex(_shade(b, 1.2))))
        height = strip.point(lambda v: 128 + (v - 128) // 6)
        rough_img = strip.point(lambda v: max(0, min(255, rough + (v - 128) // 5)))
    elif surface == "oil":
        bands = field.point(lambda v: round(255 * (0.5 + 0.5 * math.sin(v / 255 * math.tau * 3.0))))
        color = _color_ramp(bands, _hue_cycle(base, accent))
    elif surface == "mottle":
        soft = skins._noise(size, size, seed + 3, max(2, cells // 2), octaves=2)
        color = _color_ramp(Image.blend(field, soft, 0.6), (_hex(_shade(b, .7)), _hex(b), _hex(_shade(b, 1.15))))
    elif surface == "rust":
        color = _color_ramp(field, ("#2a1a12", _hex(_shade(b, .8)), _hex(b), _hex(a), "#d9a06a"))
        height = field.point(lambda v: 128 + (v - 128) // 3)
        rough_img = field.point(lambda v: max(0, min(255, rough - 40 + v // 5)))
    elif surface == "carbon":
        color = skins.render_pattern("carbon", size, size, seed, scale=0.78 * scale,
                                     colors=[base, accent]).convert("RGB")
        height = color.convert("L").point(lambda v: 128 + (v - 60) // 3)
    else:  # smooth paint
        color = _color_ramp(field, (_hex(_shade(b, .9)), _hex(b), _hex(_shade(b, 1.06))))
    if surface == "flake" or (surface == "smooth" and prl):
        color = _color_ramp(field, (_hex(_shade(b, .55)), _hex(b), _hex(_shade(b, 1.12))))
        amount = max(0.0, min(1.0, float(flake)))
        if amount > 0:
            dots = Image.frombytes("L", (size, size), rng.randbytes(size * size))
            cut = 255 - round(4 + 30 * amount)
            sparkle = dots.point(lambda v: 255 if v >= cut else 0).filter(skins.ImageFilter.MaxFilter(3)
                                                                          if size >= 1024 else skins.ImageFilter.BLUR)
            color = Image.composite(Image.new("RGB", (size, size), _shade(a, 1.0)), color,
                                    sparkle.point(lambda v: round(v * (0.35 + 0.5 * amount))))
            rough_img = Chops.subtract(rough_img, sparkle.point(lambda v: v // 6))
            height = sparkle.point(lambda v: 128 + v // 10)
    color = _grain(color, rng, 3)
    pearl_img = Image.new("L", (size, size), prl)
    if surface == "oil" and prl:
        pearl_img = field.point(lambda v: round(prl * (0.6 + 0.4 * v / 255)))
    return {"color": color, "roughness": rough_img, "material": Image.new("L", (size, size), met),
            "pearl": pearl_img, "height": height, "pearl_scale": pscale, "label": GENERATOR[kind][0]}


def apply_generated(doc, folder, kind, **params):
    """Add a generated material as a group of layers (color, roughness, metal mask, pearlescent mask, height) on top
    of the stack. Uniform maps become solid layers; varying ones are saved as PNG layers. Returns the layers."""
    mat = generate_material(kind, int(doc.get("size", 2048)), **params)
    label = mat["label"]
    layers = []
    for target, key in (("color", "color"), ("roughness", "roughness"), ("material", "material"),
                        ("pearl", "pearl"), ("height", "height")):
        img = mat[key]
        if img is None:
            continue
        name = label if target == "color" else f"{label} · {skins.TARGETS[target].split(' (')[0]}"
        lo, hi = img.convert("L").getextrema() if target != "color" else (0, 1)
        if target != "color" and lo == hi:
            if target in ("pearl", "material") and lo == 0:
                continue  # nothing to add: an all-black mask is the default
            layers.append(skins.new_layer("solid", name=name, target=target,
                                          params={"color": skins.rgb_hex((lo, lo, lo))}))
            continue
        layer_id = "L" + uuid4().hex
        relative = f"layers/{layer_id}.png"
        path = Path(folder) / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            img.save(output, format="PNG", compress_level=4)
        layers.append(skins.new_layer("image", name=name, id=layer_id, target=target, params={"path": relative}))
    if mat["pearl_scale"]:
        doc["pearl_scale"] = mat["pearl_scale"]
    doc.setdefault("layers", [])[0:0] = layers
    return layers
