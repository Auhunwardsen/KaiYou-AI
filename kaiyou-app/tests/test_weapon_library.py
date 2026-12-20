from collections import Counter
from hashlib import sha256
from math import isfinite

import pytest

from kaiyou import skins, weapon_library


@pytest.mark.parametrize("slug", weapon_library.MODELS)
def test_weapon_mesh_is_fully_uv_mapped(slug):
    np = pytest.importorskip("numpy")
    mesh = weapon_library.build(slug)
    assert mesh["name"] == weapon_library.MODELS[slug]
    assert all(isfinite(value) for vertex in mesh["v"] for value in vertex)
    assert all(0 < value < 1 for coord in mesh["vt"] for value in coord)
    assert all(0 <= vertex < len(mesh["v"]) and 0 <= uv < len(mesh["vt"])
               for tri in mesh["tris"] for vertex, uv in zip(tri[:3], tri[3:]))
    faces = np.asarray(mesh["v"])[np.asarray(mesh["tris"])[:, :3]]
    areas = np.linalg.norm(np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0]), axis=1)
    assert np.min(areas) > 0
    oriented = Counter((a, b) for v0, v1, v2, *_ in mesh["tris"]
                       for a, b in ((v0, v1), (v1, v2), (v2, v0)))
    assert all(count == oriented[b, a] == 1 for (a, b), count in oriented.items())
    volumes = np.einsum("ij,ij->i", faces[:, 0], np.cross(faces[:, 1], faces[:, 2]))
    assert volumes.sum() > 0
    assert mesh == weapon_library.build(slug)
    assert mesh["v"] is not weapon_library.build(slug)["v"]


def test_every_weapon_renders_a_distinct_shape_and_accepts_texture():
    np = pytest.importorskip("numpy")
    image = pytest.importorskip("PIL.Image")
    texture = image.new("RGB", (128, 128), (235, 80, 37))
    bg = (20, 21, 25)
    silhouettes = []
    for slug in weapon_library.MODELS:
        mesh = weapon_library.build(slug)
        mask = skins.islands_mask(mesh, 256, 256)
        assert .12 < skins.coverage(mask) < .92
        prepared = skins.prepare_mesh3d(mesh)
        assert prepared["has_uv"].all()
        preview = skins.render_3d(prepared, texture, yaw=.24, pitch=.19, w=360, h=260, bg=bg)
        assert preview.getpixel((0, 0)) == bg
        pixels = np.asarray(preview, dtype=np.int16)
        r, g, _ = np.moveaxis(pixels, -1, 0)
        assert np.count_nonzero((r > g * 2) & (r > 70)) > 1600
        foreground = (pixels != bg).any(axis=2)
        silhouettes.append(sha256(foreground.tobytes()).digest())
    assert len(set(silhouettes)) == len(weapon_library.MODELS)
